"""Local intent handling. A service lookup cannot select a diagnosis or confirm an order."""
import re
from data.visit_plan import SERVICES, REVIEWS, TRIAGE, compose
from .library import normal, ALIASES, ROUTING, WORKFLOW, DOCS
from .followup import NEGATIVE
from .rules import load

CLINICS = sorted({r["department"] for r in TRIAGE.values() if r["action"] == "department"})
UNKNOWN = ("The available records cannot confirm this. Please check with hospital staff "
           "or the team that issued your appointment letter.")
# Explicit policy for this edition. Prose from the files never runs as instructions.
if any(token not in WORKFLOW[section] for section, token in (
        ("1","routing_rules.json"), ("2","eligible visit card"), ("3","Where"),
        ("4","separate"), ("5","confirmed test"), ("6","general information"),
        ("7","time and materials"))):
    raise ValueError("Review the course workflow for this edition.")
if "consultation-first" not in DOCS["README.md"]:
    raise ValueError("Review the supplied planning conventions.")


class Directory:
    """Only the current service and case records can supply factual logistics."""
    def __init__(self):
        self.prep = load("skills","prep_rules")
        self.time = load("skills","time_simulation")
        self.materials = load("skills","materials_checklist")
        self.escort = load("skills","escort_logic")
        self.wayfinding = load("skills","wayfinding")

    services = SERVICES
    reviews = REVIEWS
    map = {"departments": CLINICS}
    catalog = {key:{"service":key,"aliases":sorted(names)} for key,names in ALIASES.items()}


ASK_TEST = re.compile(r"\b(?:get ready|ready for|prepare|prep|preparation|fast(?:ing)?|drink|eat|food|water|period|menstruat\w*|"
                       r"pregnan\w*|hours|open|close|phone|contact number|call|address|floor|where|location|"
                       r"how long|duration|same[ -]day|today|bring|wear|escort|companion|accompan\w*|alone|"
                       r"family|sedation|need to book|want to book|can i book|available|how (?:can|do) i book|"
                       r"information about|what about|how do i get|which centre|directions|which building|appointment time|what time|what about|tell me about|"
                       r"order(?:ed)?|test letter|instructions|requirements|checklist|materials|documents)\b",re.I)
UNSUPPORTED = re.compile(r"\b(?:fees?|price|costs?|payment|how much (?:is|does|will)|parking|bus routes?|"
                        r"insurance coverage|waiting list|next available slot|live availability|"
                        r"search (?:the )?(?:internet|web)|google|browse online|look (?:it )?up online|"
                        r"diagnose me|prescribe|treatments?|cure|what disease)\b|https?://",re.I)
NEGATED_TEST = re.compile(r"\b(?:no|without|not|never|haven't|didn't|don't)\s+(?:an? |the |any |have |need |booked )?(?:test|scan|exam|appointment|booked|ordered|scheduled|confirmed)\b",re.I)


def ambiguity(text, ids):
    if re.search(r"\b(?:with and without|without and with|with or without) contrast\b",text,re.I):
        return "Does your CT order specify intravenous contrast or no contrast? Please check the exact order."
    if len(ids)>1:
        return "Which single test should I look up first? Please give its exact name or service ID."
    if re.search(r"\b(?:pet scan|pet ct|holter|ambulatory ecg|24[ -]hour ecg|stress (?:test|echo|ecg)|sleep[- ]deprived eeg|sedated mri|mri with sedation)\b",text,re.I):
        return "The exact test is not covered here. Please confirm its name and instructions with the ordering team."
    if ids:
        return ""
    for pattern, question in [
        (r"\becg\b", "Is it a resting ECG or another type of recording? Only the resting ECG is listed here."),
        (r"\b(?:ultrasound|sonogram)\b", "Which area is named on your ultrasound order?"),
        (r"\bct\b", "Does the CT order specify intravenous contrast or no contrast?"),
        (r"\bx[ -]?ray\b", "Which body area and type of X-ray are on the order?"),
        (r"\bendoscopy\b", "What exact endoscopy is on your letter?")]:
        if re.search(pattern,text,re.I):
            return question
    return ""


