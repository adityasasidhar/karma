"""The calls Karma makes to Sarvam. Standard library only."""

import http.client
import json
import os
import socket
import time
import urllib.error
import urllib.request
import uuid
from pathlib import Path
from urllib.parse import urlencode, urlsplit

from . import ws
from .i18n import t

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


def refusal(status, detail=""):
    """The error for an HTTP status Sarvam answered with."""
    global rejected
    if status in (401, 403):
        rejected = True
        return SarvamError(t("Sarvam didn't accept the API key."))
    if status == 402:
        return SarvamError(t("Your Sarvam credits have run out."))
    return SarvamError(t("Sarvam returned {status}.", status=status) + (f" {detail}" if detail else ""))


def _send(path, data, content_type, attempts=3):
    global rejected
    if not has_key():
        raise SarvamError(t("No Sarvam API key yet."))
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
                raise refusal(error.code, error.read().decode(errors="replace")[:300]) from error
        except (urllib.error.URLError, TimeoutError, ConnectionError) as error:
            if last:
                raise SarvamError(t("I couldn't reach Sarvam.")) from error
        time.sleep(2**attempt)


def refuses(key):
    """Whether Sarvam turns this key away. It looks at the key before the request, so an empty one tells, and costs no credits."""
    request = urllib.request.Request(BASE + "/v2/chat/completions", data=b"{}", headers={"Content-Type": "application/json", "api-subscription-key": key})
    try:
        urllib.request.urlopen(request, timeout=10).close()
    except urllib.error.HTTPError as error:
        return error.code in (401, 403) and b"invalid_api_key" in error.read()
    except (OSError, http.client.HTTPException):
        pass  # can't tell right now, so the first task will
    return False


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
        raise SarvamError(t("Sarvam sent an answer I couldn't read.")) from error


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


def open_socket(path, **settings):
    """A live connection to one of Sarvam's speech models."""
    if not has_key():
        raise SarvamError(t("No Sarvam API key yet."))
    try:
        return ws.connect("ws" + BASE.removeprefix("http") + path + "?" + urlencode(settings), {"api-subscription-key": os.environ["SARVAM_API_KEY"]})
    except ws.Refused as error:
        raise refusal(error.status) from error
    except OSError as error:
        raise SarvamError(t("I couldn't reach Sarvam.")) from error


class Chat:
    """Sarvam 105B for conversation, word by word. It keeps one connection open, so each reply starts sooner."""

    MODEL = "sarvam-105b-conversations"

    def __init__(self, model=MODEL, timeout=20, **options):
        self.link = None
        self.model, self.timeout = model, timeout
        self.options = {"max_tokens": 400, "temperature": 0.5, **options}

    def _ask(self, body):
        if not has_key():
            raise SarvamError(t("No Sarvam API key yet."))
        headers = {"Content-Type": "application/json", "api-subscription-key": os.environ["SARVAM_API_KEY"]}
        for fresh in (self.link is None, True):  # a connection that sat idle may have been closed meanwhile, so try again on a new one
            try:
                if self.link is None:
                    base = urlsplit(BASE)
                    kind = http.client.HTTPSConnection if base.scheme == "https" else http.client.HTTPConnection
                    self.link = kind(base.netloc, timeout=self.timeout)
                link = self.link
                link.request("POST", "/v2/chat/completions", body, headers)
                return link.getresponse()
            except (OSError, http.client.HTTPException) as error:
                stopped = self.link is not link  # someone hung up on purpose, so don't ask again
                self.stop()
                if fresh or stopped:
                    raise SarvamError(t("I couldn't reach Sarvam.")) from error

    def stream(self, messages, tools=None):
        """Yields ("text", words) as they come, then ("calls", tool calls) if it wants something done."""
        body = {"model": self.model, "messages": messages, "stream": True, **self.options}
        if tools:
            body["tools"] = tools
        body = json.dumps(body).encode()
        reply, calls, whole = self._ask(body), {}, False
        try:
            if reply.status in RETRY_ON:  # once, since someone is waiting to hear the answer
                reply.read()
                time.sleep(0.5)
                reply = self._ask(body)
            if reply.status != 200:
                raise refusal(reply.status, reply.read().decode(errors="replace")[:300])
            while line := reply.readline():
                if not line.startswith(b"data:"):
                    continue
                if line[5:].strip() == b"[DONE]":
                    reply.read()
                    whole = True
                    break
                part = json.loads(line[5:])
                if "error" in part:
                    raise SarvamError(t("Sarvam couldn't finish that answer."))
                delta = part["choices"][0].get("delta", {}) if part.get("choices") else {}
                if delta.get("content"):
                    yield "text", delta["content"]
                for piece in delta.get("tool_calls") or []:
                    call = calls.setdefault(piece.get("index", 0), {"id": "", "type": "function", "function": {"name": "", "arguments": ""}})
                    call["id"] = piece.get("id") or call["id"]
                    call["function"]["name"] += piece.get("function", {}).get("name") or ""
                    call["function"]["arguments"] += piece.get("function", {}).get("arguments") or ""
        except (OSError, http.client.HTTPException, ValueError, KeyError, AttributeError) as error:
            raise SarvamError(t("I lost the connection to Sarvam.")) from error
        finally:
            if not whole:
                self.stop()  # there may be half a reply left in it
                reply.close()
        if calls:
            yield "calls", [calls[i] for i in sorted(calls)]

    def stop(self):
        """Hang up, from any thread. The next reply opens a new connection."""
        link, self.link = self.link, None
        if link:
            try:
                if link.sock:
                    link.sock.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
            link.close()
