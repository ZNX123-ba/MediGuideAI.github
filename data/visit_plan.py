"""Return an English visit plan for a scenario selected after safety triage."""
import argparse
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parent


def load_rows(filename, key):
    records = (json.loads(line) for line in (ROOT / filename).read_text(encoding="utf-8").splitlines())
    return {row[key]: row for row in records}


TRIAGE = load_rows("knowledge_base.jsonl", "id") | load_rows("first_visit.jsonl", "id")
SERVICES = load_rows("service_directory.jsonl", "service_id")
REVIEWS = load_rows("scenario_review.jsonl", "triage_id")
LINKS = json.loads((ROOT / "test_links.json").read_text(encoding="utf-8"))
MATERIALS = ("Bring valid identification, the referral or discharge letter if available, "
             "a medicine list and relevant previous results. Bring your insurance card "
             "or claim form if applicable.")
TIMING = ("Course planning estimate for registration, waiting and clinical review. "
          "Test availability, waiting and travel between units can vary.")
DISCLAIMER = "This guide provides general information about where to seek care. Your clinician will decide which tests, if any, are appropriate."


def minutes_text(low, high):
    if high is None:
        return f"at least {low} minutes"
    if low == high:
        return f"about {low} minutes"
    return f"about {low}–{high} minutes"


def test_location(service):
    if service["location_kind"] == "enquiry_point":
        return (f"For directions at CUHK Medical Centre, ask the Specialist Outpatient Centre "
                f"reception on {service['floor']}. The ordering team will confirm the test site.")
    return (f"If arranged at CUHK Medical Centre, the service centre is the "
            f"{service['centre']} on {service['floor']}. Follow your test letter for the exact room.")


def compose(triage_id, ordered_service_id=None):
    row = TRIAGE[triage_id]
    if row["action"] != "department":
        return {"action": row["action"], "message": row["next_step"]}

    review = REVIEWS[triage_id]
    low, high = review["consultation_minutes"]
    consultation = minutes_text(low, high)
    plan = {"action": "department", "triage_id": triage_id, "clinic": row["department"],
            "reason": row["rationale"], "next_step": row["next_step"], "plan_type": review["plan_type"],
            "case_note": review["case_note"], "review_source": review["review_source"],
            "consultation_materials": MATERIALS, "case_materials": review["bring"],
            "consultation_allowance": consultation, "timing_basis": TIMING, "options": [],
            "disclaimer": DISCLAIMER}
    for key in ("companion_note", "timing_note"):
        if key in review:
            plan[key] = review[key]
    links = [link for link in LINKS if link["triage_id"] == triage_id]
    if ordered_service_id:
        matching = next((link for link in links if link["service_id"] == ordered_service_id), {})
        links = [{"service_id": ordered_service_id, "reason": "Exact test named on the patient's request.",
                  "source": "Patient-reported order. Confirm the test, unit and date against the request.",
                  "scheduling": matching.get("scheduling", "if_separate_slot")}]
        plan["plan_type"] = "confirmed_test_request"
    for link in links:
        sid = link["service_id"]
        service = SERVICES[sid]
        test_low, test_high = service["allowance_minutes"]
        schedule = link["scheduling"]
        combined = minutes_text(low + test_low, high + test_high if test_high is not None else None)
        if schedule == "later_visit":
            combined = None
            timing = (f"Plan {consultation} for this consultation. If booked, allow "
                      f"{service['visit_planning_allowance']} for the test on its own date.")
        elif schedule == "may_be_included":
            timing = (f"If the clinic includes the test in its review slot, use the clinic's quoted slot. "
                      f"If scheduled as two consecutive slots on the same day, allow {combined} in total.")
        else:
            timing = (f"If separately scheduled on the same day, allow {combined} in total. "
                      "If on another date, use the standalone test allowance for that visit.")
        option = {"service_id": sid, "name": service["service_name"],
                  "status": "ordered" if ordered_service_id else "possible",
                  "reason": link["reason"], "reason_source": link["source"],
                  "location_kind": service["location_kind"], "where": test_location(service),
                  "test_visit_allowance": service["visit_planning_allowance"],
                  "test_time_basis": service["visit_time_basis"], "scheduling": schedule,
                  "if_sequential_same_day": combined, "time_explanation": timing,
                  "time_scope": service["timing_scope"]}
        if ordered_service_id:
            option["test_instructions"] = {k: service[k] for k in (
                "preparation", "bring_for_registration", "bring_for_this_test", "companion", "building",
                "centre", "floor", "location_scope", "centre_hours", "centre_phone",
                "preparation_sources", "centre_source")}
            if "companion_note" in review:
                option["test_instructions"]["companion"] = review["companion_note"]
        plan["options"].append(option)
    if not links:
        plan["test_note"] = "Plan for the consultation only. A clinician can arrange a separate investigation if the assessment identifies a reason."
    return plan


def navigation_reply(plan):
    """Render one patient-facing message after the dialogue layer resolves eligibility."""
    if plan["action"] != "department":
        return plan["message"]
    lines = [f"Clinic to contact: {plan['clinic']}. {plan['next_step']}"]
    for option in plan["options"]:
        label = "Requested test" if option["status"] == "ordered" else "Possible test"
        lines.append(f"{label}: {option['name']}. {option['reason']} {option['where']}")
    if not plan["options"]:
        lines.append(f"{plan['case_note']} {plan['test_note']}")
    lines.append(f"For the consultation, allow {plan['consultation_allowance']} (course estimate).")
    for option in plan["options"]:
        lines.append(f"{option['name']}: {option['time_explanation']} {option['time_scope']}")
    if plan.get("timing_note"):
        lines.append(plan["timing_note"])
    lines.append(f"{plan['consultation_materials']} Helpful for this visit: {plan['case_materials']}")
    if plan.get("companion_note"):
        lines.append(plan["companion_note"])
    lines.append(plan["disclaimer"])
    return "\n\n".join(lines)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("triage_id", choices=TRIAGE)
    parser.add_argument("--ordered-service", choices=SERVICES)
    parser.add_argument("--reply", action="store_true", help="Print the patient-facing navigation reply.")
    args = parser.parse_args()
    plan = compose(args.triage_id, args.ordered_service)
    print(navigation_reply(plan) if args.reply else json.dumps(plan, ensure_ascii=False, indent=2))