def reference_case(key):
    record = ROUTING.get(key, TRIAGE[key])
    if key in ROUTING:
        return record["next_step"]
    plan = compose(key)
    return (f"Listed clinic: {record['department']}. {record['clarifying_question']} "
            f"For a matching visit, allow {plan['consultation_allowance']} (course estimate). "
            f"Bring: {plan['case_materials']} " + options_text(plan, reference=True))


def options_text(plan, reference=False):
    if not plan["options"]:
        return plan["test_note"]
    # Only describe possibilities. Do not infer an investigation from a referral.
    parts=[]
    for o in plan["options"]:
        if not reference and plan["triage_id"]=="KB010":
            parts.append("Ask the specialist whether a separate test is relevant if symptoms persist despite treatment.")
            continue
        parts.append(f"Only if requested: {o['name']} [{o['service_id']}]. {o['where']} "
                     f"Test visit alone: {o['test_visit_allowance']}. {o['time_explanation']}")
    return " ".join(parts)


def check_answer(key,text):
    """Resolve simple negative answers. Never treat a mixed question as a blanket yes."""
    number = int(key[2:]) if key.startswith("KB") else 0
    if not number:
        return ""
    low=text.lower().replace("’","'").strip()
    denial=bool(NEGATIVE.fullmatch(low) or re.fullmatch(
        r"(?:no[, ]+)?(?:i (?:feel|am) (?:fine|well|stable)|none of (?:them|those|these)|"
        r"no to all (?:three|of them)|no (?:other |new |warning )?symptoms)[.! ]*",low))
    routine=bool(re.search(r"\b(?:planned|stable|usual|routine|review|follow.up|as before)\b",low))
    if number in {*range(1,14),*range(18,22),*range(45,54)} and denial:
        return "clear"
    if number in {1,2,3,4,18,19,20,21,32,33,34,35,54,55,56} and routine and re.search(
            r"\b(?:no|not|none|without|unchanged|feel fine|well now)\b",low):
        return "clear"
    if number in {14,15,16,17,22,23,24,25,29,30,31,36,37,38,39,40,41,64} and re.search(
            r"\b(?:referral|referred|tests?|results?|discharge|review)\b",low) and re.search(
            r"\b(?:no|none|well|stable|fine|unchanged)\b",low):
        return "clear"
    if number in {61,62,63} and routine and re.search(r"\bno (?:immediate )?risk\b",low):
        return "clear"
    return ""


def resolve_exam(previous, reply):
    """Short answers only resolve the specific ambiguity that was just asked."""
    if not previous:
        return set()
    tests = [
        (r"\bct\b", [
            (r"\b(?:without (?:contrast|dye)|no (?:contrast|dye)|non contrast|plain)\b", "SVC005"),
            (r"\b(?:with (?:iv |intravenous )?(?:contrast|dye)|iv contrast|contrast enhanced)\b", "SVC006")]),
        (r"\b(?:ultrasound|sonogram)\b", [
            (r"\b(?:pelvic|pelvis|transvaginal|transabdominal pelvic)\b","SVC004"),
            (r"\b(?:upper abdomen|upper abdominal|liver|gallbladder)\b","SVC003"),
            (r"\b(?:breast|breasts)\b","SVC019"),
            (r"\b(?:kidney and bladder|renal tract|urinary tract)\b","SVC026"),
            (r"\b(?:heart|cardiac|transthoracic)\b","SVC012")]),
        (r"\becg\b",[(r"\bresting\b","SVC011")]),
        (r"\bx[ -]?ray\b",[(r"\bchest\b","SVC002"),(r"\bwrist\b","SVC020")])
    ]
    for pattern, choices in tests:
        if re.search(pattern,previous,re.I):
            return {sid for alias,sid in choices if re.search(alias,normal(reply))}
    return set()
