"""Patient-facing planning based on the course records and a reported appointment."""
from data.visit_plan import compose, MATERIALS
from datetime import datetime, timedelta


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
        arrival = datetime.strptime(time, "%H:%M") - timedelta(minutes=15)
        if arrival.day == 1:
            early, late = (arrival + timedelta(minutes=n) for n in bounds)
            parts.append(f"Example with check-in at {arrival:%H:%M}: finish around {early:%H:%M}–{late:%H:%M}.")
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
            f"{unit['centre_hours']} Phone: {unit['centre_phone']}. "
            f"{unit['centre_source']}")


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
        prep.append(skills.prep["special"]["menstruation"])
    items = [service["bring_for_registration"] if service else plan.get("consultation_materials", MATERIALS)]
    if review.get("bring"):
        items.insert(0, plan["case_materials"])
    if service:
        items.extend(["Bring your referral, medicine list and relevant previous results.", service["bring_for_this_test"]])
    if profile.fasting:
        items.append(skills.materials["fasting"])
    if profile.surgery:
        items.append(skills.materials["surgery"])
    escort = (service and service["companion"]) or plan.get("companion_note") or (
        "The supplied clinic information does not specify a mandatory escort. "
        "Confirm with the clinic if you need help during the visit.")
    if profile.age is not None and profile.age < 18:
        escort = skills.escort["child"] + " " + escort
    elif profile.mobility_support or (profile.age is not None and profile.age >= 65):
        escort = skills.escort["support"] + " " + escort
    if service_id in {"SVC013", "SVC014"} and profile.sedation:
        escort = skills.escort["required"] + " " + escort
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
        answer = "Same-day testing may be possible if the clinician requests it and the centre confirms availability."
    else:
        answer = "The available records cannot confirm same-day testing. Ask the centre to check availability."
    parts = [answer]
    if option:
        parts.append(f"Consultation estimate: {plan['consultation_allowance']}. {option['time_explanation']}")
    parts.extend([f"Test visit alone: {service['visit_planning_allowance']}, including the procedure ({service['procedure_duration']}).",
                  test_location(service), f"Call {service['centre_phone']} to confirm the request and time. {service['centre_hours']}",
                  service['bring_for_this_test'], "These are planning estimates. No appointment has been made."])
    return " ".join(parts)
