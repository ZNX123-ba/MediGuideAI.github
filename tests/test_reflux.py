import unittest
from mediguide.agent import Agent
from mediguide.context import topic_match

CASE = "I have acid reflux and nausea. My doctor referred me to a specialist. I feel stable right now."


class RefluxTests(unittest.TestCase):
    def test_screenshot_and_variants(self):
        for msg in (CASE, "I feel nauseous and have reflux. My GP referred me.",
                    "I keep feeling sick with acid coming up. I'm here for a specialist review."):
            a = Agent()
            answer = a.run(msg, web=True)
            self.assertIn("Gastroenterology & Hepatology [KB010]", answer)
            self.assertIn(a.records["KB010"]["clarifying_question"], answer)
            followup = a.run("No, none of those.",web=True)
            self.assertIn("prior endoscopy report",followup)
            self.assertNotIn("vomited blood",followup)
            self.assertIn("30–60",followup)
            self.assertNotIn("gastroscopy",followup.lower())

    def test_booking_before_answer(self):
        a=Agent()
        a.run(CASE,web=True)
        result=a.run("I have booked Monday 10am",web=True)
        self.assertIn("Monday 10:00",result)
        self.assertIn("prior endoscopy report",result)
        self.assertIn("Only the consultation",result)

    def test_priority(self):
        for msg in ("Yes", "I vomited blood.", "I have severe pain.", "I passed black, sticky stools."):
            a=Agent()
            a.run(CASE,web=True)
            self.assertIn("triage nurse now",a.run(msg,web=True))
        self.assertIn("Routine plan paused",Agent().run(CASE+" I have chest pain.",web=True))

    def test_titles(self):
        a=Agent()
        for k,r in a.scenarios.items():
            self.assertEqual(k,topic_match(r["topic"],a.scenarios))
        for msg in ("I do not have acid reflux and nausea.", "I feel sick.", "I have nausea alone."):
            self.assertNotIn("KB010",a.run(msg,web=True))
