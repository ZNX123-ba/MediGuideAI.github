"""The active course edition. Historical uploads and source indexes are never queried."""
import hashlib
import json
import re
import sys
from pathlib import Path

from data.visit_plan import TRIAGE, SERVICES, REVIEWS, LINKS, compose

BASE = Path(__file__).resolve().parents[1] / "data"
FILES = (
    "knowledge_base.jsonl", "first_visit.jsonl", "routing_rules.json",
    "scenario_review.jsonl", "test_links.json", "service_directory.jsonl",
    "visit_cards.txt", "service_cards.txt", "Pathway_Index.md", "workflow.txt",
    "README.md", "visit_plan.py", "export_cards.py",
)


def edition():
    if sys.platform == "emscripten":
        return {name: (BASE / name).read_text(encoding="utf8") for name in FILES}
    manifest = json.loads((BASE / "manifest.json").read_text())
    texts = {}
    for filename, meta in manifest.items():
        name = filename.split("-", 1)[1]
        if meta["role"] not in {"current", "helper"} or name not in FILES:
            continue
        raw = (BASE / "uploads" / filename).read_bytes()
        if hashlib.sha256(raw).hexdigest() != meta["sha256"] or name in texts:
            raise ValueError(f"Unknown revision or duplicate: {name}")
        if (BASE / name).exists() and (BASE / name).read_bytes() != raw:
            raise ValueError(f"Runtime file does not match the current upload: {name}")
        texts[name] = raw.decode("utf-8-sig")
    return {name: texts[name] for name in FILES}


DOCS = edition()
ROUTING = {row["id"]: row for row in json.loads(DOCS["routing_rules.json"])}
if ROUTING != {k: v for k, v in TRIAGE.items() if v["action"] != "department"}:
    raise ValueError("Priority rules disagree with the course edition")


def cards(name):
    return {part.split()[0]: part.strip() for part in DOCS[name].split("\n===\n") if part.strip()}


VISITS, EXAMS = cards("visit_cards.txt"), cards("service_cards.txt")
NOTES = {p.split()[0]: p.strip() for p in DOCS["Pathway_Index.md"].split("\n### ")[1:]}
WORKFLOW = dict(re.findall(r"(?m)^(\d+)\. (.+)$", DOCS["workflow.txt"]))
if set(VISITS) != set(REVIEWS) or set(NOTES) != set(REVIEWS) or set(EXAMS) != set(SERVICES):
    raise ValueError("Missing scenario or service card")
if any(x["triage_id"] not in VISITS or x["service_id"] not in EXAMS for x in LINKS):
    raise ValueError("Invalid investigation link")
if set(WORKFLOW) != set("1234567"):
    raise ValueError("Review the workflow before publishing a new edition")


def references(keys):
    return {"pathways": {k: NOTES[k] for k in keys if k in NOTES},
            "workflow_reference": DOCS["workflow.txt"],
            "scope": DOCS["README.md"].split("## File guide")[0]}


def clean(text):
    """Keep local content and strip outbound citations from every rendered excerpt."""
    text = re.sub(r"\[([^\]]+)\]\(https?://[^)]+\)", r"\1", text)
    text = re.sub(r"(?im)^[a-z /-]+:[ \t]*https?://.*$", "", text)
    return re.sub(r"(?i)(?:https?://|www\.)\S+", "", text).strip()


def normal(text):
    return " ".join(re.findall("[a-z0-9]+", text.lower()))


# The matcher recognizes word variants. It cannot add a service, duration or instruction.
VARIANTS = {
    "SVC001": ("blood draw", "blood tests", "blood work", "bloodwork"),
    "SVC003": ("abdominal ultrasound", "abdominal b ultrasound", "gallbladder ultrasound"),
    "SVC004": ("pelvic b ultrasound",),
    "SVC005": ("ct without contrast", "plain ct", "ct scan without contrast"),
    "SVC006": ("ct with contrast", "ct scan with contrast", "contrast ct"),
    "SVC007": ("mri",),
    "SVC008": ("bone density scan",),
    "SVC011": ("resting ekg", "resting electrocardiogram"),
    "SVC012": ("transthoracic echocardiogram",),
    "SVC015": ("24 hour blood pressure monitor", "ambulatory blood pressure monitoring",
               "24 hour blood pressure monitoring", "blood pressure monitor fitting"),
    "SVC017": ("nerve conduction study",),
    "SVC019": ("breast ultrasound",),
    "SVC020": ("wrist x ray",),
    "SVC021": ("uroflowmetry",),
    "SVC023": ("audiometry", "hearing test"),
    "SVC024": ("nasendoscopy",),
    "SVC025": ("visual field test",),
}
ALIASES = {sid: {normal(t) for t in [sid, s["service_name"], *s["search_terms"].split("; "),
                                     *VARIANTS.get(sid, ())] if t}
           for sid, s in SERVICES.items()}


def named_services(text):
    tokens = " " + normal(text) + " "
    found = {sid for sid, names in ALIASES.items() if any(" " + t + " " in tokens for t in names)}
    # Avoid choosing a contrast exam just because "non-contrast CT" contains "contrast CT".
    if "SVC005" in found and "non contrast ct" in tokens and "with contrast" not in tokens:
        found.discard("SVC006")
    return found


def extra_segments():
    """Five local search vectors per service and per visit plan. Never used to infer an order."""
    out = {}
    for sid, row in SERVICES.items():
        out[sid] = [row["service_name"], row["search_terms"], row["preparation"],
                    " ".join(row[k] for k in ("bring_for_this_test", "bring_for_registration", "companion")),
                    " ".join(row[k] for k in ("centre", "floor", "centre_hours", "procedure_duration",
                                              "visit_planning_allowance", "timing_scope", "location_scope"))]
    for cid, review in REVIEWS.items():
        options = compose(cid)["options"]
        out["plan-" + cid] = [review["case_note"], review["bring"],
                               " ".join(x["name"] + " " + x["reason"] for x in options) or review["plan_type"],
                               " ".join(x["where"] for x in options) or TRIAGE[cid]["department"],
                               (" ".join(review.get(k, "") for k in ("timing_note", "companion_note")) + " " +
                                " ".join(x["time_explanation"] for x in options)).strip() or review["plan_type"]]
    return out
