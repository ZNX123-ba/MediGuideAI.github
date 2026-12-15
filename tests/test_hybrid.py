"""Fictional cases for the published course edition, independent of the mock harness."""
import json
import unittest
from data.visit_plan import SERVICES, DISCLAIMER, compose, navigation_reply
from mediguide.agent import Agent, followup_topic
from mediguide.rules import ROOT


class Hybrid(unittest.TestCase):
    def setUp(self):
        self.a=Agent(course_only=True)

    def test_published_skills(self):
        files=json.loads((ROOT/"docs/guide.json").read_text())
        paths={k for k in files if k.startswith("skills/")}
        self.assertEqual(len(paths),5)
        for k in paths:
            self.assertEqual(files[k],(ROOT/k).read_text())
        self.assertFalse(any("legacy/" in k for k in files))
        self.assertEqual((ROOT/"docs/intent.js").read_bytes(),(ROOT/"browser/intent.js").read_bytes())

    def test_possible_is_not_booked(self):
        a=self.a
        reply=a.run("I have booked Gastroenterology on Monday at 10am. Gastroscopy is only a possibility. Please give me the preparation details.")
        self.assertFalse(a.profile.service_id)
        self.assertIn("Only the consultation",reply)
        self.assertNotIn("six hours",reply)
        self.assertNotIn("1/F",reply)
        self.assertIn("duration is unavailable",reply)
        self.assertIn("Has the ordering team",a.run("How should I prepare for gastroscopy?"))
        self.assertNotIn("six hours",a.run("No."))
        self.assertIn("six hours",a.run("I also booked a gastroscopy."))
        self.assertIn("Monday 10:00",a.run("I cancelled the gastroscopy."))
        self.assertFalse(a.profile.service_id)

    def test_ent_booking_leads_with_preparation(self):
        for via_form in (True, False):
            with self.subTest(via_form=via_form):
                a=Agent(course_only=True)
                a.run("My left ear feels blocked and I hear ringing for 3 days. I am 28, female.")
                route=a.run("No suddenly dropped, it just feel blocked.")
                self.assertIn("Clinic to contact:",route)
                reply=(a.prepare_booking(a.profile.department,"Monday","10:00") if via_form
                       else a.run("I have booked on Monday 10am."))
                header, rest=reply.split("[Pre-Visit Prep Pack]")
                self.assertIn("Your booked visit · Monday 10:00",header)
                self.assertIn("Otorhinolaryngology (ENT) · Consultation only",header)
                self.assertIn("10:30–11:00",header)
                self.assertNotIn("Clinic to contact:",reply)
                pack, optional=rest.split("[Additional test information]")
                self.assertIn("Previous hearing tests",pack)
                self.assertNotIn("1/F",pack)
                self.assertNotIn("audiometry",pack)
                self.assertIn("Possible test: Pure-tone audiometry",optional)
                self.assertIn("ordering team will confirm",optional)
                self.assertTrue(reply.endswith(DISCLAIMER))
                self.assertIn("Requested test: Pure-tone audiometry",a.run("I also booked pure-tone audiometry."))
                self.assertIn("triage nurse now",a.run("I have chest pain."))

    def test_visit_and_order(self):
        a=self.a
        a.run(a.scenarios["KB001"]["utterance"])
        a.run("No, I feel fine.")
        r=a.run("I have booked Cardiology for Monday at 10am with a resting ECG. What should I bring?")
        ordered = compose("KB001","SVC011")
        self.assertIn(navigation_reply(ordered).split("\n\n")[1],r)
        self.assertIn(ordered["options"][0]["time_explanation"],r)
        self.assertNotIn("Clinic to contact:",r)
        self.assertLess(r.index("Monday 10:00"),r.index("Requested test:"))
        self.assertIn("11:00–11:30",r)
        self.assertIn("10:30–11:00",r)
        self.assertIn(SERVICES["SVC011"]["bring_for_this_test"],r)
        self.assertIn("do not confirm any food",a.run("Can I have breakfast?"))
        self.assertIn("10:00",a.run("Will I be finished by 12pm?"))
        self.assertIn("Tuesday 14:30",a.run("Actually Tuesday at 2:30pm"))
        self.assertIn("Tuesday 14:30",a.run("The ECG is cancelled."))
        self.assertFalse(a.profile.service_id)
        self.assertIn("triage nurse now",a.run("I vomited blood."))
        self.assertNotIn("14:30",a.run("What should I bring?"))

    def test_different_orders(self):
        a=self.a
        r=a.run("My doctor ordered a blood test. What should I bring?")
        self.assertIn(SERVICES["SVC001"]["bring_for_this_test"],r)
        self.assertFalse(a.profile.booked)
        self.assertIn("Tuesday 10:00",a.run("My appointment is at 10 am on Tuesday."))
        a.run("I have booked an ultrasound.")
        self.assertIn("Pelvic ultrasound",a.run("Pelvic"))
        self.assertIn("Upper abdominal",a.run("Actually it is an abdominal ultrasound instead"))
        self.assertIn("SVC003",a.run("How much of my day will that take?"))
        self.assertIn("R022",a.run("How much medicine should I take?"))

    def test_pending_order_cannot_inherit_consultation(self):
        a=self.a
        a.run("I booked Cardiology Monday 10am")
        a.run("What if I need a CT? How should I prepare?")
        reply=a.run("With contrast")
        self.assertFalse(a.profile.service_id)
        self.assertNotIn(SERVICES["SVC006"]["preparation"],reply)

    def test_model_boundaries(self):
        a=self.a
        a.run("Resting ECG")
        self.assertEqual(followup_topic("What papers are needed?",2),2)
        self.assertEqual(followup_topic("Which floor?",2),4)
        self.assertIsNone(followup_topic("Anything else?",-1))
        self.assertIn("Cardiology Centre",a.service_followup(4))
        self.assertIn("Has the ordering team",a.service_followup(0))
        self.assertFalse(a.profile.booked)
        a.run("I have chest pain.")
        self.assertFalse(a.service_followup(4))
