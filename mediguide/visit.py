"""Patient-facing planning based on the course records and a reported appointment."""
from data.visit_plan import compose, MATERIALS
from datetime import datetime, timedelta
from data.visit_plan import SERVICES


def duration(bounds):
    low, high = bounds
    if high is None:
        return f"at least {low} minutes"
    return f"{low} minutes" if low == high else f"{low}–{high} minutes"


def timeline(profile, review, service):
    bounds = review.get("consultation_minutes", [30, 60])
    day = profile.appointment_day
    time = profile.appointment_time
    heading = " ".join(filter(None, [day, time])) or profile.session or "Time to confirm"
    parts = [f"Appointment: {heading}. Allow {duration(bounds)} for registration, waiting and review (course estimate)."]
    if time:
        arrival = datetime.strptime(time, "%H:%M")
        if (arrival + timedelta(minutes=bounds[1])).day == 1:
            early, late = (arrival + timedelta(minutes=n) for n in bounds)
            parts.append(f"If check-in starts at {arrival:%H:%M}, finish around {early:%H:%M}–{late:%H:%M}.")
    if service:
        parts.append(f"Separate test visit: {duration(service['allowance_minutes'])}, including the procedure. "
                     f"Procedure estimate: {service['procedure_duration']}. "
                     f"{service['timing_scope']}")
    else:
        parts.append("Only the consultation is included.")
    return " ".join(parts)


def location(service, reception):
    unit = service or reception
    if not service:
        detail = ("Confirm the clinic room on your appointment letter. For directions, ask at "
                  "Specialist Outpatient Centre reception on 1/F. This is an enquiry point.")
    elif service["location_kind"] == "enquiry_point":
        detail = f"{unit['floor']} Specialist Outpatient Centre reception (directions only). {unit['location_scope']}"
    else:
        detail = f"{unit['centre']}, {unit['floor']}. {unit['location_scope']}"
    return (f"{unit['building']}. {detail} "
            f"{'Reception' if unit['location_kind'] == 'enquiry_point' else 'Centre'} hours: "
            f"{unit['centre_hours']} Phone: {unit['centre_phone']}.")


def source_pack(skills, profile, service_id=""):
    review = skills.reviews.get(profile.scenario, {})
    service = skills.services.get(service_id)
    plan = compose(profile.scenario, service_id or None) if review else {}
    prep = []
    if profile.pending in {"KB009", "KB010"}:
        prep.append("If you have sudden severe pain, vomit blood or pass black, sticky stools, "
                    "alert the nearest hospital nurse immediately.")
    elif profile.pending:
        prep.append("The earlier symptom check is still open. Tell the triage nurse about current or worsening symptoms.")
    if profile.scenario == "KB009":
        prep.append("Note where it hurts and how the pain relates to meals.")
    if service:
        prep.append(f"{service['service_name']} [{service_id}]: {service['preparation']}")
    else:
        prep.append("Bring your appointment letter. Follow any instructions on it. "
                    "A consultation alone does not establish a fasting or test requirement.")
    if profile.menstruating and service_id != "SVC004":
        prep.append("The records do not confirm cycle restrictions for this visit. Ask the ordering team.")
    items = [service["bring_for_registration"] if service else plan.get("consultation_materials", MATERIALS)]
    if review.get("bring"):
        items.insert(0, plan["case_materials"])
    if service:
        items.extend(["Bring your referral, medicine list and relevant previous results.", service["bring_for_this_test"]])
    if profile.surgery:
        items.append("Ask the surgical team to confirm any additional admission requirements.")
    escort = (service and service["companion"]) or plan.get("companion_note") or (
        "The supplied clinic information does not specify a mandatory escort. "
        "Confirm with the clinic if you need help during the visit.")
    if (profile.age is not None and profile.age < 18) or profile.department == "Paediatrics":
        escort = "Follow the paediatric team’s instructions for a parent or guardian. " + escort
    if service and plan.get("timing_note"):
        prep.append(plan["timing_note"])
    return (" ".join(prep), timeline(profile, review, service), " • ".join(items), escort,
            location(service, skills.services["SVC001"]))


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
                  service['bring_for_this_test'], "These are planning estimates. No appointment has been made."])
    return " ".join(parts)


def standalone_pack(profile, service_id):
    """A test on its own has no separate assumed consultation or appointment slot."""
    s = SERVICES[service_id]
    when = " ".join(x for x in (profile.appointment_day,profile.appointment_time) if x)
    window = f"{when}. " if when else ""
    lo,hi = s["allowance_minutes"]
    if profile.appointment_time and hi is not None:
        start = datetime.strptime(profile.appointment_time,"%H:%M")
        ends = [start+timedelta(minutes=n) for n in sorted({lo,hi})]
        if ends[-1].day == 1:
            window += "Estimated finish " + "–".join(t.strftime("%H:%M") for t in ends) + ". "
    window += (f"Test visit alone: {s['visit_planning_allowance']} (course estimate). "
               f"Procedure: {s['procedure_duration']}, already included. {s['timing_scope']}")
    escort = s['companion']
    if profile.age is not None and profile.age < 18:
        escort = "Confirm parent or guardian arrangements with the paediatric team. " + escort
    return (s["preparation"],window,s["bring_for_registration"]+" "+s["bring_for_this_test"],
            escort, location(s,None))


def test_details(skills, scenario, sid, text):
    """Give general test details conditionally, with no implicit booking."""
    import re
    s = SERVICES[sid]
    low = text.lower()
    info = service_question(skills, scenario, sid)
    if re.search(r"\b(?:fast\w*|eat|drink|water|food)\b",low) and not re.search(
            r"\b(?:fast\w*|eat\w*|drink\w*|water|food|fluid\w*|diet)\b", s["preparation"], re.I):
        return ("The available records cannot confirm food or drink restrictions for this test. "
                "Check the appointment letter or call the team. " + location(s,None))
    if re.search(r"\b(?:period|menstruat\w*)\b",low) and "period" not in s["preparation"].lower():
        return "The records do not specify cycle restrictions for this test. Ask the ordering team."
    if re.search(r"\b(?:prep\w*|wear|fast\w*|period|eat|drink|water|pregnan\w*|bladder|instructions|food|menstruat\w*)\b",low):
        return f"If this exact test is ordered, follow your appointment letter. {s['preparation']} {location(s,None)}"
    if re.search(r"\b(?:companion|escort|family|alone|accompan\w*|sedation|take me home)\b",low):
        return f"For this specific test: {s['companion']} {s['companion_basis']}"
    if re.search(r"\b(?:materials|bring|checklist|documents|registration)\b",low):
        return s["bring_for_registration"]+" "+s["bring_for_this_test"]
    if re.search(r"\b(?:where|address|hours|open|phone|contact|location|floor|building|close)\b",low) and not re.search(r"same[ -]day|today|how long",low):
        return location(s,None)
    if not re.search(r"same[ -]day|today",low):
        info = info.removeprefix("The available records cannot confirm same-day testing. Ask the centre to check availability. ")
    return info
