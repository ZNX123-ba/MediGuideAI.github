"""Patient reference search. Service and plan scores never enter the symptom classifier."""
import re
from collections import Counter

from data.visit_plan import TRIAGE, SERVICES, REVIEWS, LINKS, compose
from .library import DOCS, VISITS, EXAMS, NOTES, ROUTING, normal, clean, named_services
from .search import INDEX
from .guidance import UNSUPPORTED

ID = re.compile(r"\b(KB|SVC|R|NEW)[ -]?(\d+)\b", re.I)
OMIT = {"source", "source_url", "review_source", "centre_source", "procedure_time_source",
        "preparation_sources", "visit_time_source", "service_source", "registration_reference"}
GUIDES = ("workflow.txt", "README.md", "visit_plan.py", "export_cards.py")
STOP = set("on for a the of from to what do how about is can my your after before need should have i this it in do where there me at want would be an are and or you please with visit test book tell as will does when".split())


def entry(key):
    if key in SERVICES:
        service = SERVICES[key]
        related = [x["triage_id"] for x in LINKS if x["service_id"] == key]
        fields = {"preparation_for_confirmed_order": service["preparation"],
                  "bring_for_registration": service["bring_for_registration"],
                  "bring_for_this_test": service["bring_for_this_test"], "companion": service["companion"]}
        fields.update({k:v for k,v in service.items() if k not in OMIT | {"service_id", "service_name", "preparation"}})
        return {"id": key, "topic": service["service_name"], **fields,
                "service_card": clean(EXAMS[key]), "related": related,
                "files": ["service_directory.jsonl", "service_cards.txt"] + (["test_links.json"] if related else [])}
    r = ROUTING.get(key, TRIAGE[key])
    item = {k:v for k,v in r.items() if k not in OMIT}
    files = ["first_visit.jsonl" if key.startswith("NEW") else "knowledge_base.jsonl"]
    if key in ROUTING:
        files.append("routing_rules.json")
    else:
        rev, plan = REVIEWS[key], compose(key)
        item.update(visit_assessment=rev["case_note"], consultation=plan["consultation_allowance"],
                    materials=plan["consultation_materials"]+" "+rev["bring"],
                    plan_type=rev["plan_type"].replace("_", " "),
                    companion_note=rev.get("companion_note"), timing_note=rev.get("timing_note"))
        choices = plan["options"]
        item["possible_investigations"] = "\n\n".join(
            f"{o['service_id']} · {o['name']}\n{o['reason']}\n{o['where']}\n{o['time_explanation']}"
            for o in choices) or plan["test_note"]
        item["related"] = [o["service_id"] for o in choices]
        item["visit_card"] = clean(VISITS[key])
        item["pathway_notes"] = clean(NOTES[key])
        files += ["scenario_review.jsonl", "visit_cards.txt", "Pathway_Index.md", "visit_plan.py"]
        if choices:
            files.append("test_links.json")
    item["files"] = files
    return item


def lookup_ids(q):
    return list(dict.fromkeys(prefix.upper()+digits.zfill(3) for prefix,digits in ID.findall(q)))


def words(text):
    return set(normal(text).split()) - STOP


ENTRIES = {k:entry(k) for k in [*TRIAGE, *SERVICES]}
TEXT = {key: normal(" ".join(str(v) for k,v in item.items() if v and k not in ("files","related")))
        for key,item in ENTRIES.items()}
WORDS = {k:set(s.split()) for k,s in TEXT.items()}
FREQ = Counter(w for row in WORDS.values() for w in row)
TITLES = {normal(v):k for k,r in TRIAGE.items() for v in (r['topic'],r['utterance'])}
DOC_PARTS = {name: [clean(part) for part in DOCS[name].split("\n\n") if part.strip()] for name in GUIDES}


def document(name, text=None):
    return {"id":name, "topic":"Project reference", "files":[name],
            "reference_text":text or clean(DOCS[name])}


def search(query, limit=8):
    q = query.strip()
    norm = normal(q)
    if not norm or UNSUPPORTED.search(q):
        return []
    # Filename requests can inspect all thirteen supplied files as inert text.
    filename = next((n for n in DOCS if q.casefold()==n.casefold()), None)
    if filename:
        return [document(filename)]
    ids = lookup_ids(q)
    if ids:
        return [ENTRIES[k] for k in ids if k in ENTRIES][:limit]
    clinics = [key for key, row in TRIAGE.items() if row["department"] and normal(row["department"])==norm]
    if clinics:
        return [ENTRIES[k] for k in clinics]
    if norm in ("ear ringing", "ringing in my ears", "ringing in my ear"):
        return [ENTRIES["KB046"]]
    if norm in TITLES:
        return [ENTRIES[TITLES[norm]]]
    explicit = named_services(q)
    if norm in {"ecg","electrocardiography"}:
        explicit.add("SVC011")
    if explicit:
        return [ENTRIES[k] for k in sorted(explicit)][:limit]
    tokens = words(norm)
    if not tokens:
        return []
    if norm in ("workflow", "readme", "pathway index", "export cards", "visit plan"):
        return [document(next(n for n in DOCS if normal(n.split('.')[0])==norm))]
    # Instructions and code are a separate reference type, never triage candidates.
    notes = []
    for name, parts in DOC_PARTS.items():
        best = [p for p in parts if norm in normal(p) or (len(tokens)>1 and tokens <= words(p))]
        if best and (name.endswith((".py", ".md")) and len(tokens)==1 and norm in FREQ):
            continue
        if best:
            notes.append(document(name,"\n\n".join(best[:3])))
    if not tokens.intersection(FREQ):
        return notes[:limit]
    similarities = INDEX.reference_scores(q)
    results = []
    for key, text in TEXT.items():
        overlap = tokens & WORDS[key]
        semantic = max(similarities.get(key, [0]))
        plan_sim = max(similarities.get("plan-"+key,[0]))
        topical = max(semantic,plan_sim)
        title = words(ENTRIES[key]["topic"])
        phrase = " "+norm+" " in " "+text+" "
        coverage = len(overlap)/len(tokens)
        if not (phrase or coverage>=.55 or topical>=.58 or
                (topical>=.40 and any(FREQ[t]<22 for t in overlap))):
            continue
        score = (.6*topical + .36*coverage + .20*phrase + .22*len(title & tokens)/len(tokens)
                 + .08*sum(1/FREQ[t] for t in overlap))
        if key in SERVICES:
            sr = SERVICES[key]
            if (" "+normal(sr["centre"])+" " in " "+norm+" " or
                    normal(sr["floor"]) in norm and "/" in q or
                    (phrase and norm in normal(sr["preparation"]))):
                score += .35
        results.append((score,key))
    ranked = [ENTRIES[k] for _,k in sorted(results, reverse=True)]
    if notes and (not ranked or any(x in norm.split() for x in ("workflow","prototype","python","dify","export","file","function"))):
        return (notes+ranked)[:limit]
    return (ranked + notes)[:limit]
