import base64
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
import wave

from liveops.audio_analysis import AudioAnalysisError, MODEL, analyze_audio


class AudioAnalysisTests(unittest.TestCase):
    def setUp(self):
        self.wav = Path(self.enterContext(TemporaryDirectory())) / "bass.wav"
        with wave.open(str(self.wav), "wb") as output:
            output.setparams((1, 2, 8000, 0, "NONE", "not compressed"))
            output.writeframes(bytes(8000))
        self.audio = self.wav.read_bytes()
        self.digest = sha256(self.audio).hexdigest()
        self.connect = self.enterContext(patch("liveops.audio_analysis.HTTPConnection"))

    def test_sends_exact_verified_audio_to_loopback_chat(self):
        connection = self.connect.return_value
        response = connection.getresponse.return_value
        response.status = 200
        response.read.return_value = b'{"choices":[{"finish_reason":"stop","message":{"content":"Test answer"}}]}'
        result = analyze_audio(self.wav, MODEL, "Describe this audio.", self.digest)
        self.connect.assert_called_once_with("127.0.0.1", 11434, timeout=120)
        method, path, body, _ = connection.request.call_args.args
        self.assertEqual((method, path), ("POST", "/v1/chat/completions"))
        parts = json.loads(body)["messages"][0]["content"]
        self.assertEqual(parts[1]["type"], "input_audio")
        self.assertEqual(base64.b64decode(parts[1]["input_audio"]["data"]), self.audio)
        self.assertEqual(result["wav"]["sha256"], self.digest)
        self.assertEqual(result["analysis"], "Test answer")

    def test_changed_or_truncated_audio_never_reaches_ollama(self):
        self.wav.write_bytes(self.audio[:-2])
        for digest, code in ((self.digest, "wav_changed"), (None, "invalid_wav")):
            with self.subTest(code=code), self.assertRaises(AudioAnalysisError) as captured:
                analyze_audio(self.wav, MODEL, "Describe this audio.", digest)
            self.assertEqual(captured.exception.code, code)
        self.connect.assert_not_called()

    def test_rejected_or_incomplete_inference_is_an_error(self):
        response = self.connect.return_value.getresponse.return_value
        response.status = 302
        with self.assertRaises(AudioAnalysisError) as rejected:
            analyze_audio(self.wav, MODEL, "Describe this audio.")
        self.assertEqual(rejected.exception.code, "ollama_rejected")
        response.status = 200
        response.read.return_value = b'{"choices":[{"finish_reason":"length","message":{"content":"Unfinished"}}]}'
        with self.assertRaises(AudioAnalysisError) as incomplete:
            analyze_audio(self.wav, MODEL, "Describe this audio.")
        self.assertEqual(incomplete.exception.code, "ollama_response_invalid")

    def test_unheard_audio_is_not_returned_as_a_successful_listen(self):
        response = self.connect.return_value.getresponse.return_value
        response.status = 200
        response.read.return_value = json.dumps({"choices": [{"finish_reason": "stop", "message": {
            "content": '{"heard_audio": false, "answer": "Audio unavailable"}',
        }}]}).encode()
        with self.assertRaises(AudioAnalysisError) as error:
            analyze_audio(self.wav, MODEL, "Describe the attached bass.", require_audio=True)
        self.assertEqual(error.exception.code, "audio_not_heard")
