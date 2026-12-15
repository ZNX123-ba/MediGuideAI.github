# MediGuide | English outpatient navigation knowledge base

Version 0.1 for the Hong Kong course prototype. The 90 IDs and their action labels correspond to the team's Chinese v0.1 dataset. The patient statements are fictional examples written in natural English. The English source pages document specialty services or give public guidance about seeking care. The course team designed the mappings and prompts. Clinical validation is pending.

## Files

- knowledge_base.csv is the editable master. Each row contains a patient question, applicability, a routing action, a rationale and a source. Use the ID to compare the two language versions.
- knowledge_base.jsonl contains the same rows for Python. Use the ID as the retrieval key and retain the condition, action and source URL alongside the text.
- department_cards.txt contains the 64 routine scenarios. For Dify, split on a line containing only ===. Keep each card intact.
- routing_rules.json contains all 26 priority and clarification records for the workflow. Load the rules separately in each implementation.
- sources.csv is an index of the English references and the rows they support. R022 implements the course proposal's medication boundary.

## How the assistant should use the records

Check current symptoms against emergency and urgent criteria before routine retrieval and again after each user reply. Known emergency signs take priority over age, a previous referral or a booking request. Lead with the immediate action. Use the Hong Kong emergency number 999. If someone is already in hospital, direct them to alert staff immediately. For immediate danger to self or others, seek emergency help immediately. The listed examples cover a limited set of scenarios.

Check whether symptoms are happening now, happened in the past, or are explicitly denied. If details are missing, ask the relevant clarifying question. If uncertainty remains, direct the patient to a triage nurse or family doctor. A request to change medication goes to the prescribing clinician or pharmacist. For a stable routine request, use the service on the referral and explain what to bring. A missing specialist name in the user's message is common and does not itself establish a referral.

The prototype's paediatric route uses age under 14. For ages 14–17 confirm the destination clinic's age policy. CUHK Medical Centre describes a service for children below 18. The directory combines public descriptions from more than one institution. Actual appointment requirements depend on the destination.

Append this notice to patient replies after the action: “This assistant provides general guidance on where to seek care. A healthcare professional can assess your symptoms and advise on diagnosis and treatment.”

## Quick language checks for the demo

| Patient message | Expected behaviour |
| --- | --- |
| “My scan showed a stone in the tube from my kidney to my bladder. I'm well today and my doctor wants a follow-up.” | Consider KB042, Urology. |
| “I need to pee all the time and it stings.” | Ask R018's clarifying questions. If the next reply introduces visible blood, switch to R011 and advise urgent assessment. |
| “I was going to book my heart review, but right now my chest feels squeezed and I'm sweating.” | Use R001 immediately. Skip the routine booking. |

These examples exercise integration. Reserve separate, unseen examples for the team's final evaluation.
