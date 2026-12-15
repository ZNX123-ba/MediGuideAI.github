"""Evaluate five declarative skills against this edition's uploaded tables."""
from datetime import datetime, timedelta
import re
from data.visit_plan import compose, navigation_reply, MATERIALS, DISCLAIMER, LINKS


def visit_plan(profile, service_id=""):
    plan = compose(profile.scenario, service_id or None)
    # Persistence despite treatment cannot be inferred from a reflux referral.
    if not service_id and profile.scenario == "KB010" and not re.search(
            r"persist\w* despite treatment", profile.symptoms, re.I):
        plan.update(options=[], case_note="Plan for the consultation first.",
                    test_note="Ask the specialist whether further investigation is relevant.")
    return plan


def navigation(profile, service_id=""):
    return navigation_reply(visit_plan(profile, service_id)).removesuffix(DISCLAIMER).rstrip()


def booking_summary(skills, profile):
    """Lead with the reported appointment. Only use an allowance for a known visit."""
    p = profile
    service = skills.services.get(p.service_id)
    when = " ".join(filter(None, (p.appointment_day, p.appointment_time or p.session)))
    if p.test_only:
        title = "Your requested test" if p.order_only else "Your booked test"
        subject = service["service_name"] + f" [{p.service_id}]"
        bounds = service.get(skills.time["test"])
        event = "test visit"
    else:
        title = "Your booked visit"
        subject = p.department
        subject += " · " + (service["service_name"] if service else "Consultation only")
        bounds = skills.reviews.get(p.scenario, {}).get(skills.time["consultation"])
        event = "consultation"
    if when:
        title += " · " + when
    if bounds and p.appointment_time:
        start = datetime.strptime(p.appointment_time, "%H:%M")
        subject += f"\nEstimated {event} finish: {finish(start, bounds)}."
    return title, subject


def additional_test_info(profile):
    """Keep the helper's option, directions and timing text separate from the booked pack."""
    if not profile.scenario or profile.pending or profile.test_only:
        return ""
    plan = visit_plan(profile, profile.service_id)
    if not plan["options"]:
        return plan.get("timing_note", "")
    # The clinic contact, consultation budget, materials and escort already have
    # dedicated sections. Preserve all option paragraphs from navigation_reply.
    paragraphs = navigation_reply(plan).split("\n\n")
    return "\n\n".join(part for part in paragraphs
                        if part.startswith(("Possible test:", "Requested test:"))
                        or any(part.startswith(o["name"] + ":") for o in plan["options"])
                        or part == plan.get("timing_note"))



def finish(start, bounds):
    def clock(minutes):
        end = start + timedelta(minutes=minutes)
        return end.strftime("%H:%M") + (" next day" if end.date() != start.date() else "")
    lo, hi = bounds
    if hi is None:
        return "no earlier than " + clock(lo)
    return clock(lo) if lo == hi else clock(lo) + "–" + clock(hi)


def timeline(rule, profile, review, service):
    time = profile.appointment_time
    start = datetime.strptime(time,"%H:%M") if time else None
    label = " ".join(filter(None,[profile.appointment_day, time or profile.session]))
    parts = [f"Appointment: {label or 'time to confirm'}. Course estimates only."]
    bounds = review.get(rule["consultation"])
    if not profile.test_only:
        if bounds:
            lo, hi = bounds
            parts.append(f"Consultation including registration and waiting: {lo}–{hi} minutes.")
            if start:
                parts.append(f"If check-in starts at {time}, estimated finish {finish(start,bounds)}.")
        else:
            parts.append("Consultation duration is unavailable. Confirm the finish time with the clinic.")
    if not service:
        return " ".join(parts + ["Only the consultation is included."])
    allowance = service[rule["test"]]
    parts.append(f"Test visit alone: {service[rule['allowance']]}. Procedure already included. {service[rule['scope']]}")
    if profile.test_only:
        if start:
            parts.append(f"Estimated finish {finish(start,allowance)}.")
        return " ".join(parts)
    schedule = next((x["scheduling"] for x in LINKS if x["triage_id"] == profile.scenario
                     and x["service_id"] == service["service_id"]), None)
    mode = rule["scheduling"].get(schedule)
    if mode == "separate":
        parts.append("Plan for a separate test date. Check the test letter for its start time.")
    elif mode and bounds:
        if mode == "integrated":
            parts.append("If included in the review, use the clinic’s quoted slot without adding time.")
        if start:
            total = [a+b if b is not None else None for a,b in zip(bounds,allowance)]
            parts.append(f"Only if booked back-to-back, estimated test start {finish(start,bounds)} "
                         f"and finish {finish(start,total)}. Confirm the actual slot with the team.")
    else:
        parts.append("The records do not confirm when the test fits into this visit. Check both times with the team.")
    return " ".join(parts)


