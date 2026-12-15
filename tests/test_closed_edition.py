"""Checks on the fictional course corpus and exactly what is shipped to Pages."""
import json
import unittest

from data.visit_plan import SERVICES, TRIAGE, LINKS
from mediguide.agent import Agent, DISCLAIMER
from mediguide.catalog import ENTRIES, search
from mediguide.library import DOCS, FILES, ROUTING, VISITS, EXAMS
from mediguide.rules import ROOT


class EditionTests(unittest.TestCase):
    def test_archive_and_bundle(self):
        bundle = json.loads((ROOT/"docs/guide.json").read_text())
        self.assertEqual(len(DOCS),13)
        for name, text in DOCS.items():
            self.assertEqual(bundle["data/"+name],text)
            self.assertTrue(search(name)[0]["reference_text"])
            self.assertNotRegex(str(search(name)),r"https?://|www\.")
        for name in ("sources.csv","department_cards.txt","mediguide/dialogue.py","legacy/mock_skills/wayfinding.json"):
            self.assertFalse(any(k.endswith(name) for k in bundle))
        self.assertIn("connect-src 'self'",(ROOT/"docs/index.html").read_text())
        self.assertNotIn("https://",(ROOT/"docs/index.html").read_text())
        for key, text in bundle.items():
            if key.startswith("mediguide/") and key!="mediguide/search.py":
                self.assertEqual((ROOT/key).read_text(),text)
        groups = set(json.loads((ROOT/"docs/terms.json").read_text())["keys"])
        self.assertEqual(groups,set(ENTRIES)|{"plan-"+k for k in VISITS})

    def test_all_ids_and_text(self):
        self.assertEqual((len(ENTRIES),len(ROUTING),len(VISITS),len(EXAMS)),(119,26,67,26))
        for key,row in ENTRIES.items():
            self.assertEqual(search(key.lower()),[row])
            self.assertNotRegex(str(row),r"https?://|www\.")
            self.assertTrue(set(row["files"])<=set(FILES))
        for k,r in TRIAGE.items():
            self.assertEqual(search(r["utterance"])[0]["id"],k)
        for k,s in SERVICES.items():
            for alias in [s["service_name"], *s["search_terms"].split("; ")]:
                self.assertEqual(search(alias)[0]["id"],k)
            self.assertEqual(search(k)[0]["preparation_for_confirmed_order"],s["preparation"])
        for link in LINKS:
            k,s=link["triage_id"],link["service_id"]
            self.assertIn(s,ENTRIES[k]["related"])
            self.assertIn(k,ENTRIES[s]["related"])
            self.assertIn(link["reason"],ENTRIES[k]["possible_investigations"])

    def test_service_questions_and_test_only(self):
        for k,r in SERVICES.items():
            a=Agent(course_only=True)
            for text, expected in [
                (k,k),("How should I prepare?","Has the ordering team"),("Yes",r["preparation"]),
                ("Can I go alone?",r["companion"]),("What should I bring?",r["bring_for_this_test"]),
                ("Which floor?",r["floor"]),("What are the hours?",r["centre_hours"]),
            ]:
                reply=a.run(text,web=True)
                self.assertIn(expected,reply,k)
                self.assertNotIn("http",reply)
                self.assertTrue(reply.endswith(DISCLAIMER))
            for reply in (a.prepare_booking("TEST_ONLY","Monday","10:00",k),
                          Agent(course_only=True).run("I have booked "+r["service_name"]+" for Monday at 10 am.",web=True)):
                for field in ["preparation","bring_for_this_test","companion","centre_phone","centre_hours","timing_scope"]:
                    self.assertIn(r[field],reply)
                self.assertNotIn("for registration, waiting and review",reply)

    def test_short_answers_and_ambiguous_orders(self):
        for start,reply,expected in [
            ("How should I prepare for a CT?","with contrast","SVC006"),
            ("How should I prepare for a CT?","without contrast","SVC005"),
            ("I booked an ultrasound for Monday 10am","pelvic","SVC004"),
            ("I have booked an X-ray","wrist","SVC020"),
            ("Where do I go for ECG?","resting","SVC011")]:
            a=Agent(course_only=True)
            self.assertNotIn("[SVC",a.run(start,web=True))
            self.assertIn(expected,a.run(reply,web=True))
        a=Agent(course_only=True)
        self.assertNotIn("SVC011",a.run("I have booked a Holter ECG.",web=True))

    def test_no_new_information_or_external_lookup(self):
        for q in ("SVC999","KB999","parking price","search the web for MRI prices","https://example.com/"):
            self.assertEqual(search(q),[])
            self.assertIn("cannot confirm" if q!="KB999" else "do not confirm",Agent(course_only=True).run(q,web=True))
        a=Agent(course_only=True)
        a.run("Resting ECG",web=True)
        self.assertIn("cannot confirm",a.run("Should I fast?",web=True))
        r=a.run("I have booked Cardiology on Monday at 09:00",web=True)
        self.assertNotIn("SVC011",r)
        self.assertIn("Only the consultation",r)
        self.assertNotIn("Building A",r)
        self.assertNotIn("http",r)

    def test_priority_over_appointments(self):
        for k,r in ROUTING.items():
            agent=Agent(course_only=True)
            agent.prepare_booking("Cardiology","Monday","09:30","SVC011")
            answer=agent.run(r["utterance"],web=True)
            self.assertIn("["+k+"]",answer)
            self.assertNotIn("Your booked visit",answer)
        a=Agent(course_only=True)
        a.run("Where is a resting ECG performed?",web=True)
        self.assertIn("R007", a.run("I have booked it and I vomited blood.",web=True))
        self.assertNotIn("Your booked test", a.prepare_booking("TEST_ONLY","Monday","09:00","SVC011"))
