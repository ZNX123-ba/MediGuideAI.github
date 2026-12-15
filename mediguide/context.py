"""Ground dialogue in scenario and service evidence, keeping orders separate."""
import re
from data.visit_plan import LINKS, SERVICES, REVIEWS, compose
from .rules import ROOT, load
from .search import INDEX
from .library import references


def cards(name):
    text = (ROOT / "data" / (name + "_cards.txt")).read_text(encoding="utf8")
    return {s.split()[0]: s.strip() for s in re.split(r"(?m)(?=^(?:KB|NEW|SVC)\d{3} \|)", text) if s.strip()}


VISITS, EXAMS = cards("visit"), cards("service")
RULES = [{k: r[k] for k in ("id", "action", "condition", "topic")} for r in load("data", "routing_rules")]


def named_services(text):
    matches = set()
    for sid, row in SERVICES.items():
        aliases = [sid, row["service_name"], *row["search_terms"].split("; ")]
        if sid == "SVC015":
            aliases.append("24-hour blood pressure monitor")
        if any(re.search(r"\b" + re.escape(a) + r"\b", text, re.I) for a in aliases):
            matches.add(sid)
    return matches


def context(text, profile, scenarios, candidate, hits=None):
    if hits is None:
        hits = INDEX.query(text)
    matched = [key for key,score,sim in hits if score >= .36]
    focus = {k for k in (candidate, profile.pending, profile.scenario) if k in scenarios}
    ids = named_services(text)
    if profile.discussed_service and not ids:
        ids.add(profile.discussed_service)
    if profile.service_id:
        ids.add(profile.service_id)
    if not focus:
        focus.update([k for k in matched if k in scenarios][:2])
    links = [link for link in LINKS if link["triage_id"] in focus]
    ids.update(link["service_id"] for link in links)
    return {
        "supporting_files": references(focus | ids | set(matched)),
        "matched_records": {key: INDEX.records[key] for key in dict.fromkeys([*matched,*sorted(focus)])},
        "candidates": [{"id": k, "topic": r["topic"], "eligibility": r["condition"]} for k,r in scenarios.items()],
        "routing_rules": RULES,
        "visits": {k: {"card": VISITS[k], "review": REVIEWS[k], "plan": compose(k)} for k in focus},
        "possible_links_only": links,
        "services": {s: {"card": EXAMS[s], "directory": SERVICES[s]} for s in ids},
    }


def topic_match(text, scenarios):
    """Return a unique topic candidate for clarification, never clinical clearance."""
    normalized = " ".join(re.findall(r"[a-z0-9]+", text.casefold()))
    matches = []
    for key, record in scenarios.items():
        title = " ".join(re.findall(r"[a-z0-9]+", record["topic"].casefold()))
        if re.search(r"\b" + re.escape(title) + r"\b", normalized):
            matches.append((title, key))
    # A more specific title can contain a shorter title.
    ids = {k for title,k in matches if not any(title != other and title in other for other,_ in matches)}
    if len(ids) > 1:
        return ""
    if re.search(r"\b(?:no|without|never|deny|denies|don't have|do not have)\b", text, re.I):
        # Exclude denied symptoms without discarding later affirmative clauses.
        clauses = re.split(r"[.!?;]|\b(?:but|however)\b", text, flags=re.I)
        positive = " ".join(c for c in clauses if not re.search(
            r"\b(?:no|without|never|deny|denies|don't have|do not have)\b", c, re.I))
        return topic_match(positive, scenarios) if positive.strip() else ""
    if ids:
        return ids.pop()
    if (re.search(r"\b(?:reflux|acid coming (?:back )?up|heartburn)\b", normalized)
            and re.search(r"\b(?:nausea|nauseous|nauseated|feel(?:ing)? sick|queasy)\b", normalized)):
        return "KB010"
    return ""
