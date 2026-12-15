"""Stateful orchestration with constrained model interpretation and fixed rendering."""
import re
from dataclasses import asdict, dataclass

from .followup import HEARING, NEGATIVE, CLARIFY, hearing_reply
from .booking import CANCELLED, CONFIRMED, DAY, booked_clinic, read_time
from .rules import Skills, rows
from .search import INDEX
from data.visit_plan import LINKS
from .context import context, named_services, topic_match
from .visit import source_pack, test_details, standalone_pack
from .library import ROUTING, ALIASES, normal
from .guidance import (Directory, UNKNOWN, ASK_TEST, UNSUPPORTED, NEGATED_TEST,
                       check_answer, ambiguity, reference_case, options_text, resolve_exam)
from .safety import medication_request, normalize_message, screen, signals

DISCLAIMER = ("Disclaimer: I am an AI triage assistant. This suggestion is for reference only and does not "
              "constitute a medical diagnosis. Please consult a doctor for professional medical advice.")
PACK_LABELS = ("Exam Precautions", "Estimated Timeline", "Materials Checklist", "Escort Advice", "Navigation")
AGE = re.compile(r"\b(?:age\s*[:=]?\s*|i(?: am|'m)\s+)(\d{1,3})\b|\b(\d{1,3})[- ]year[s -]*old\b", re.I)
SEX = re.compile(r"\b(female|male|woman|man|nonbinary|non-binary|prefer not to say)\b", re.I)
DURATION = re.compile(r"\b(?:\d+|a|one|two|three|four|five|six|several)\s+(?:seconds?|minutes?|hours?|days?|weeks?|months?|years?)\b", re.I)
SAFE = re.compile(r"\b(?:none of (?:those|these)(?: symptoms)?|no (?:red flags|warning signs|other symptoms))\b", re.I)
ASTHMA_CLEAR = re.compile(r"\b(?:no (?:increased |worsening )?breathlessness|breathing (?:is )?(?:normal|unchanged)|no shortness of breath)\b.*\b(?:no blood|haven't coughed up blood|not coughing up blood)\b", re.I)
ASTHMA_WARNING = re.compile(r"\b(?:more breathless than usual|worsening breathlessness|breathing (?:is )?worse)\b", re.I)
ABDOMINAL_CLEAR = re.compile(
    r"\b(?:no|never|haven't|have not)\b.*(?:vomit(?:ed|ing)? blood|blood in (?:my )?vomit|thrown up blood)"
    r".*(?:black|tarry) (?:stools?|poo)", re.I
)
EAR_YES = re.compile(r"^(?:yes|yeah|yep)[.!]?$", re.I)
DEFAULT_ROUTING = (
    ("KB009", r"(?=.*\b(?:recurr\w*|ongoing|for (?:\w+ )?weeks?)\b)(?=.*\b(?:upper (?:stomach|abdominal|belly) pain|stomach pain|abdominal pain)\b)(?=.*\b(?:after (?:meals|eating)|postprandial)\b)"),
    ("KB046", r"\btinnitus\b|\bring(?:ing)? in (?:my |the |one )?(?:(?:left|right) )?ears?\b|\bear.{0,35}\bring(?:ing)?\b"),
    ("KB007", r"\basthma\b.*\b(?:stable|usual review|follow[ -]?up)\b"),
    ("KB002", r"\b(?:blood pressure|hypertension)\b.*\b(?:follow[ -]?up|monitor|review)\b"),
)
NOT_READY = "Pending appointment confirmation."


@dataclass
class Profile:
    age: int | None = None
    sex: str = ""
    duration: str = ""
    symptoms: str = ""
    department: str = ""
    scenario: str = ""
    pending: str = ""
    escalation: str = ""
    discussed_service: str = ""
    test_only: bool = False
    pending_exam: str = ""
    skin_reported: bool = False
    medicine_reported: bool = False
    emergency_help: bool = False
    first_visit_clear: bool = False
    clarification: str = ""
    booked: bool = False
    appointment_time: str = ""
    appointment_day: str = ""
    exam: str = ""
    service_id: str = ""
    session: str = ""
    fasting: bool = False
    menstruating: bool = False
    possible_pregnancy: bool = False
    surgery: bool = False
    mobility_support: bool = False
    sedation: bool | None = None


