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
