"""A stand-in for Sarvam's API, so the tests need no key and no network. It is not used by the app."""

import base64
import json
import re
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from karma import ws


class Fake(BaseHTTPRequestHandler):
    seen = []
    line = {"text": "- Maintainer, Docling", "after": "## Open source"}
    lines = []  # answers to give first, before falling back to line
    place = "files"  # where it thinks the proof will be, when apps are connected
    doubts = ()  # the second looks that should turn out badly, such as "left"
    refuse = False  # answer as if the key were wrong
    replies = []  # what the talking model says next: text, or a list of (tool, arguments)
    chats = []  # every request to it
    hold = None  # an Event to wait for before it answers
    busy = 0  # how many of the next requests to it are turned away
    voices = []  # settings and sentences that reached the voice
    sockets = []  # open speech connections

    def log_message(self, *args):
        pass

    def do_GET(self):
        """The speech models. A test speaks by sending what Saaras should hear, as JSON, in place of sound."""
        if self.refuse:
            return self.send_error(403)
        sock = ws.accept(self)
        hears = self.path.startswith("/speech-to-text")
        self.sockets.append((("ears" if hears else "mouth"), sock))
        try:
            while True:
                message = sock.receive()
                if hears:
                    if isinstance(message, bytes) and message.startswith(b"["):
                        for event, text in json.loads(message):
                            sock.send(json.dumps({"event": event, "text": text, "language": "en-IN"}))
                    continue
                message = json.loads(message)
                if message["type"] == "config":
                    self.voices.append(message["data"]["speaker"])
                elif message["type"] == "text":
                    self.voices.append(message["data"]["text"])
                elif message["type"] == "flush":  # a tenth of a second for each word
                    sound = b"\1\0" * 2400 * len(self.voices[-1].split())
                    sock.send(json.dumps({"type": "audio", "data": {"content_type": "audio/pcm", "audio": base64.b64encode(sound).decode()}}))
                    sock.send(json.dumps({"type": "event", "data": {"event_type": "final"}}))
        except ws.Closed:
            pass
        finally:
            sock.drop()

    def stream(self, body):
        """The talking model, a few letters at a time."""
        if Fake.busy:
            Fake.busy -= 1
            return self.send_error(429)
        self.chats.append(body)
        reply = self.replies.pop(0) if self.replies else "All right."
        if self.hold:
            self.hold.wait(3)
        if isinstance(reply, str):
            parts = [{"content": reply[i:i + 5]} for i in range(0, len(reply), 5)]
        else:
            parts = [{"tool_calls": [{"index": i, "id": f"call-{i}", "type": "function", "function": {"name": name, "arguments": ""}}]} for i, (name, _) in enumerate(reply)]
            parts += [{"tool_calls": [{"index": i, "function": {"arguments": json.dumps(given)}}]} for i, (_, given) in enumerate(reply)]
        data = b"".join(b"data: " + json.dumps({"choices": [{"delta": part}]}).encode() + b"\n\n" for part in parts) + b"data: [DONE]\n\n"
        self.send_response(200)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        try:
            self.wfile.write(data)
        except ConnectionError:
            pass  # Karma hung up, because the user went on talking

    def do_POST(self):
        raw = self.rfile.read(int(self.headers["Content-Length"]))
        self.seen.append((self.path, raw.decode("utf-8", "replace")))
        if self.refuse:
            return self.answer({"error": {"message": "Invalid or missing authentication credentials", "code": "invalid_api_key_error"}}, 403)
        if raw == b"{}":
            return self.answer({"error": {"message": "messages: Field required", "code": "invalid_request_error"}}, 400)
        if self.path == "/v2/systemone":
            body = json.loads(raw)
            if "yes" in body["questions"]:
                said = body["state"]["person_replied"].lower()
                reply = {"answers": {"yes": {"noul": 0.97 if re.match("yes|i already|delete", said) else 0.04}, "but": {"noul": 0.9 if "but" in said else 0.05}}}
                return self.answer(reply)
            added = " ".join(l[1:] for l in body["state"]["diff"].splitlines() if l.startswith("+") or l.startswith(" ")) + " " + " ".join(
                l for l in body["state"]["diff"].splitlines() if re.match(r"(New|Updated) file|[0-9a-f]{7} ", l))
            answers = {}
            for key, question in body["questions"].items():
                if not key.startswith("check_"):  # no second thoughts, unless a test asks for one
                    asked = key.split("_")[0]
                    answers[key] = {"type": "noul", "noul": 0.95 if (asked in ("agree", "touched")) != (asked in self.doubts) else 0.05}
                    continue
                check = question["instructions"].split("check: ", 1)[1].lower()
                hit = [w for w in re.findall(r"[a-z]{4,}", check) if w not in ("shows", "mentions", "work", "role", "exported", "committed")]
                found = sum(w in added.lower() for w in hit)
                answers[key] = {"type": "noul", "noul": 0.97 if hit and found == len(hit) else 0.7 if found and "unsure" in check else 0.03}
            reply = {"answers": answers}
        elif self.path == "/v2/chat/completions":
            body = json.loads(raw)
            if body.get("stream"):
                return self.stream(body)
            text = body["messages"][1]["content"]
            if body["response_format"]["json_schema"]["name"] == "line":
                content = self.lines.pop(0) if self.lines else self.line
            elif "weather" in text:
                content = {"is_task": False, "about_karma": False, "name": "", "checks": []}
            elif "kya kar" in text:
                content = {"is_task": False, "about_karma": True, "name": "", "checks": []}
            else:
                content = {"is_task": True, "about_karma": False, "name": "Update my resume", "checks": ["Shows the Acme role", "Mentions the Docling work"]}
            if "place" in body["response_format"]["json_schema"]["schema"]["properties"]:
                content["place"] = self.place
            reply = {"choices": [{"message": {"content": json.dumps(content)}}]}
        else:
            reply = {"transcript": "Update my resume"}
        self.answer(reply)

    def answer(self, reply, status=200):
        data = json.dumps(reply).encode()
        self.send_response(status)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


def start():
    server = ThreadingHTTPServer(("127.0.0.1", 0), Fake)
    threading.Thread(target=server.serve_forever, args=(0.01,), daemon=True).start()
    return server, f"http://127.0.0.1:{server.server_port}"
