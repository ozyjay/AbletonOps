"""Measure local Ollama startup separately from requests admitted after readiness."""

import argparse
import sys
from pathlib import Path
from time import monotonic

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from opencode import ollama
from opencode.campaign import read_json, write_json


def identity(plan, model, port):
    settings = plan["settings"]
    return {"offline_run_id": plan["run_id"], "tag": model["tag"], "digest": model["digest"], "port": port,
            "context_length": settings["context_length"], "placement": settings["placement"],
            "provider": plan["provider"]}


def verify_provider(plan, port):
    actual = ollama.local("/api/version", 5, port=port)["version"]
    if actual != plan["provider"]:
        raise ValueError(f"Expected Ollama {plan['provider']}, observed {actual}")


def preload(plan, model, port):
    verify_provider(plan, port)
    if not ollama.installed(model, port):
        raise ValueError("The pinned model is unavailable for readiness")
    before = ollama.resident(model, port)
    start = monotonic()
    result = ollama.local("/api/generate", 90,
                          {"model": model["tag"], "prompt": "", "stream": False}, port=port)
    after = ollama.resident(model, port)
    elapsed = round((monotonic() - start) * 1000)
    if not result.get("done") or not ollama.ready(after, plan["settings"]):
        raise ValueError("The pinned Ollama model did not reach the required context and placement")
    return identity(plan, model, port) | {"startup_ms": elapsed, "before": before, "ready": after,
                                          "provider_load_ns": result.get("load_duration")}


def verify(record, plan, model, port):
    expected = identity(plan, model, port)
    if any(record.get(key) != value for key, value in expected.items()):
        raise ValueError("Readiness record differs from the pinned host configuration")
    verify_provider(plan, port)
    if not ollama.ready(ollama.resident(model, port), plan["settings"]):
        raise ValueError("The pinned Ollama model is not ready")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("campaign", type=Path)
    parser.add_argument("record", type=Path)
    parser.add_argument("--port", type=int)
    args = parser.parse_args()
    plan = read_json(args.campaign / "plan.json")
    port = plan["settings"]["port"] if args.port is None else args.port
    if not 1024 <= port <= 65535 or not plan["settings"].get("receipt_gated") or len(plan["models"]) != 1:
        parser.error("Expected a one-model receipt campaign and a loopback Ollama port")
    if args.record.exists():
        parser.error("Use a fresh readiness record")
    write_json(args.record, preload(plan, plan["models"][0], port))


if __name__ == "__main__":
    main()