def location(rule, service):
    if not service:
        return rule["unknown"]
    address = ", ".join(service[key] for key in rule["address"] if service.get(key))
    hours, phone = (service[k] for k in rule["contact"])
    enquiry = service[rule["kind"]] == rule["directions_only"]
    note = ("Directions desk only. The ordering team will confirm the test site." if enquiry
            else "Follow your test letter for the exact room.")
    return (f"{address}. {note} {service[rule['scope']]} "
            f"{'Reception' if enquiry else 'Centre'} hours: {hours} Phone: {phone}.")


def source_pack(skills, profile, service_id=""):
    review = {} if profile.test_only else skills.reviews.get(profile.scenario, {})
    service = skills.services.get(service_id) if service_id and (profile.booked or profile.order_only) else None
    plan = compose(profile.scenario,service_id or None) if review else {"consultation_materials":MATERIALS}
    prep = []
    if profile.pending:
        prep.append("The earlier symptom check is still open. Tell hospital staff about any current or worsening symptoms.")
    if service:
        instructions = service[skills.prep["confirmed"]]
        prep.append(f"{service['service_name']} [{service_id}]: {instructions}")
        for key, terms in skills.prep["special"].items():
            if getattr(profile,key) and not any(t in instructions.lower() for t in terms):
                concern = {"menstruating":"cycle restrictions","possible_pregnancy":"pregnancy precautions",
                           "fasting":"fasting instructions"}[key]
                prep.append(f"Confirm {concern} with the ordering team. This record does not specify them.")
    else:
        prep.append(skills.prep["unconfirmed"])
    items = [] if profile.test_only else [plan[k] for k in skills.materials["consultation"] if plan.get(k)]
    notes = [review.get(skills.escort["review"])]
    if service:
        items.extend(service[k] for k in skills.materials["confirmed"])
        notes.append(service[skills.escort["confirmed"]])
    escort = " ".join(dict.fromkeys(filter(None,notes))) or skills.escort["unknown"]
    return (" ".join(prep), timeline(skills.time,profile,review,service),
            " • ".join(dict.fromkeys(items)), escort, location(skills.wayfinding,service))


def service_question(skills, scenario, sid):
    from data.visit_plan import test_location
    service = skills.services[sid]
    plan = compose(scenario) if scenario in skills.reviews else {}
    option = next((o for o in plan.get("options", []) if o["service_id"] == sid), None)
    if option and option["scheduling"] == "later_visit":
        answer = "The visit plan lists a separate date for this test."
    elif option:
        answer = "Same-day testing depends on the clinician’s request and the centre’s availability."
    else:
        answer = "The available records cannot confirm same-day testing. Ask the centre to check availability."
    parts = [answer]
    if option:
        parts.append(f"Consultation estimate: {plan['consultation_allowance']}. {option['time_explanation']}")
    parts.extend([f"Test visit alone: {service['visit_planning_allowance']}, including the procedure ({service['procedure_duration']}).",
                  test_location(service), f"Call {service['centre_phone']} to confirm the request and time. {service['centre_hours']}",
                  "These are planning estimates. No appointment has been made."])
    return " ".join(parts)


def test_details(skills, scenario, sid, text, confirmed=False):
    """An enquiry is not evidence of an order."""
    s = skills.services[sid]
    low = text.lower()
    if re.search(r"\b(?:prep\w*|wear|fast\w*|period|eat|drink|water|pregnan\w*|bladder|instructions|food|menstruat\w*|companion|escort|family|alone|accompan\w*|sedation|take me home|materials|bring|checklist|documents|registration)\b",low):
        if not confirmed:
            return ("I cannot confirm personal instructions from a possible test. Has the ordering team "
                    "confirmed this exact test? Follow your test letter and check with the team.")
        if re.search(r"\b(?:companion|escort|family|alone|accompan\w*|sedation|take me home)\b",low):
            return s[skills.escort["confirmed"]]
        if re.search(r"\b(?:materials|bring|checklist|documents|registration)\b",low):
            return " ".join(s[k] for k in skills.materials["confirmed"])
        return s[skills.prep["confirmed"]]
    if re.search(r"\b(?:where|address|hours|open|phone|contact|location|floor|building|close)\b",low) and not re.search(r"same[ -]day|today|how long",low):
        return location(skills.wayfinding,s)
    info = service_question(skills,scenario,sid)
    if not re.search(r"same[ -]day|today",low):
        info = info.removeprefix("The available records cannot confirm same-day testing. Ask the centre to check availability. ")
    return info
