"""Private browser preview for the fictional MediGuide harness."""
import argparse
import json
import secrets
import re
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Lock
from time import monotonic

from .agent import Agent
from .search import INDEX
from .dialogue import LLMDialogue
from .rules import rows
from .safety import screen, medication_request, signals

PAGE = Path(__file__).with_name("web.html").read_bytes()
SESSIONS = {}
SESSION_LOCK = Lock()
DIALOGUE = LLMDialogue.from_environment()
PAGE = PAGE.replace(b"Course demo.", b"Course demo. " + (b"Model interpreter enabled." if DIALOGUE else b"Local semantic search and rules."))
CLINICS = {}
for row in rows("knowledge_base", "id").values():
    if row["action"] == "department":
        CLINICS.setdefault(row["department"], row.get("source_url") or "")
SERVICES = rows("service_directory", "service_id")
EXAMS = json.dumps([(key, row["service_name"]) for key, row in SERVICES.items()]).encode()
DIRECTORY = json.dumps(sorted(CLINICS.items())).encode()



class Handler(BaseHTTPRequestHandler):
    def respond(self, status, payload, content_type="application/json"):
        self.send_response(status)
        self.send_header("Content-Type", content_type + "; charset=utf-8")
        self.send_header("Content-Length", str(len(payload)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(payload)

    def log_message(self, *_):
        # Fictional messages and session tokens are kept out of request logs.
        pass

    def do_GET(self):
        if self.path in {"/", "/index.html"}:
            self.respond(200, PAGE, "text/html")
        elif self.path == "/api/services":
            self.respond(200, EXAMS)
        elif self.path == "/api/departments":
            self.respond(200, DIRECTORY)
        else:
            self.respond(404, b'{"error":"Not found."}')

    def do_POST(self):
        if self.path == "/api/search":
            try:
                size = int(self.headers.get("Content-Length","0"))
                if not 0 < size <= 12000:
                    raise ValueError
                query = json.loads(self.rfile.read(size))["query"]
                if not isinstance(query,str) or not 0 < len(query.strip()) <= 1500:
                    raise ValueError
            except (ValueError, TypeError, KeyError):
                return self.respond(400,b'{"error":"Enter a search term."}')
            matches = [INDEX.records[k] for k,score,_ in INDEX.query(query,8) if score >= .32]
            return self.respond(200,json.dumps(matches).encode())
        if self.path != "/api/chat":
            return self.respond(404, b'{"error":"Not found."}')
        if self.headers.get_content_type() != "application/json":
            return self.respond(415, b'{"error":"Use JSON."}')
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if not 1 <= length <= 16000:
                raise ValueError
            data = json.loads(self.rfile.read(length))
            booking = data.get("booking")
            message = data.get("message", "")
            if booking is not None:
                if not isinstance(booking, dict) or booking["clinic"] not in CLINICS:
                    raise ValueError
                if booking["day"] not in "Monday Tuesday Wednesday Thursday Friday Saturday Sunday".split():
                    raise ValueError
                if not re.fullmatch(r"(?:[01]\d|2[0-3]):[0-5]\d", booking["time"]):
                    raise ValueError
                if booking["service"] and booking["service"] not in SERVICES:
                    raise ValueError
                if not isinstance(booking["service"], str):
                    raise ValueError
            token = data.get("session")
            if not isinstance(message, str) or not 1 <= len(message.strip()) <= 2000:
                raise ValueError
            if token is not None and not isinstance(token, str):
                raise ValueError
        except (ValueError, KeyError, TypeError):
            return self.respond(400, b'{"error":"Enter a fictional message of up to 2,000 characters."}')

        with SESSION_LOCK:
            now = monotonic()
            for key in list(SESSIONS):
                if now - SESSIONS[key][2] > 3600:
                    del SESSIONS[key]
            if token and token not in SESSIONS:
                return self.respond(409, b'{"error":"This session expired. Choose New case to start again."}')
            if not token and len(SESSIONS) >= 128:
                return self.respond(503, b'{"error":"The demo is busy. Please try again shortly."}')
            if not token:
                token = secrets.token_urlsafe(24)
                SESSIONS[token] = Agent(DIALOGUE), Lock(), now
            agent, lock, _ = SESSIONS[token]
            SESSIONS[token] = agent, lock, now

        with lock:
            if (booking is not None and not screen(message) and not medication_request(message)
                    and not signals(message).intersection({"skin","airway","change"})):
                reply = agent.prepare_booking(booking["clinic"], booking["day"], booking["time"],
                                              booking["service"], booking.get("sedated") is True)
            else:
                reply = agent.run(message, web=True)
            department = agent.profile.department
            if not department and agent.profile.pending:
                department = agent.scenarios[agent.profile.pending]["department"]
            paused = bool(agent.profile.escalation)
        self.respond(200, json.dumps({"reply": reply, "paused": paused, "session": token, "department": department}).encode())


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=3000)
    args = parser.parse_args()
    with ThreadingHTTPServer(("0.0.0.0", args.port), Handler) as server:
        server.serve_forever()
