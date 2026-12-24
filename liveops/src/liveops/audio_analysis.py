"""Analyze existing PCM audio with the local Ollama chat API."""

import base64
from hashlib import sha256
from http.client import HTTPConnection, HTTPException
from io import BytesIO
import json
from pathlib import Path
import wave


MODEL = "gemma4:12b"
TIMEOUT_SECONDS = 120
MAX_WAV_BYTES = 24 * 1024 * 1024
MAX_DURATION_SECONDS = 30
MAX_PROMPT_LENGTH = 4000
DEFAULT_PROMPT = (
    "Listen to the attached bass recording. Describe its attack, sustain, brightness and rhythmic density. "
    "Suggest one complementary pad patch and one lead patch, including register and why "
    "each fits. Distinguish audible observations from guesses. Keep the response under 200 words."
)


class AudioAnalysisError(Exception):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


def _read_wav(path: Path, expected_sha256: str | None):
    try:
        path = path.resolve(strict=True)
        if not path.is_file() or path.suffix.lower() != ".wav":
            raise AudioAnalysisError("invalid_wav", "Choose an existing PCM WAV file.")
        with path.open("rb") as source:
            data = source.read(MAX_WAV_BYTES + 1)
        if len(data) > MAX_WAV_BYTES:
            raise AudioAnalysisError("invalid_wav", "Choose a WAV no larger than 24 MiB.")
        digest = sha256(data).hexdigest()
        if expected_sha256 is not None and digest != expected_sha256:
            raise AudioAnalysisError("wav_changed", "The WAV does not match the expected SHA-256.")
        with wave.open(BytesIO(data), "rb") as source:
            frames = source.getnframes()
            rate = source.getframerate()
            channels = source.getnchannels()
            sample_bytes = source.getsampwidth()
            if not 0 < frames <= rate * MAX_DURATION_SECONDS:
                raise AudioAnalysisError("invalid_wav", "Choose a nonempty WAV up to 30 seconds long.")
            if len(source.readframes(frames)) != frames * channels * sample_bytes:
                raise AudioAnalysisError("invalid_wav", "The WAV ends before its declared frame count.")
    except (OSError, EOFError, wave.Error) as error:
        raise AudioAnalysisError("invalid_wav", f"Unable to read a PCM WAV: {error}") from error
    return data, {"path": str(path), "sha256": digest, "duration_seconds": frames / rate,
                  "sample_rate": rate, "channels": channels, "sample_width_bytes": sample_bytes}


def _ask_ollama(model, prompt, audio, *, require_audio=False):
    text = {"type": "text", "text": prompt}
    wav = {"type": "input_audio", "input_audio": {
        "format": "wav", "data": base64.b64encode(audio).decode("ascii"),
    }}
    request = {
        "model": model,
        "stream": False,
        "max_tokens": 1024,
        "temperature": 0,
        "reasoning_effort": "none",
        "messages": [{"role": "user", "content": [wav, text] if require_audio else [text, wav]}],
    }
    if require_audio:
        text["text"] += " Set heard_audio to false if the attached clip is silent or unavailable."
        request["response_format"] = {"type": "json_schema", "json_schema": {
            "name": "listening_report",
            "schema": {"type": "object", "properties": {
                "heard_audio": {"type": "boolean"}, "answer": {"type": "string"},
            }, "required": ["heard_audio", "answer"], "additionalProperties": False},
        }}
    body = json.dumps(request).encode("utf-8")
    # A direct loopback connection avoids following redirects or using system proxies.
    host = HTTPConnection("127.0.0.1", 11434, timeout=TIMEOUT_SECONDS)
    try:
        host.request("POST", "/v1/chat/completions", body, {"Content-Type": "application/json"})
        response = host.getresponse()
        if response.status != 200:
            raise AudioAnalysisError("ollama_rejected", f"Local Ollama returned HTTP {response.status}. "
                                     f"Check that {model} is installed and supports audio.")
        raw = response.read(1024 * 1024 + 1)
    except (OSError, HTTPException) as error:
        raise AudioAnalysisError("ollama_unavailable", f"Local Ollama request failed: {error}") from error
    finally:
        host.close()
    if len(raw) > 1024 * 1024:
        raise AudioAnalysisError("ollama_response_invalid", "Local Ollama returned an oversized response.")
    try:
        choice = json.loads(raw)["choices"][0]
        answer = choice["message"]["content"]
        finish_reason = choice.get("finish_reason")
    except (ValueError, KeyError, IndexError, TypeError, AttributeError) as error:
        raise AudioAnalysisError("ollama_response_invalid", "Local Ollama returned no usable chat response.") from error
    if not isinstance(answer, str) or not answer.strip() or finish_reason != "stop":
        raise AudioAnalysisError("ollama_response_invalid", "Local Ollama returned an empty or incomplete analysis.")
    return answer.strip()


def _listening_report(answer):
    try:
        report = json.loads(answer)
        if report["heard_audio"] is False:
            raise AudioAnalysisError("audio_not_heard", "Gemma reported that it could not hear the clip.")
        if report["heard_audio"] is True and isinstance(report["answer"], str) and report["answer"].strip():
            return report["answer"].strip()
    except (KeyError, TypeError, ValueError):
        pass
    raise AudioAnalysisError("ollama_response_invalid", "Gemma returned no usable listening report.")


def analyze_audio(path: Path, model: str, prompt: str, expected_sha256: str | None = None,
                  *, require_audio=False) -> dict:
    if model != MODEL:
        raise AudioAnalysisError("unsupported_audio_model", f"Choose the supported local audio model {MODEL}.")
    if not prompt.strip() or len(prompt) > MAX_PROMPT_LENGTH:
        raise AudioAnalysisError("invalid_audio_prompt", "Supply a prompt between 1 and 4,000 characters.")
    if expected_sha256 is not None and (
        len(expected_sha256) != 64 or any(c not in "0123456789abcdef" for c in expected_sha256)
    ):
        raise AudioAnalysisError("invalid_wav_digest", "Supply a lowercase 64-character SHA-256.")
    audio, metadata = _read_wav(path, expected_sha256)
    answer = _ask_ollama(model, prompt, audio, require_audio=require_audio)
    return {"status": "analyzed", "model": model, "wav": metadata,
            "analysis": _listening_report(answer) if require_audio else answer}


def audio_command(args):
    try:
        return analyze_audio(args.wav, args.model, args.prompt, args.expected_sha256), 0
    except AudioAnalysisError as error:
        return {"status": "rejected", "error": {"code": error.code, "message": str(error)}}, 1
