"""Interpret short replies in the scope of the question the user was asked."""
import re

HEARING = {"KB046", "KB047"}
BLOCKED = re.compile(r"\b(?:blocked|blooked|bloked|blockd|bloc(k)?ed|plugged|clogged|full|stuffed)\b", re.I)
CHANGE = re.compile(
    r"\b(?:it|hearing|sound|volume|ear) (?:has |just |suddenly |really |only |recently |now )*"
    r"(?:dropped|went down|got worse|faded|decreased|disappeared|went quiet|is gone)\b"
    r"|\b(?:can(?:not|'t)|could(?:n't| not)|can barely|can hardly) hear\b"
    r"|\b(?:lost (?:my )?hearing|went deaf|sudden(?:ly)? (?:hearing )?(?:loss|drop))\b"
    r"|^(?:yes|yeah|yep|dropped|it did(?! not))\b", re.I)
UNCERTAIN = re.compile(r"\b(?:unsure|not sure|can't tell|cannot tell|don't know|maybe)\b", re.I)
NEGATIVE = re.compile(r"^(?:no|nope|neither|none|none of (?:these|those)|not at all|no to (?:all|both))[.! ]*$",re.I)


def hearing_reply(text, asked):
    t = text.lower().replace("’", "'").strip()
    if not asked and not re.search(r"\b(?:ear|ears|hearing|tinnitus)\b", t):
        return ""
    # An initial “No,” cannot negate an independent assertion of a drop.
    for part in re.split(r"[,;.!?]|\b(?:but|however|except)\b", t):
        clause = part.strip()
        if CHANGE.search(clause) and not re.search(
            r"\b(?:no (?:sudden|hearing|loss|drop)|not lost|never lost|haven't lost|hasn't dropped|didn't drop)\b", clause):
            if asked or re.search(r"\b(?:sudden\w*|just|today|woke|now|abruptly|yesterday)\b", t):
                return "urgent"
    if asked and UNCERTAIN.search(t):
        return "uncertain"
    if (asked and NEGATIVE.fullmatch(t)) or re.search(
            r"\b(?:no (?:sudden |suddenly )?(?:hearing )?(?:drop(?:ped)?|loss|change)|"
            r"(?:hearing|it) (?:is fine|is normal|is unchanged|hasn't changed|didn't change|"
            r"(?:hasn't|didn't|did not|has not) (?:suddenly )?drop(?:ped)?)|can hear (?:fine|normally))\b", t):
        return "clear"
    if asked and BLOCKED.search(t) and (re.search(r"\b(?:just|only|no|simply)\b", t) or BLOCKED.fullmatch(t.strip(".!"))):
        return "clear"
    return ""


CLARIFY = {
    "R018": r"painful urination|stings when i pee|burning when i urinate",
    "R019": r"\b(?:dizzy|dizziness)\b",
    "R020": r"\b(?:a|the) lump\b",
    "R021": r"specialist for my child",
    "R023": r"(?:glucose|blood sugar).*(?:flag|arrow|abnormal)",
    "R024": r"diarrh(?:oe|e)a.*(?:nausea|throwing up|sick)",
    "R025": r"\bknee\b.*(?:swollen|swelling|pain|hurts)",
    "R026": r"heart (?:keeps |is )?racing",
}
