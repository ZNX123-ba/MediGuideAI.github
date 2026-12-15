"""Local screening runs before model calls or routine logistics."""
import re

from .rules import load

BASE = load("data", "safety_patterns")["rules"]
EXTRA = (
    ("R002", r"\b(?:drooping face|weakness on one side|trouble speaking)\b"),
    ("R003", r"\b(?:difficulty breathing|struggling for breath)\b"),
    ("R007", r"\b(?:vomit blood|blood in (?:my )?vomit)\b"),
    ("R007", r"\bblack(?:,? (?:sticky|tarry))? stools?\b"),
    ("E01", r"\b(?:unbearable|severe|intense|excruciating) (?:[a-z]+ )?pain\b"),
    ("R005", r"\bcough(?:ing|ed) up blood\b"),
    ("R003", r"\b(?:can't catch my breath|struggling to breathe|trouble breathing)\b"),
    ("R014", r"\b(?:suddenly (?:lost (?:my )?hearing|(?:can(?:not|'t)|could(?: not|n't)) hear|went deaf)|"
              r"hearing (?:suddenly (?:dropped|got worse|went away)|(?:dropped|got worse|went away) suddenly)|"
              r"lost (?:my )?hearing suddenly|sudden(?:ly)? (?:hearing )?(?:drop|decrease) in (?:my )?hearing)\b"),
    ("R007", r"\b(?:throw(?:ing)? up|threw up) blood\b"),
)
PATTERNS = [(code, re.compile(pattern, re.I)) for code, pattern in EXTRA]
PATTERNS += [(rule["id"], re.compile(pattern, re.I)) for rule in BASE
             if rule["id"] not in {"R018", "R022"} for pattern in rule["patterns"]]
DENIAL = re.compile(r"\b(?:no|not|never|without|denies|don't have|do not have|hasn't|haven't|didn't|doesn't)\b")
CLAUSE = re.compile(r"[.!?;]|\b(?:but|however|except)\b|,\s*(?=i\b|now\b)|\b(?:and\s+)?(?=i (?:vomited|am vomiting|threw up|passed|developed|started)\b)", re.I)

# Pasting across line breaks can join a duration to the next sentence.
# Match complete time units only, and distinguish "No" from "Now".
JOINED_DURATION = re.compile(
    r"\b(\d*)(seconds?|minutes?|hours?|days?|weeks?|months?|years?)(?=no\b|now\b|severe\b)",
    re.I,
)


def normalize_message(text):
    cleaned = " ".join(text.replace("’", "'").split())
    return JOINED_DURATION.sub(lambda m: " ".join(filter(None, m.groups())) + ". ", cleaned)


def screen(text, possible_pregnancy=False):
    normalized = normalize_message(text).lower()
    clauses = CLAUSE.split(normalized)
    pregnant = possible_pregnancy or any(re.search(r"\b(?:pregnant|pregnancy)\b", c)
                                         and not DENIAL.search(c) for c in clauses)
    if pregnant:
        positive = " ".join(c for c in clauses if not DENIAL.search(c))
        if re.search(r"hurts terribly|severe (?:abdominal|tummy|belly) pain", positive) and re.search(r"pass out|faint", positive):
            return "R009"
        if re.search(r"spotting|bleeding|lower (?:tummy|belly|abdominal) pain", positive):
            return "R017"
    for clause in clauses:
        for code, pattern in PATTERNS:
            for match in pattern.finditer(clause):
                prefix = clause[:match.start()]
                denial = DENIAL.search(prefix)
                denied = denial and not re.search(r"\b(?:i am|i'm|i have|i feel|now|my hearing)\b", prefix[denial.end():])
                # A negative about something else ("no relief from severe
                # pain", "no fever, severe pain") must not cancel E01.
                if denied and code == "E01":
                    denied = bool(re.search(
                        r"\b(?:no|not|never|without|denies|don't have|do not have|haven't had|hasn't had)"
                        r"(?:\s+any)?(?:\s+\w+(?:\s+\w+)?\s+or)?(?:\s+sudden)?\s+$", prefix))
                # “No, my hearing suddenly dropped” reports a change despite the opening word.
                if code == "R014" and re.match(r"^\s*no\s*,", clause):
                    denied = False
                if not denied:
                    return code
    return None


def medication_request(text):
    text = re.sub(r"how much (?:time|of my day) (?:will|does) (?:that|it|this|the visit|the test) take", "", text, flags=re.I)
    return bool(re.search(
        r"\b(?:twice|adjust|reduce|change|double|increase|decrease|stop|skip|halve)\b.{0,32}"
        r"\b(?:dose|medicines?|medications?|prescription|pills?|tablets?)\b"
        r"|\b(?:how much|what dose|how many (?:pills|tablets))\b.{0,32}\b(?:take|medicine|medication)\b"
        r"|\b(?:should|can|may) i (?:stop|skip|double|halve|change) (?:taking|using)\b", text, re.I))


# Local monitoring of changes across turns, independent of department retrieval.
SIGNALS = {name: re.compile(r"\b(?:" + "|".join(values) + r")\b", re.I)
           for name, values in load("data", "change_signals").items() if isinstance(values, list)}


def signals(text):
    found = set()
    for part in re.split(r"[.!?;]|\b(?:but|except|however)\b|,?\s+(?=(?:now|i have|i feel|my)\b)",
                         text.lower().replace("’", "'")):
        for name, pattern in SIGNALS.items():
            for match in pattern.finditer(part):
                prefix = part[:match.start()]
                if DENIAL.search(prefix) or re.search(r"\b(?:not|never|isn't|aren't)\b", match.group()):
                    continue
                if name == "skin" and re.search(r"\b(?:history of|previously had|used to have)\s*$", prefix):
                    continue
                found.add(name)
    return found
