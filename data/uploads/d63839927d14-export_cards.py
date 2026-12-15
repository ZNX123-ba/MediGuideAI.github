"""Rebuild the English reading index and retrieval cards from the shared JSON records."""
from visit_plan import ROOT, TRIAGE, SERVICES, REVIEWS, compose


def export():
    visit_cards = []
    index = ["# MediGuide outpatient pathway index", "",
             "67 stable outpatient scenarios • CUHK Medical Centre navigation • English course edition", "",
             "Read the condition in the full visit card before suggesting a test. Each numeric total is a course allowance for one consultation plus one separately scheduled test on the same day. A test performed within an existing slot uses the clinic's quoted time. When tests are planned for a later date, their duration is shown separately.", "",
             "The final column shows the visit budget or the separate allowance for a later test. The clinic's own instructions take precedence. The notes after the tables explain the selection and list case-specific materials and sources.", ""]
    for group, label in [("newly_reviewed_53", "53 scenarios reviewed in this edition"), ("original_14", "14 previously linked scenarios")]:
        index.extend([f"## {label}", "", "| ID | Reason for visit | Clinic | Possible investigation or visit plan | Consultation alone | Conditional time |",
                     "|---|---|---|---|---|---|"])
        for cid, review in sorted(REVIEWS.items()):
            if review["review_group"] != group:
                continue
            row = TRIAGE[cid]
            plan = compose(cid)
            options = plan["options"]
            card = [f"{cid} | {row['topic']}", f"Patient wording: {row['utterance']}",
                    f"Eligible when: {row['condition']}", f"Clarify first: {row['clarifying_question']}",
                    f"Clinic: {plan['clinic']}", f"Navigation: {plan['next_step']}",
                    *([row["rationale"]] if not row["source_url"] else []),
                    *([f"Clinic scope: {row['source_url']}"] if row['source_url'] else []),
                    f"Plan: {review['plan_type'].replace('_',' ')}", f"Visit assessment: {plan['case_note']}",
                    *([f"Review reference: {plan['review_source']}"] if plan['review_source'] else []),
                    f"Reference scope: {review['source_scope']}",
                    f"Consultation alone: {plan['consultation_allowance']}. {plan['timing_basis']}",
                    plan["consultation_materials"], f"Helpful for this visit: {plan['case_materials']}"]
            for k in ("companion_note", "timing_note", "test_note"):
                if k in plan:
                    card.append(plan[k])
            for item in options:
                service = SERVICES[item["service_id"]]
                card.append(f"Possible test: {item['name']} [{item['service_id']}].")
                if item['reason'] != plan['case_note']:
                    card.append(item['reason'])
                card.append(f"Where for {item['name']}: {item['where']}")
                card.extend([f"Test visit alone: {item['test_visit_allowance']}. {item['test_time_basis']}.",
                             item["time_scope"], item["time_explanation"]])
                if item['reason_source'] and item['reason_source'] != plan['review_source']:
                    card.append(f"Indication reference: {item['reason_source']}")
                if service['procedure_time_source']:
                    card.append(f"Procedure reference: {service['procedure_time_source']}")
            card.append(plan["disclaimer"])
            visit_cards.append("\n".join(card))
            labels = "<br>".join(o["name"] for o in options) or "Consultation and clinical examination"
            timing = []
            for o in options:
                if o["scheduling"] == "later_visit":
                    val = "Separate date: " + o["test_visit_allowance"]
                elif o["scheduling"] == "may_be_included":
                    val = "If separate slots: " + o["if_sequential_same_day"]
                else:
                    val = o["if_sequential_same_day"]
                timing.append(val)
            index.append("| " + " | ".join([cid, row["topic"], plan["clinic"], labels, plan["consultation_allowance"], "<br>".join(timing) or "Consultation only"]) + " |")
        index.append("")
    index.extend(["## Notes for the care-navigation team", "",
                  "For every consultation, bring identification, a referral or discharge letter when available, a medicine list, relevant results and any applicable insurance paperwork. The notes below identify additional items for each scenario. Use the service directory for confirmed-test preparation, accompaniment, reception and opening hours.", ""])
    for cid, review in sorted(REVIEWS.items()):
        row = TRIAGE[cid]
        options = compose(cid)["options"]
        index.extend([f"### {cid} · {row['topic']}", "", review["case_note"], ""])
        for option in options:
            if option["reason"] != review["case_note"]:
                index.extend([option["reason"], ""])
            index.extend([f"**{option['name']} location.** {option['where']}", ""])
        index.extend([f"**Useful to bring.** {review['bring']}", ""])
        if "timing_note" in review:
            index.extend([review["timing_note"], ""])
        if not row["source_url"]:
            index.extend([row["rationale"], ""])
        if row["source_url"]:
            index.extend([f"[CUHKMC specialty information]({row['source_url']})", ""])
    service_cards = []
    labels = {"search_terms":"Also called","procedure_duration":"Procedure or reference appointment duration",
              "visit_planning_allowance":"Standalone planning allowance","visit_time_basis":"Allowance basis",
              "timing_scope":"Time covered","preparation":"Preparation for a confirmed order",
              "bring_for_registration":"Registration","bring_for_this_test":"Bring for this test",
              "companion":"Accompaniment","companion_basis":"Accompaniment basis","building":"Hospital",
              "centre":"Centre or enquiry point","floor":"Floor","location_scope":"What the location means",
              "centre_hours":"Centre hours","centre_phone":"Centre contact","centre_source":"Centre reference",
              "service_source":"Service or specialty reference","service_source_scope":"Reference scope",
              "procedure_time_source":"Procedure reference","visit_time_source":"Visit-time reference","preparation_sources":"Preparation references"}
    for sid, service in SERVICES.items():
        lines=[f"{sid} | {service['service_name']}"]
        lines.extend(f"{label}: {service[k]}" for k,label in labels.items() if service.get(k))
        service_cards.append("\n".join(lines))
    for f,cards in [("visit_cards.txt",visit_cards),("service_cards.txt",service_cards)]:
        (ROOT/f).write_text("\n\n===\n\n".join(cards)+"\n",encoding="utf-8")
    (ROOT/"Pathway_Index.md").write_text("\n".join(index)+"\n",encoding="utf-8")


if __name__ == "__main__":
    export()