def render(department, action="", pack=None):
    items = pack or (NOT_READY,) * 5
    lines = ["[Department Recommendation]", department]
    if action:
        lines.append(action)
    lines.append("[Pre-Visit Prep Pack]")
    lines.extend(f"{i}. {label}: {value}" for i, (label, value) in enumerate(zip(PACK_LABELS, items), 1))
    return "\n".join([*lines, "[Disclaimer]", DISCLAIMER])


def wording(text):
    patient = re.split(r"\b(?:eligible when|clarify first|clinic scope|visit assessment)\s*:", text, maxsplit=1, flags=re.I)[0]
    prefix = re.split(r"\bpatient wording\s*:\s*", patient, maxsplit=1, flags=re.I)
    return " ".join(prefix[-1].lower().replace("’", "'").strip(" .!?\"“”\n").split())


class Agent:
    def __init__(self, dialogue=None, in_hospital=True, course_only=False):
        self.profile = Profile()
        self.dialogue = dialogue
        self.in_hospital = in_hospital
        self.skills = Directory() if course_only else Skills()
        self.records = rows("knowledge_base", "id") | rows("first_visit", "id")
        self.records.update(ROUTING)
        self.scenarios = {key: row for key, row in self.records.items() if row["action"] == "department"}
        self.priority = {wording(r["utterance"]): r for r in ROUTING.values()}
        self.examples = {wording(row["utterance"]): key for key, row in self.scenarios.items()}

    def urgent(self, code, urgent_only=False):
        self.clear_booking()
        self.profile.escalation = code
        self.profile.department = self.profile.scenario = self.profile.pending = self.profile.exam = ""
        where = ("Alert the nearest hospital triage nurse now."
                 if self.in_hospital else ("Seek urgent clinical assessment now." if urgent_only
                 else "Call your local emergency services now. In Hong Kong, call 999."))
        reason = ""
        if self.profile.skin_reported:
            reason = ("Tell staff about the skin symptoms and the medicine you took. "
                      "Show them the medicine name or package if available. Say when you took it and when the symptoms began."
                      if self.profile.medicine_reported else
                      "Tell staff when the skin symptoms began, where they are spreading and about any recent medicines or foods.")
            if not self.profile.emergency_help:
                reason += (" If your lips, tongue or throat swell, you have trouble breathing or swallowing, "
                           "or you feel faint, ask staff for emergency help immediately.")
        if self.profile.emergency_help:
            where = ("Ask the nearest hospital staff for emergency help now." if self.in_hospital
                     else "Call your local emergency services now.")
            reason = "Tell them about the new warning symptoms immediately. " + reason
        elif code == "LOCAL-CHANGE":
            reason = ("Your symptoms have changed. Tell staff what changed and when. "
                      "The earlier visit plan is paused until a clinician assesses this change.")
        elif code == "R014":
            reason = ("You mentioned a possible drop in hearing. Tell staff which ear is affected and when it changed. "
                      "If you meant blockage alone, explain that correction to the nurse.")
        if code in ROUTING and ROUTING[code]["action"] == "urgent":
            reason = (reason + " " + ROUTING[code]["next_step"]).strip()
        return render(where if code.startswith("LOCAL-") else f"{where} [{code}]", reason, pack=("Routine plan paused for assessment.",) * 5)

    def clear_booking(self):
        p = self.profile
        p.discussed_service = p.pending_exam = ""
        p.test_only = False
        p.booked = False
        p.service_id = p.exam = p.session = p.appointment_time = p.appointment_day = ""
        p.fasting = p.surgery = False
        p.sedation = None

    def extract(self, text, interpreted):
        profile = self.profile
        age = AGE.search(text)
        if not age and "age" in interpreted:
            age = AGE.search("age " + interpreted["age"])
        if age:
            years = int(age.group(1) or age.group(2))
            if 0 <= years <= 120:
                profile.age = years
        sex = SEX.search(text)
        if sex:
            profile.sex = sex.group().lower()
        duration = DURATION.search(text)
        if duration:
            profile.duration = duration.group()
        if interpreted.get("symptoms") and not profile.symptoms:
            profile.symptoms = interpreted["symptoms"]

        lower = text.lower().replace("’", "'")
        if CANCELLED.search(lower):
            self.clear_booking()
            return
        if CONFIRMED.search(lower) and not re.search(r"\b(?:if|before|once|whether) i (?:have )?booked", lower):
            clinic = booked_clinic(lower, self.skills.map["departments"])
            if clinic and not profile.pending and clinic != profile.department:
                self.clear_booking()
                profile.department = clinic
                profile.scenario = ""
            profile.booked = True

        for name, pattern in {
            "fasting": r"(?:asked|instructed|told)(?: me)? to fast|fasting (?:was|is) (?:ordered|required)",
            "menstruating": r"on my period|currently menstruating",
            "possible_pregnancy": r"might be pregnant|possibly pregnant|could be pregnant",
            "surgery": r"might need surgery|surgery (?:is )?(?:possible|planned)|scheduled for surgery",
            "mobility_support": r"wheelchair|mobility (?:support|assistance)|difficulty walking",
        }.items():
            if re.search(pattern, lower):
                setattr(profile, name, True)
        if re.search(r"\b(?:without (?:any )?sedation|no sedation|unsedated)\b", lower):
            profile.sedation = False
        elif re.search(r"\b(?:with sedation|sedated|painless gastroscopy|painless colonoscopy)\b", lower):
            profile.sedation = True

        if not profile.booked:
            return
        day = DAY.search(lower)
        if day:
            profile.appointment_day = day.group().capitalize()
        time = read_time(lower)
        if time:
            profile.appointment_time = time
            profile.session = "morning" if time < "13:00" else "afternoon"
        elif re.search(r"\b(morning|afternoon)\b", lower):
            profile.session = "morning" if "morning" in lower else "afternoon"
            profile.appointment_time = ""
        exams = [key for key, row in self.skills.catalog.items() if any(
            re.search(r"\b" + re.escape(alias) + r"\b", lower) for alias in row["aliases"])]
        if "consultation only" in lower:
            profile.exam = ""
            profile.sedation = None
            profile.fasting = False
        elif len(exams) == 1:
            profile.exam = exams[0]
        elif exams:
            profile.exam = ""
        if re.search(r"\b(?:ultrasound|b-ultrasound|x[ -]?ray)\b", lower) and not exams:
            profile.exam = ""

    def prepare_booking(self, clinic, day, time, service_id="", sedated=False):
        p = self.profile
        if p.escalation:
            return self.urgent(p.escalation, p.escalation == "R014")
        if clinic == "TEST_ONLY":
            if service_id not in self.skills.services:
                return render("Please select the exact test on your order.")
            self.clear_booking()
            p.department = p.scenario = ""
            p.booked = p.test_only = True
            p.appointment_day, p.appointment_time = day, time
            p.discussed_service = p.service_id = service_id
            return self.booking_reply()
        if p.department and p.department != clinic:
            self.clear_booking()
            p.scenario = ""
        if p.pending:
            p.scenario = p.pending if self.scenarios[p.pending]["department"] == clinic else ""
        p.booked = True
        p.department = clinic
        p.appointment_day, p.appointment_time = day, time
        p.test_only = False
        p.pending_exam = ""
        p.discussed_service = p.service_id = service_id
        p.sedation = sedated
        p.exam = next((key for key, row in self.skills.catalog.items() if row["service"] == service_id), "")
        return self.booking_reply()

    def booking_reply(self):
        p = self.profile
        if p.test_only and p.service_id:
            sid = p.service_id
            return render(f"Your booked test · {self.skills.services[sid]['service_name']} [{sid}]",
                          pack=standalone_pack(p, sid))
        heading = f"Your booked visit · {p.department}"
        if p.scenario:
            heading += f" [{p.scenario}]"
        return render(heading, pack=source_pack(self.skills, p, p.service_id))

    def run(self, text, *, web=False):
        if web:
            self.skills = Directory()
        return self._turn(text, web=web)

    def _turn(self, text, *, web=False):
        text = normalize_message(text)
        p = self.profile
        lookup = re.fullmatch(r"(?:show |look up |find )?(?:record )?((?:KB|NEW|R)\d{3})[.?]?",text,re.I)
        if lookup and lookup[1].upper() in self.records and not p.escalation:
            record = self.records[lookup[1].upper()]
            return render(f"Reference · {record['id']} · {record['topic']}",
                          reference_case(record["id"]) + " For personal navigation, describe your current symptoms or referral.")
        exact = self.examples.get(wording(text))
        reported = text
        if exact:
            # Ignore only verbatim generated eligibility notes, preserving any patient text after them.
            condition = self.scenarios[exact]["condition"]
            for note in (condition, condition.split(".", 1)[0] + "."):
                reported = re.sub(r"eligible when\s*:\s*" + re.escape(note), "", reported, count=1, flags=re.I)
        changes = signals(reported)
        p.skin_reported |= "skin" in changes
        p.medicine_reported |= "medicine" in changes
        priority = self.priority.get(wording(text))
        # A literal priority example can be followed by another question or a request for a test.
        if not priority:
            priority = next((rule for phrase, rule in self.priority.items()
                             if wording(text).startswith(phrase + "?") or wording(text).startswith(phrase + ".")), None)
        code = screen(reported, p.possible_pregnancy)
        if priority and priority["action"] in {"urgent","emergency"}:
            if not code or priority["action"] == "emergency" or ROUTING.get(code, {}).get("action") == "urgent":
                code = priority["id"]
        if "airway" in changes or (p.skin_reported and (
                "with_skin" in changes or code in {"R003", "R013", "E-UNCONSCIOUS"})):
            p.emergency_help = True
            return self.urgent(code or "LOCAL-AIRWAY")
        if p.skin_reported:
            if code:
                p.emergency_help = True
            return self.urgent(code or p.escalation or "LOCAL-SKIN", urgent_only=not p.emergency_help)
        asked = p.pending
        hearing = hearing_reply(reported, asked in HEARING)
        if p.scenario in HEARING and not asked and hearing_reply(reported, True) == "urgent" and re.search(
                r"\b(?:hearing|hear|dropped|deaf)\b", reported, re.I):
            hearing = "urgent"
        if not code and hearing == "urgent":
            code = "R014"
        if not code and p.pending == "KB010" and not CONFIRMED.search(text) and (
                re.match(r"^(?:yes|yeah|yep)\b", text, re.I) or re.fullmatch(r"i (?:have|did)[.! ]*", text, re.I)):
            code = "KB010"
        if not code and p.pending == "KB009" and EAR_YES.fullmatch(text):
            code = "R007"
        if code:
            return self.urgent(code, urgent_only=ROUTING.get(code, {}).get("action") == "urgent")
        if p.escalation:
            if p.escalation == "R014" and hearing_reply(reported, True) == "clear":
                return render("You clarified that the ear feels blocked. [R014]",
                              "Because you previously reported a possible hearing drop, please tell the on-site triage nurse now about both descriptions.",
                              pack=("Routine plan paused for assessment.",) * 5)
            return self.urgent(p.escalation, p.escalation == "R014")
        if hearing == "uncertain":
            return self.urgent("R014", True)
        if medication_request(text) or (priority and priority["action"] == "handoff"):
            return render(ROUTING["R022"]["next_step"] + " [R022]",
                          pack=("Routine plan paused for medication guidance.",) * 5)
        if not text:
            return render("Describe the reason for your visit.")
        if asked in {"KB001","KB002","NEW001"} and (
                EAR_YES.fullmatch(text) or re.search(r"\b(?:but |now |i (?:am|feel) )(?:breathless|short of breath|faint|like i might faint)\b",text,re.I)):
            return self.urgent(asked, True)
        if (asked and not exact and not priority and not CONFIRMED.search(text)
                and asked not in HEARING and re.fullmatch(r"(?:yes|yes i do|i do|yes i have)[.! ]*",text,re.I)
                and self.scenarios[asked]["clarifying_question"].startswith(("Have you developed", "Are you more breathless", "Have you suddenly lost", "Has your vision"))):
            return self.urgent(asked, True)
        services = named_services(text)
        scheduling = ASK_TEST.search(text)
        # A new concern takes precedence over logistics, including a new test question.
        simultaneous = next((k for k,v in CLARIFY.items() if re.search(v,text,re.I)), "")
        if simultaneous and not exact and not priority and not p.clarification:
            priority = ROUTING[simultaneous]
        explicit_booking = CONFIRMED.search(text) and not CANCELLED.search(text) and not re.search(
            r"\b(?:if|before|once|whether) i (?:have )?booked",text,re.I)
        if web and not (exact or priority):
            if re.search(r"\b(?:no|without) (?:a |an )?(?:resting )?(?:ecg|ekg|mri|blood test|ultrasound|scan|test|gastroscopy|colonoscopy)\b",text,re.I):
                services = set()
                p.service_id = p.exam = p.discussed_service = ""
            if UNSUPPORTED.search(text) or (re.search(r"\bSVC\d+\b",text,re.I) and not services):
                return render(UNKNOWN)
            if "change" in changes and (p.booked or p.pending or p.department) and not explicit_booking:
                return self.urgent("LOCAL-CHANGE",True)
            if re.search(r"\b(?:pet[ -]?(?:ct|scan)|holter|stress (?:ecg|echo)|sedated mri|mri with sedation|sleep[- ]deprived eeg)\b",text,re.I):
                p.discussed_service = ""
                return render(UNKNOWN, "Follow the instructions for the exact test on your letter.")
            if p.pending_exam and not services and not CANCELLED.search(text):
                services = resolve_exam(p.pending_exam,text)
            if p.pending_exam and services:
                scheduling = True
            if re.search(r"\b(?:test|scan|order|ecg|x[ -]?ray|ultrasound|ct|endoscopy|holter|mri|eeg)\b", text, re.I) or services:
                check = ambiguity(text,services)
                if check and (scheduling or explicit_booking or len(text.split())<=5 or len(services)>1 or p.pending_exam
                              or re.search(r"\b(?:contrast|ecg|holter|pet scan)\b", text,re.I)):
                    if explicit_booking:
                        self.extract(text,{})
                        p.service_id = p.exam = p.discussed_service = ""
                    p.pending_exam = text
                    return render(check)
            if not services and not CANCELLED.search(text) and not p.pending_exam:
                last = p.service_id or p.discussed_service
                if last and ((scheduling and not explicit_booking)
                             or (explicit_booking and re.search(r"\b(?:it|that test|this test|that scan)\b",text,re.I))) and not re.search(
                        r"\b(?:consultation only|different|another|new|scan|surgery|test called|instead|PET|CT|x[ -]?ray|ultrasound|exam called)\b",text,re.I):
                    services = {last}
            if p.pending_exam and services:
                if len(services)==1 and not explicit_booking:
                    # Keep the original question, including its requested detail.
                    text = p.pending_exam + " " + text
                p.pending_exam = ""
                explicit_booking = explicit_booking or p.booked
            if not services and scheduling and not (p.booked or p.pending or p.department or explicit_booking) and re.search(
                    r"\b(?:scan|test|procedure|imaging|exam|operation)\b",text,re.I):
                return render("What exact test is listed on your order?", UNKNOWN)
        if not web and not services and scheduling and p.discussed_service and re.search(r"\b(?:it|that|this test|same day)\b",text,re.I):
            services = {p.discussed_service}
        direct = len(services)==1 and (normal(text) in ALIASES[next(iter(services))] or
                                      re.search(r"\bSVC\d{3}\b",text,re.I))
        inquiry = len(services)==1 and (scheduling or direct) and (web or not p.booked) and not (exact or explicit_booking or priority or CANCELLED.search(text))
        if web and len(services)==1 and not (exact or priority or CANCELLED.search(text)):
            sid = next(iter(services))
            # "ENT" inside the name of SVC024 does not establish a separate consultation.
            booking_text = re.sub(re.escape(self.skills.services[sid]["service_name"]), "", text, flags=re.I)
            if (explicit_booking and not NEGATED_TEST.search(text) and
                    not (booked_clinic(booking_text,self.skills.map["departments"]) or p.department or p.pending)
                    and not re.search(r"\b(?:might|maybe|do i need|should i|if i)\b",text,re.I)):
                self.extract(booking_text,{})
                p.department = p.scenario = ""
                p.booked = p.test_only = True
                p.discussed_service = p.service_id = sid
                return self.booking_reply()
            if p.test_only and p.booked and sid == p.service_id and not inquiry:
                self.extract(text,{})
                return self.booking_reply()
        if web and p.test_only and p.booked and (read_time(text) or DAY.search(text)) and not (explicit_booking or priority or exact or scheduling):
            self.extract(text,{})
            return self.booking_reply()
        if inquiry and re.search(r"\b(?:chest pain|breathless|short of breath|might faint|feel faint)\b",text,re.I) and not re.search(r"\b(?:no|without)\b",text,re.I):
            return self.urgent("reported warning sign")
        candidate = exact or next(
            (key for key, pattern in DEFAULT_ROUTING if re.search(pattern, text, re.I)), "")
        if not candidate and not priority:
            candidate = topic_match(reported, self.scenarios)
        if not candidate and not p.booked and not asked and re.search(r"\bear\b.{0,30}\b(?:blocked|blooked|plugged|buzzing)\b|\bblocked ear\b", text, re.I):
            candidate = "KB046"
        hits = None
        # Screening, direct matches and active follow-ups take precedence over similarity.
        if not (inquiry or priority or candidate or p.pending or p.department or p.booked or p.clarification
                or CONFIRMED.search(text) or re.search(r"\b(?:no|not|never|without|denies|don't|haven't)\b",text,re.I)):
            hits = INDEX.query(reported)
            key = INDEX.candidate(hits)
            if key:
                match = INDEX.records[key]
                if match["action"] in {"urgent", "emergency"}:
                    return self.urgent(key, match["action"] == "urgent")
                if match["action"] == "handoff":
                    return render(match["next_step"] + f" [{key}]", pack=("Routine plan paused for medication guidance.",)*5)
                if match["action"] == "clarify":
                    priority = match
                elif not any(re.search(v,text,re.I) for v in CLARIFY.values()):
                    candidate = key
        if candidate or CONFIRMED.search(text):
            p.clarification = ""
        if not candidate and not priority and "change" in changes and (p.pending or p.department or p.booked):
            return self.urgent("LOCAL-CHANGE", True)
        clarify = priority["id"] if priority and priority["action"] == "clarify" else ""
        if not (candidate or CONFIRMED.search(text)):
            clarify = clarify or next((k for k,v in CLARIFY.items() if re.search(v,text,re.I)), "")
        if p.clarification and not candidate and not CONFIRMED.search(text):
            previous = p.clarification
            p.clarification = ""
            if previous == "R026" and re.search(r"still racing|hasn't stopped|yes", text, re.I):
                return self.urgent("R026")
            if previous == "R025" and any(re.search(r"\b(?:warm|hot|fever|red)\b", c)
                    and not re.search(r"\b(?:no|not|without)\b", c)
                    for c in re.split(r"[,.;]|\bbut\b", text.lower())):
                return self.urgent("R025", True)
            return render("Please show your answers to the hospital triage nurse.",
                          "The available information does not confirm a clinic for this concern.")
        if clarify:
            self.clear_booking()
            p.scenario = p.pending = p.department = ""
            p.clarification = clarify
            p.symptoms = reported
            return render(self.records[clarify]["clarifying_question"] + f" [{clarify}]")
        if asked in {"KB007", "KB002", "NEW001", "NEW002", "NEW003"} and (
                EAR_YES.fullmatch(text) or re.search(r"\b(?:feel faint|might faint|short of breath|very unwell|bleeding heavily)\b", text, re.I)
                and not re.search(r"\b(?:no|not|never)\b", text, re.I)):
            return self.urgent(asked, True)
        interpreted = {}
        if self.dialogue:
            try:
                raw = self.dialogue.interpret(reported, asdict(p), context(reported, p, self.scenarios, candidate, hits))
                interpreted = {key: value for key, value in raw.items()
                               if isinstance(value, str) and value.strip() and value.casefold() in reported.casefold()}
                if interpreted.get("warning"):
                    return self.urgent("reported warning sign")
                proposed = raw.get("candidate_id")
                if not (p.pending or p.booked or CONFIRMED.search(text.lower())) and not candidate and isinstance(proposed, str) and proposed in self.scenarios:
                    candidate = proposed
            except (OSError, ValueError, TypeError, AttributeError, KeyError, IndexError):
                # Local interpretation remains available after model or network failures.
                pass

        if inquiry:
            if not p.booked:
                self.extract(text, interpreted)
            sid = next(iter(services))
            p.discussed_service = sid
            key = p.pending or p.scenario
            if key in {"KB001","KB002"} and re.search(r"^(?:no[,.! ]|none of|no$)",text,re.I):
                p.department = self.scenarios[key]["department"]
                p.scenario, p.pending = key, ""
            heading = self.skills.services[sid]["service_name"] + f" [{sid}]"
            if key and any(x["triage_id"]==key and x["service_id"]==sid for x in LINKS):
                heading = f"{self.scenarios[key]['department']} [{key}] · " + heading
            return render(heading, test_details(self.skills,key,sid,text))
        if candidate and candidate != p.pending and candidate != p.scenario:
            p.department = p.scenario = ""
            self.clear_booking()
            p.first_visit_clear = False
            p.pending = candidate
            p.symptoms = wording(text)
        self.extract(text, interpreted)
        if p.booked and not p.department and not p.pending:
            p.department = booked_clinic(text, self.skills.map["departments"])
        if p.pending == "KB007" and ASTHMA_WARNING.search(text) and not SAFE.search(text):
            return self.urgent("KB007", urgent_only=True)
        if p.booked and p.pending and not p.department:
            booked = booked_clinic(text, self.skills.map["departments"])
            p.department = booked or self.scenarios[p.pending]["department"]
            if p.department == self.scenarios[p.pending]["department"]:
                p.scenario = p.pending
        checks = {"KB007": ASTHMA_CLEAR, "KB009": ABDOMINAL_CLEAR}
        check = checks.get(p.pending)
        addressed = bool(check and check.search(text))
        if p.pending in HEARING:
            addressed = hearing == "clear"
        elif p.pending in {"KB001","KB002","KB007","KB009","NEW001","NEW002","NEW003"}:
            addressed |= bool(SAFE.search(text) or (asked == p.pending and NEGATIVE.fullmatch(text)))
        if p.pending == "KB010":
            denial = re.search(r"\b(?:no|none|never|haven't|have not|without)\b", text, re.I)
            complete = (denial and re.search(r"severe pain", text, re.I)
                        and re.search(r"blood", text, re.I) and re.search(r"black|tarry", text, re.I))
            addressed = bool(complete or (asked == "KB010" and (
                NEGATIVE.fullmatch(text) or SAFE.search(text) or re.fullmatch(
                    r"(?:no[, ]+)?(?:none of (?:them|those|these)|i (?:haven't|have not)|no to all three|none at all)[.! ]*", text, re.I))))
            if asked == "KB010" and re.search(r"\b(?:not sure|unsure|can't tell)\b", text, re.I):
                return self.urgent("KB010", True)
        if asked in {"KB001","KB002"} and re.search(r"^no[, ]+i (?:feel|am) (?:fine|well|stable)",text,re.I):
            addressed = True
        if p.pending == "KB002" and asked == p.pending and re.search(r"planned review|routine review|no chest pain.*(?:breathless|shortness of breath).*faint",text,re.I):
            addressed = True
        if p.pending.startswith("NEW"):
            p.first_visit_clear |= addressed
            addressed = p.first_visit_clear
            if addressed and p.age is None:
                return render("How old are you?", "This first-visit pathway is for adults.")
            if addressed and p.age < 18:
                return render("Please ask the triage nurse for the appropriate children’s service.")
            if addressed and p.pending == "NEW001" and not p.duration:
                return render("How long do the episodes usually last?")
        if web and asked and asked == p.pending and not addressed and not p.pending.startswith("NEW"):
            addressed = check_answer(asked,text) == "clear"
        if p.booked and addressed:
            p.pending = ""
        if not p.department and p.pending:
            row = self.scenarios[p.pending]
            confirmed = bool(asked and asked == p.pending and p.pending not in HEARING and p.pending != "KB010" and
                             not p.pending.startswith("NEW") and
                             re.fullmatch(r"(?:yes[, ]+)?all (?:the |those )?conditions apply[.!]?", text, re.I))
            if addressed or confirmed:
                p.scenario, p.department, p.pending = row["id"], row["department"], ""
            else:
                question = row["clarifying_question"] or "Does the scenario apply to your visit?"
                if p.pending == "KB010":
                    return render(
                        f"Suggested clinic: {row['department']} [KB010].",
                        f"Your reflux and nausea match this clinic’s referral pathway. {question} "
                        "If any apply, alert the on-site triage nurse now. "
                        f"Otherwise, {row['next_step'][0].lower()}{row['next_step'][1:]}")
                if p.pending == "KB009":
                    return render(
                        f"Suggested clinic: {row['department']} [KB009].",
                        "This is the closest outpatient match for recurring upper abdominal pain after meals. "
                        "Before registering, have you vomited blood or passed black, tarry stools? "
                        "If either applies, tell the on-site nurse now. "
                        f"If neither applies, contact {row['department']} to ask about appointments and referral requirements.",
                    )
                if p.pending in HEARING:
                    if asked == p.pending:
                        return render("Please tell the on-site triage nurse about the hearing change.",
                                      "I couldn’t establish whether your hearing changed suddenly. Mention when it started and which ear is affected.")
                    return render("One hearing check before choosing a clinic.",
                                  "Has your hearing suddenly dropped in either ear? "
                                  "If it dropped suddenly, tell the on-site triage nurse now.")
                if p.pending in {"KB001","KB002"}:
                    question = "For this planned review, do you have chest pain, breathlessness or a feeling that you might faint right now?"
                if web and asked==p.pending and not p.pending.startswith("NEW"):
                    return render(f"Please review your answer with the on-site triage nurse. [{p.pending}]",
                                  "The available information does not establish that this pathway fits. "
                                  "You can still look up a named test or share confirmed appointment details.")
                if not web and p.pending not in {"KB001", "KB002", "KB007"} and not p.pending.startswith("NEW"):
                    question += f" Confirm these conditions after answering: {row['condition']} You may reply ‘All conditions apply’ once confirmed."
                return render(f"Checking whether {row['department']} fits your visit [{p.pending}].", question + ("" if web else self.missing()))
        if p.booked and not p.department and p.test_only and p.service_id:
            return self.booking_reply()
        if p.booked and not p.department:
            return render("Which clinic is named on your booking?",
                          "I’ll use your appointment details to prepare the visit plan.")
        if not p.department:
            if not p.symptoms:
                p.symptoms = text
            return render("The available records do not confirm a department.",
                          "Show this message to the on-site triage nurse so they can direct you. "
                          + ("Mention when it started and what has changed." if not p.duration else
                             "Mention any changes since the symptoms started."))
        row = self.scenarios.get(p.scenario, {})
        decision = (f"Based on your symptoms, we recommend: {p.department} [{p.scenario}]."
                    if row else f"Selected clinic: {p.department}.")
        if not p.booked:
            guidance = row.get("next_step", "Contact the clinic to confirm your appointment.")
            if web and p.scenario:
                from data.visit_plan import compose
                plan = compose(p.scenario)
                guidance += f" Allow {plan['consultation_allowance']} for the consultation visit (estimate). Bring: {plan['case_materials']}"
                if p.scenario in HEARING:
                    ear = re.search(r"\b(left|right) ear\b", p.symptoms, re.I)
                    if ear:
                        guidance += f" Mention your {ear.group().lower()} and when the symptoms started."
                guidance += " " + options_text(plan)
                if plan.get("timing_note"):
                    guidance += " " + plan["timing_note"]
                if plan.get("companion_note"):
                    guidance += " " + plan["companion_note"]
            return render(decision, guidance
                          + " Tell me your booked day and time for your preparation pack.")
        if web:
            named = services
            if NEGATED_TEST.search(text) and not re.search("consultation only",text,re.I):
                p.service_id = p.exam = p.discussed_service = ""
                return self.booking_reply()
            if "consultation only" in text.lower():
                p.service_id = p.discussed_service = ""
            elif named or re.search(r"\b(?:ultrasound|x[ -]?ray|blood test|gastroscopy|colonoscopy)\b", text, re.I):
                if re.search(r"\b(?:might|maybe|not booked|no test|do i need|should i|if i)\b", text, re.I):
                    p.exam = ""
                elif len(named) == 1:
                    p.discussed_service = p.service_id = named.pop()
                    p.exam = next((k for k,r in self.skills.catalog.items() if r["service"] == p.service_id), "")
                elif not named and p.exam:
                    p.service_id = self.skills.catalog[p.exam]["service"]
                else:
                    p.service_id = ""
                    return render(f"Your booked visit · {p.department}",
                                  "Select the exact booked exam in the form for its instructions.",
                                  pack=source_pack(self.skills, p))
            elif p.exam:
                p.service_id = self.skills.catalog[p.exam]["service"]
            return self.booking_reply()
        decision = f"Your booked visit · {p.department}"
        exam = p.exam or None
        if not exam and re.search(r"\b(?:ultrasound|x[ -]?ray|exams?|tests?)\b", text, re.I):
            return render(decision, "What exact test is on your order? For example, upper abdominal or pelvic ultrasound.",
                          pack=self.skills.pack(p, None))
        return render(decision, pack=self.skills.pack(p, exam))

    def missing(self):
        fields = [label for label, value in [
            ("age", self.profile.age), ("sex (or prefer not to say)", self.profile.sex),
            ("how long the symptoms have been present", self.profile.duration),
        ] if value is None or value == ""]
        return " Please also share " + ", ".join(fields) + "." if fields else ""
