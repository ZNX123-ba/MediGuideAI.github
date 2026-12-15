"""Structured hospital logistics. All time slots and map coordinates are fictional."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def load(folder, name):
    return json.loads((ROOT / folder / f"{name}.json").read_text(encoding="utf-8"))


def rows(name, key):
    path = ROOT / "data" / f"{name}.jsonl"
    return {row[key]: row for line in path.read_text(encoding="utf-8").splitlines()
            if line.strip() for row in [json.loads(line)]}


class Skills:
    def __init__(self):
        self.prep = load("legacy/mock_skills", "prep_rules")
        self.time = load("legacy/mock_skills", "time_simulation")
        self.materials = load("legacy/mock_skills", "materials_checklist")
        self.escort = load("legacy/mock_skills", "escort_logic")
        self.map = load("legacy/mock_skills", "wayfinding")
        self.catalog = load("data", "exam_catalog")
        self.services = rows("service_directory", "service_id")
        self.reviews = rows("scenario_review", "triage_id")

    def precautions(self, profile, exam):
        key = self.prep["by_exam"].get(exam)
        result = [self.services[key]["preparation"]] if key else [
            self.prep["consultation_notes"].get(profile.department, self.prep["consultation"])
        ]
        for condition, applies in [
            ("menstruation", profile.menstruating),
            ("pregnancy", profile.possible_pregnancy and exam == "chest_xray"),
            ("fasting", profile.fasting),
        ]:
            if applies:
                result.append(self.prep["special"][condition])
        return " ".join(result)

    def timeline(self, profile, exam):
        rules = self.time
        session_name = profile.session or rules["department_sessions"].get(profile.department, "morning")
        session = rules[session_name]

        def to_minutes(value):
            hour, minute = map(int, value.split(":"))
            return hour * 60 + minute

        def clock(value):
            return f"{value // 60:02d}:{value % 60:02d}"

        start = to_minutes(session["start"])
        consultation = start + rules["registration_minutes"] + rules["waiting_minutes"]
        if profile.appointment_time:
            consultation = to_minutes(profile.appointment_time)
            start = consultation - rules["registration_minutes"]
        day = profile.appointment_day + " " if profile.appointment_day else ""
        end = consultation + rules["consultation_minutes"]
        steps = [f"Check-in {clock(start)}", f"consultation {clock(consultation)}–{clock(end)}"]
        if exam:
            block_start = end + rules["transfer_minutes"]
            end = block_start + rules["exam_allowances"][exam]
            steps.append(
                f"separate same-day exam block {clock(block_start)}–{clock(end)} "
                f"(about {rules['exam_durations'][exam]} min for the procedure, included)"
            )
            if exam == "bp_monitor":
                steps.append("return the monitor the next day at the unit's confirmed time")
        if consultation < to_minutes(session["start"]) or end > to_minutes(session["close"]):
            return (f"{day}Appointment {clock(consultation)}. Mock schedule: these blocks do not fit in the selected session. "
                    "Confirm a separate slot with the clinic. No combined finish time is available.")
        return f"Mock estimate {day}{clock(start)}–{clock(end)}. " + "; ".join(steps) + ". Confirm actual slots with the clinic."

    def checklist(self, profile, exam):
        result = [*self.materials["base"], self.materials["insurance"]]
        review = self.reviews.get(profile.scenario)
        if review and review.get("bring"):
            result.append(review["bring"])
        if exam:
            result.append(self.services[self.prep["by_exam"][exam]]["bring_for_this_test"])
        if profile.fasting:
            result.append(self.materials["fasting"])
        if profile.surgery:
            result.append(self.materials["surgery"])
        return " • ".join(result)

    def companion(self, profile, exam):
        rules = self.escort
        if exam in rules["required_if_sedated"] and profile.sedation:
            return rules["required"]
        if profile.age is not None and profile.age < 18:
            return rules["child"]
        if exam in rules["required_if_sedated"] and profile.sedation is None:
            return rules["unknown_sedation"]
        if profile.mobility_support or (profile.age is not None and profile.age >= 65):
            return rules["support"]
        return rules["optional"]

    def navigation(self, department, exam):
        directory = self.map
        clinic = directory["departments"].get(department)
        parts = [directory["label"], f"Clinic: {', '.join(clinic)}." if clinic else directory["unmapped"]]
        if exam:
            unit = self.catalog[exam]["unit"]
            parts.append(f"Exam: {', '.join(directory['exam_units'][unit])}.")
        return " ".join(parts)

    def pack(self, profile, exam):
        return (
            self.precautions(profile, exam),
            self.timeline(profile, exam),
            self.checklist(profile, exam),
            self.companion(profile, exam),
            self.navigation(profile.department, exam),
        )
