"""Interpret reported appointment details without making a booking."""
import re

CONFIRMED = re.compile(
    r"\b(?:i(?:'ve| have|'m| am)? (?:already )?(?:booked|scheduled|confirmed)|"
    r"(?:my |the )?appointment (?:is |has been )?(?:confirmed|booked|scheduled|on|at|for)|"
    r"i have an appointment|booking confirmed|confirmed booking|booked (?:on|at|for|with))\b"
    r"|^booked[.!]?$", re.I)
CANCELLED = re.compile(r"\b(?:cancelled|canceled|not booked|haven't booked|haven't confirmed|not confirmed)\b", re.I)
DAY = re.compile(r"\b(monday|tuesday|wednesday|thursday|friday|saturday|sunday|today|tomorrow)\b", re.I)
TIME = re.compile(
    r"(?<![\d:])(?:(0?[1-9]|1[0-2])(?::([0-5]\d))?\s*([ap])\.?m\.?|"
    r"([01]?\d|2[0-3]):([0-5]\d))(?![\w:])", re.I)


def read_time(text):
    match = TIME.search(text)
    if not match:
        return ""
    hour, minute, suffix, hour24, minute24 = match.groups()
    if suffix:
        value = int(hour) % 12 + (12 if suffix.lower() == "p" else 0)
        return f"{value:02d}:{minute or '00'}"
    return f"{int(hour24):02d}:{minute24}"


def booked_clinic(text, departments):
    aliases = {"ent": "Otorhinolaryngology (ENT)", "gastroenterology": "Gastroenterology & Hepatology"}
    for name in departments:
        aliases[name.lower()] = name
    for alias, name in aliases.items():
        if re.search(r"(?<!\w)" + re.escape(alias) + r"(?!\w)", text.lower()):
            return name
    return ""


# A clinic booking does not confirm any test mentioned in a different clause.
ORDER = re.compile(r"\b(?:i (?:also |already )?(?:booked|scheduled|confirmed)|also booked|"
                   r"(?:doctor|clinician|team|specialist|gp) (?:has )?(?:ordered|booked|scheduled)|"
                   r"i have (?:an order|a confirmed appointment) for|"
                   r"(?:is|was|has been) (?:also )?(?:booked|confirmed|scheduled|ordered))\b",re.I)
POSSIBLE = re.compile(r"\b(?:may|might|maybe|possible|possibly|possibility|consider\w*|potential\w*|"
                      r"suggest\w*|recommend\w*|mentioned|if|whether|pending|unconfirmed|"
                      r"not (?:yet )?(?:booked|confirmed|scheduled|ordered)|haven't|no order|"
                      r"(?:can|should|could|do) i (?:book|schedule|need|have|get)|consultation only)\b",re.I)


def confirmed_order(text, sid, named_services, clinic, resolving=False):
    """Require an affirmative order in the clause naming the exact service."""
    for clause in re.split(r"[.!?;]|\b(?:but|however)\b",text,flags=re.I):
        if POSSIBLE.search(clause) or CANCELLED.search(clause):
            continue
        named = sid in named_services(clause)
        referring = re.search(r"\b(?:it|that test|this test|that scan|the test)\b",clause,re.I)
        if not (named or referring or resolving):
            continue
        if not (CONFIRMED.search(clause) or ORDER.search(clause)):
            continue
        if clinic and clinic(clause) and not re.search(
                r"\b(?:with|including|plus|and|also|ordered|for (?:a |an )?|includes)\b",clause,re.I):
            continue
        return True
    return False
