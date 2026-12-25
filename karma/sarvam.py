"""The three Sarvam calls Karma makes. Standard library only."""

import json
import os
import time
import urllib.error
import urllib.request
import uuid
from pathlib import Path

BASE = os.environ.get("SARVAM_BASE_URL", "https://api.sarvam.ai")
RETRY_ON = {429, 502, 503}
rejected = False  # Sarvam refused the key last time, so the screen should ask for another


class SarvamError(RuntimeError):
    pass


def load_env(path):
    """Read KEY=value lines into the environment. Existing values win."""
    file = Path(path)
    if not file.is_file():
        return
    for line in file.read_text(encoding="utf-8-sig").splitlines():
        key, sep, value = line.strip().partition("=")
        value = value.strip().strip("\"'")
        if sep and value and not key.startswith("#"):
            os.environ.setdefault(key.strip(), value)


def has_key():
    key = os.environ.get("SARVAM_API_KEY", "")
    return bool(key) and key != "your_key_here"


def _send(path, data, content_type, attempts=3):
    global rejected
    if not has_key():
        raise SarvamError("No Sarvam API key yet.")
    headers = {"Content-Type": content_type, "api-subscription-key": os.environ["SARVAM_API_KEY"]}
    for attempt in range(attempts):
        last = attempt == attempts - 1
        try:
            request = urllib.request.Request(BASE + path, data=data, headers=headers)
            with urllib.request.urlopen(request, timeout=75) as response:
                rejected = False
                return json.load(response)
        except urllib.error.HTTPError as error:
            if error.code not in RETRY_ON or last:
                if error.code in (401, 403):
                    rejected = True
                    raise SarvamError("Sarvam didn't accept the API key.") from error
                if error.code == 402:
                    raise SarvamError("Your Sarvam credits have run out.") from error
                detail = error.read().decode(errors="replace")[:300]
                raise SarvamError(f"Sarvam returned {error.code}: {detail}") from error
        except (urllib.error.URLError, TimeoutError, ConnectionError) as error:
            if last:
                raise SarvamError("I couldn't reach Sarvam.") from error
        time.sleep(2**attempt)


def decide(body):
    """Prism: a probability for each yes/no question."""
    return _send("/v2/systemone", json.dumps(body).encode(), "application/json")


def write_json(system, user, name, schema, max_tokens=900):
    """Sarvam 105B: an answer that follows a JSON schema."""
    body = {
        "model": "sarvam-105b",
        "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
        "max_tokens": max_tokens,
        "temperature": 0.3,
        "reasoning_effort": None,
        "response_format": {"type": "json_schema", "json_schema": {"name": name, "strict": True, "schema": schema}},
    }
    reply = _send("/v2/chat/completions", json.dumps(body).encode(), "application/json")
    try:
        return json.loads(reply["choices"][0]["message"]["content"])
    except (KeyError, IndexError, TypeError, ValueError) as error:
        raise SarvamError("Sarvam sent an answer I couldn't read.") from error


def listen(audio, content_type):
    """Saaras: speech in any supported language, returned as English text."""
    kind = content_type.split(";")[0].strip() or "audio/webm"
    extension = {"audio/webm": "webm", "audio/ogg": "ogg", "audio/mp4": "m4a", "audio/wav": "wav"}.get(kind, "webm")
    mark = uuid.uuid4().hex
    parts = []
    for key, value in (("model", "saaras:v4"), ("mode", "translate")):
        parts.append(f'--{mark}\r\nContent-Disposition: form-data; name="{key}"\r\n\r\n{value}\r\n'.encode())
    parts.append(
        f'--{mark}\r\nContent-Disposition: form-data; name="file"; filename="note.{extension}"\r\n'
        f"Content-Type: {kind}\r\n\r\n".encode()
    )
    data = b"".join(parts) + audio + f"\r\n--{mark}--\r\n".encode()
    return _send("/speech-to-text", data, f"multipart/form-data; boundary={mark}").get("transcript", "").strip()
