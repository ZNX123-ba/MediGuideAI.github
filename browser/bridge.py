"""In-memory API for the GitHub Pages edition. No HTTP endpoints or remote dialogue."""
import json
from copy import copy

from mediguide.agent import Agent
from mediguide.catalog import search
from mediguide.guidance import CLINICS
from mediguide.library import FILES, SERVICES, TRIAGE, ROUTING
from mediguide.safety import screen, medication_request, signals
from mediguide.search import INDEX, NeedsSearch

agent = Agent(course_only=True)


def request(path, data):
    global agent
    if path == "/api/departments":
        return [(name, "") for name in CLINICS]
    if path == "/api/files":
        return FILES
    if path == "/api/services":
        return [(k, r["service_name"]) for k, r in SERVICES.items()]
    if path == "/api/search":
        return search(data["query"][:1500])
    if path != "/api/chat":
        raise ValueError("Unknown local request")
    if not data.get("session"):
        agent = Agent(course_only=True)
    b = data.get("booking")
    text = data.get("message", "")
    # Only structured form submissions may use the booking path.
    if (b and b["clinic"] in [*CLINICS, "TEST_ONLY"] and (not b["service"] or b["service"] in SERVICES)
            and not screen(text, agent.profile.possible_pregnancy) and not medication_request(text)
            and not signals(text).intersection({"skin", "airway", "change"})
            and not any(r["utterance"].lower() in text.lower() for r in ROUTING.values())):
        reply = agent.prepare_booking(b["clinic"], b["day"], b["time"], b["service"], b.get("sedated") is True)
    else:
        reply = agent.run(text, web=True)
    p = agent.profile
    return dict(reply=reply, session="local", paused=bool(p.escalation),
                department=p.department or TRIAGE.get(p.pending, {}).get("department", ""))


def respond(path, raw):
    global agent
    previous = agent
    before = copy(agent.profile)
    try:
        data = json.loads(raw)
        INDEX.similarities = data.get("similarities")
        return json.dumps(request(path, data))
    except NeedsSearch as query:
        # Resume after local encoding without applying the same user turn twice.
        previous.profile = before
        agent = previous
        return json.dumps({"encode":str(query)})
    finally:
        INDEX.similarities = None
