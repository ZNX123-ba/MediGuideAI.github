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
    previous = agent.profile.previous
    had_booking = agent.profile.booked or agent.profile.order_only
    discussed = agent.profile.discussed_service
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
    clinic = p.department or TRIAGE.get(p.pending, {}).get("department","")
    service = SERVICES.get(p.service_id,{}).get("service_name","")
    paused = bool(p.escalation or "Routine plan paused" in reply)
    state = {} if paused else dict(age=p.age,sex=p.sex,duration=p.duration,
        day=p.appointment_day,time=p.appointment_time,service=p.service_id,solo=p.test_only,
        clinic=clinic,booked=p.booked,serviceName=service)
    result = dict(reply=reply, session="local", paused=paused, department=clinic,
                  state=state,warm=bool(not paused and (clinic or p.booked or p.discussed_service)))
    if b:
        p.previous=text[:300]
    if (not b and discussed and discussed==p.discussed_service and not paused and not p.pending
            and not (p.booked or p.order_only or p.clarification or p.pending_exam)
            and "The available records do not confirm a department." in reply
            and text.strip().endswith("?")):
        result["dialogue"]=dict(visit=SERVICES[discussed]["service_name"],previous=previous,
                                question=text,lookup=True)
    if (not b and had_booking and (p.booked or p.order_only) and not paused and not p.pending
            and "Pending appointment" not in reply and "[Pre-Visit Prep Pack]" in reply
            and (text.endswith("?") or text.lower().startswith(("what","when","which","how","where","can ","do ","will ","is ","may ")))
            and not any(x in text.lower() for x in ("booked","scheduled","confirmed","cancel"))):
        result["dialogue"]=dict(visit=", ".join(filter(None,[clinic,service,p.appointment_day,p.appointment_time])),
                                previous=previous,question=text)
    return result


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


def focus_topic(question, model_choice, lookup=False):
    from mediguide.agent import followup_topic
    index = followup_topic(question,model_choice)
    if lookup:
        return json.dumps({"reply":agent.service_followup(index)})
    return json.dumps({"index": index})
