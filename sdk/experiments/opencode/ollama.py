"""Metadata and measurement for the local Ollama OpenAI-compatible route."""
import hashlib
import json
from time import monotonic

from opencode.reference import local


def inventory(port):
    models = local("/api/tags", 5, port=port)["models"]
    aliases = {}
    for model in models:
        aliases.setdefault(model["digest"], []).append(model["name"])
    return [model | {"aliases": sorted(aliases[model["digest"]])}
            for model in sorted(models, key=lambda model: model["name"])]


def identity(model, port):
    details = local("/api/show", 5, {"model": model["name"]}, port=port)
    template = details.get("template")
    return {"tag": model["name"], "digest": model["digest"], "details": model.get("details"),
            "parameters": details.get("parameters"), "capabilities": details.get("capabilities"),
            "thinking": details.get("thinking"),
            "template_sha256": hashlib.sha256(template.encode()).hexdigest() if template else None}


def installed(model, port):
    return any(entry["name"] == model["tag"] and entry["digest"] == model["digest"]
               for entry in inventory(port))


def resident(model, port):
    return next((entry for entry in local("/api/ps", 5, port=port)["models"]
                 if entry["digest"] == model["digest"]), None)


def placement(entry):
    if not entry or entry.get("size_vram") is None or not entry.get("size"):
        return None
    if entry["size_vram"] == entry["size"]:
        return "gpu"
    return "hybrid" if entry["size_vram"] else "cpu"


def ready(entry, settings):
    return bool(entry and entry.get("context_length") == settings["context_length"]
                and placement(entry) == settings["placement"])


def frame_metrics(reply):
    frames = [json.loads(line[6:]) for line in reply if line.startswith("data: ") and line != "data: [DONE]"]
    choices = [choice for frame in frames for choice in frame.get("choices", [])]
    return {"usage": next((frame["usage"] for frame in reversed(frames) if frame.get("usage")), None),
            "finish_reasons": [choice["finish_reason"] for choice in choices if choice.get("finish_reason")],
            "reasoning_observed": any(choice.get("delta", {}).get("reasoning") or
                                      choice.get("delta", {}).get("reasoning_content") for choice in choices)}


class Relay:
    def __init__(self, model, settings, *, require_ready=False):
        self.model = model
        self.settings = settings
        self.require_ready = require_ready
        self.turns = []

    def __call__(self, body, timeout, trace):
        port = self.settings["port"]
        if not installed(self.model, port):
            raise ValueError("Model digest changed before provider dispatch")
        before = resident(self.model, port)
        if self.require_ready and not ready(before, self.settings):
            raise ValueError("The pinned Ollama model is no longer ready")
        request = body.copy()
        request.pop("max_completion_tokens", None)
        request.update(max_tokens=self.settings["output_reserve"], stream_options={"include_usage": True})
        request.update(self.settings.get("controls", {}))
        start = monotonic()
        first = None

        def observe(line):
            nonlocal first
            if first is not None or not line.startswith("data: ") or line == "data: [DONE]":
                return
            for choice in json.loads(line[6:]).get("choices", []):
                if any(choice.get("delta", {}).get(key) for key in
                       ("content", "tool_calls", "reasoning", "reasoning_content")):
                    first = round((monotonic() - start) * 1000)
                    break

        reply = local("/v1/chat/completions", timeout, request, port=port, observe=observe)
        elapsed = round((monotonic() - start) * 1000)
        try:
            after = resident(self.model, port)
            observation_error = None
        except (OSError, RuntimeError, ValueError) as error:
            after, observation_error = None, str(error)
        metrics = {"provider_start": start, "provider_ms": elapsed,
                   "user_first_token_ms": None, "provider_first_token_ms": first,
                   "requested": {key: request.get(key) for key in
                                 ("temperature", "top_p", "seed", "reasoning_effort", "max_tokens")},
                   "before": before, "after": after, "placement": placement(after),
                   "context_length": after.get("context_length") if after else None,
                   "observation_error": observation_error} | frame_metrics(reply)
        self.turns.append(metrics)
        print(json.dumps({"provider": metrics}), file=trace, flush=True)
        return reply
