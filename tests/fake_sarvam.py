"""A stand-in for Sarvam's API, so the tests need no key and no network. It is not used by the app."""

import json
import re
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


class Fake(BaseHTTPRequestHandler):
    seen = []
    line = {"text": "- Maintainer, Docling", "after": "## Open source"}
    lines = []  # answers to give first, before falling back to line
    refuse = False  # answer as if the key were wrong

    def log_message(self, *args):
        pass

    def do_POST(self):
        raw = self.rfile.read(int(self.headers["Content-Length"]))
        self.seen.append((self.path, raw.decode("utf-8", "replace")))
        if self.refuse:
            self.send_response(403)
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        if self.path == "/v2/systemone":
            body = json.loads(raw)
            added = " ".join(l[1:] for l in body["state"]["diff"].splitlines() if l.startswith("+") or l.startswith(" ")) + " " + " ".join(
                l for l in body["state"]["diff"].splitlines() if re.match(r"(New|Updated) file|[0-9a-f]{7} ", l))
            answers = {}
            for key, question in body["questions"].items():
                check = question["instructions"].split("check: ", 1)[1].lower()
                hit = [w for w in re.findall(r"[a-z]{4,}", check) if w not in ("shows", "mentions", "work", "role", "exported", "committed")]
                found = sum(w in added.lower() for w in hit)
                answers[key] = {"type": "noul", "noul": 0.97 if hit and found == len(hit) else 0.7 if found and "unsure" in check else 0.03}
            reply = {"answers": answers}
        elif self.path == "/v2/chat/completions":
            body = json.loads(raw)
            text = body["messages"][1]["content"]
            if body["response_format"]["json_schema"]["name"] == "line":
                content = self.lines.pop(0) if self.lines else self.line
            elif "weather" in text:
                content = {"is_task": False, "about_karma": False, "name": "", "checks": []}
            elif "kya kar" in text:
                content = {"is_task": False, "about_karma": True, "name": "", "checks": []}
            else:
                content = {"is_task": True, "about_karma": False, "name": "Update my resume", "checks": ["Shows the Acme role", "Mentions the Docling work"]}
            reply = {"choices": [{"message": {"content": json.dumps(content)}}]}
        else:
            reply = {"transcript": "Update my resume"}
        data = json.dumps(reply).encode()
        self.send_response(200)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


def start():
    server = ThreadingHTTPServer(("127.0.0.1", 0), Fake)
    threading.Thread(target=server.serve_forever, args=(0.01,), daemon=True).start()
    return server, f"http://127.0.0.1:{server.server_port}"
