import unittest
from mediguide.agent import Agent
from mediguide.safety import screen,normalize_message

PASTE = ("I am a 28-year-old female withrecurring upper stomach pain andbloating after "
         "meals for two weeksNo severe pain or fever. Whichdepartment should I book, and "
         "howdo I make an appointment?")


class PasteTests(unittest.TestCase):
    def test_public_case(self):
        for boundary in ('weeksNo', 'weeks. No', 'weeks No', 'weeksno', 'weeks\nNo', 'weeksNO'):
            text = PASTE.replace("weeksNo",boundary)
            with self.subTest(boundary=boundary):
                agent = Agent()
                answer = agent.run(text,web=True)
                self.assertIn("Gastroenterology & Hepatology [KB009]",answer)
                self.assertIn("vomited blood",answer)
                self.assertNotIn("[E01]",answer)
                self.assertEqual(agent.profile.duration,"two weeks")
                self.assertEqual(agent.profile.age,28)
                self.assertIn("KB009",agent.run("No.",web=True))
                self.assertIn("meal and pain diary",agent.run("I have booked Monday at 10am",web=True))

    def test_true_warnings(self):
        for warning in ("weeksNow severe pain", "weeksNo relief from severe pain",
                        "weeksNo fever, severe pain","weeksSevere pain", "weeks. Severe pain",
                        "weeksNo severe pain yesterday, but now I have severe pain",
                        "weeksNo severe pain or fever and I vomited blood",
                        "weeksNo severe pain. I have chest pain"):
            with self.subTest(warning=warning):
                answer=Agent().run("I have had stomach pain for two "+warning,web=True)
                self.assertIn("triage nurse now",answer)
                self.assertNotIn("Suggested clinic",answer)

    def test_scope(self):
        self.assertIsNone(screen("2weeksNo sudden severe abdominal pain"))
        self.assertIsNone(screen("for 4 daysNo severe pain"))
        self.assertEqual(normalize_message("I am feeling fine now"),"I am feeling fine now")
        self.assertEqual(screen("No severe pain or fever. Now I have severe pain"),"E01")
        self.assertEqual(screen("I have severe pain. No fever."),"E01")
