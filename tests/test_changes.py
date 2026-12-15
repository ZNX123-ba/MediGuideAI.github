import unittest
from mediguide.agent import Agent, DISCLAIMER
from mediguide.safety import signals

MESSAGE = "I broke out in hives all over my chest and neck after taking a new medicine. It's very itchy"


class Changes(unittest.TestCase):
    def test_screenshot(self):
        class NoModel:
            def interpret(self, *args):
                raise AssertionError("Staff guidance must come before retrieval")
        a = Agent(NoModel())
        answer = a.run(MESSAGE, web=True)
        self.assertIn("triage nurse now", answer)
        self.assertIn("medicine name", answer)
        self.assertNotIn("Describe the symptom", answer)
        self.assertNotIn("Paediatrics", answer)
        self.assertTrue(answer.endswith(DISCLAIMER))
        self.assertEqual(a.profile.escalation, "LOCAL-SKIN")

    def test_followups(self):
        for change in ["My lips are swollen", "My throat is closing", "I'm wheezing",
                       "No breathing problems but I feel faint", "My tongue is swelling",
                       "I have difficulty swallowing", "I can't breathe"]:
            with self.subTest(change=change):
                a = Agent()
                a.run("I took a new antibiotic",web=True)
                self.assertIn("medicine name",a.run("Now I have itchy welts",web=True))
                self.assertIn("emergency help now",a.run(change,web=True))

    def test_interruption(self):
        for msg in [MESSAGE, "Now I have a new headache", "I now have chest pain"]:
            a = Agent()
            a.run("I have booked ENT on Monday at 10am",web=True)
            answer = a.run(msg,web=True)
            self.assertIn("triage nurse now",answer)
            self.assertFalse(a.profile.booked)
            self.assertNotIn("Your booked visit",a.prepare_booking("Cardiology","Monday","10:00"))

    def test_denials(self):
        for msg in ["No hives or rash", "I have no trouble breathing", "My lips are not swelling"]:
            self.assertFalse(signals(msg))
        a=Agent()
        a.run(MESSAGE,web=True)
        self.assertNotIn("emergency help now",a.run("No trouble breathing or swelling",web=True))

    def test_new_concern(self):
        a=Agent()
        a.run("I have booked ENT Monday 10am",web=True)
        self.assertIn("R019",a.run("I feel dizzy",web=True))
        self.assertFalse(a.profile.booked)
