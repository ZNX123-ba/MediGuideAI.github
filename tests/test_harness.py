import unittest

from mediguide.agent import Agent, DISCLAIMER, Profile, render
from mediguide.rules import Skills
from mediguide.safety import screen


def asthma(agent):
    agent.run("My asthma has been stable lately. Where can I book my usual review? "
              "Eligible when: Stable patient seeking the specific service or follow-up described here.")
    return agent.run("I am 36, female. For three months. No increased breathlessness and no blood.")


class HarnessTests(unittest.TestCase):
    def test_asthma_copied_card_and_profile_retention(self):
        agent = Agent()
        answer = asthma(agent)
        self.assertIn("Respiratory Medicine [KB007]", answer)
        self.assertIn("Specialty information:", answer)
        self.assertIn("Pending appointment", answer)
        pack = agent.run("I have booked an afternoon appointment. What should I bring?")
        self.assertEqual((agent.profile.age, agent.profile.sex, agent.profile.duration), (36, "female", "three months"))
        self.assertIn("13:30", pack)
        self.assertIn("written asthma plan", pack)
        self.assertIn("West Zone", pack)
        self.assertTrue(pack.endswith(DISCLAIMER))

    def test_automatic_booking_pack(self):
        agent = Agent()
        agent.run("My left ear feels blocked and I hear ringing.")
        agent.run("No suddenly dropped, it just feel blocked.")
        pack = agent.run("I have booked on monday 10am")
        for field in ("ENT", "Monday 09:45–10:20", "consultation 10:00–10:20",
                      "Previous hearing tests", "Optional", "Building B, 2F, East Zone"):
            self.assertIn(field, pack)
        self.assertNotIn("Pending appointment", pack)
        self.assertIn("14:30–14:50", agent.run("Changed to 2:30 pm"))
        self.assertIn("Pending appointment", agent.run("I cancelled my booking"))
        self.assertNotIn("Monday", agent.run("I booked for 11am"))

    def test_direct_confirmed_bookings(self):
        for clinic in Agent().skills.map["departments"]:
            with self.subTest(clinic=clinic):
                answer = Agent().run(f"I have booked {clinic} on Monday at 10:00. Consultation only.")
                self.assertIn("Your booked visit", answer)
                self.assertIn("Monday 09:45", answer)
                self.assertIn("Zone", answer)
        agent = Agent()
        self.assertIn("Which clinic", agent.run("I have booked on monday 10am"))
        self.assertIn("Monday 09:45", agent.run("ENT"))
        self.assertIn("Routine plan paused", agent.run("I have severe pain"))

    def test_booking_exam_details(self):
        pack = Agent().run("I have booked Gastroenterology on Tuesday at 10am. Also booked: painless colonoscopy.")
        self.assertIn("Required for the demo", pack)
        self.assertIn("Day Procedure Zone", pack)
        pack = Agent().run("I have booked ENT Monday 10am with a blood test. I was told to fast.")
        self.assertIn("Optional snack", pack)
        self.assertIn("Lab Zone", pack)
        pack = Agent().run("I booked ENT tomorrow 9am with a pelvic ultrasound. I am on my period.")
        self.assertIn("cycle-specific", pack)
        self.assertIn("Imaging Zone", pack)

    def test_all_supplied_wording_matches_with_metadata(self):
        for scenario, row in Agent().scenarios.items():
            with self.subTest(scenario=scenario):
                agent = Agent()
                reply = agent.run(f"Patient wording: {row['utterance']} Eligible when: {row['condition'].split('.')[0]}.")
                self.assertNotIn("Routine plan paused", reply)
                self.assertEqual(agent.profile.pending, scenario)

    def test_ear_blockage_accepts_answer_without_repeating(self):
        for reply in ("No suddenly dropped, it just feel blocked.", "No.",
                      "My hearing hasn’t suddenly dropped. It just feels blocked.",
                      "It only feels plugged."):
            with self.subTest(reply=reply):
                agent = Agent()
                follow_up = agent.run("My left ear feels blocked and I hear ringing.")
                self.assertIn("Has your hearing suddenly dropped", follow_up)
                answer = agent.run(reply)
                self.assertIn("Otorhinolaryngology (ENT) [KB046]", answer)
                self.assertNotIn("Has your hearing suddenly dropped", answer)
                self.assertIn("otorhinolaryngology-ent", answer)

    def test_ear_sudden_change_overrides_denial_or_blockage(self):
        for reply in ("Yes.", "My hearing dropped suddenly.",
                      "No, my hearing suddenly dropped.",
                      "No hearing loss yesterday, but my hearing suddenly dropped today.",
                      "It just feels blocked, but I suddenly can't hear."):
            with self.subTest(reply=reply):
                agent = Agent()
                agent.run("I have ringing in my left ear.")
                answer = agent.run(reply)
                self.assertIn("triage nurse now", answer)
                self.assertIn("[R014]", answer)
                self.assertNotIn("we recommend: Otorhinolaryngology", answer)

    def test_urgent_bypasses_llm_and_pack(self):
        class NeverCall:
            def interpret(self, *_):
                raise AssertionError("Emergency screening must run first")

        agent = Agent(NeverCall())
        for message in ("I am vomiting blood.", "I have severe abdominal pain.", "I can't catch my breath."):
            with self.subTest(message=message):
                answer = agent.run(message)
                self.assertIn("Alert the nearest hospital triage nurse now", answer)
                self.assertIn("Routine plan paused", answer)
                self.assertTrue(answer.endswith(DISCLAIMER))
        self.assertIsNone(screen("No chest pain or trouble breathing."))
        self.assertIsNotNone(screen("No chest pain, but now I am vomiting blood."))
        row = agent.scenarios["NEW002"]
        pasted = f"{row['utterance']} Eligible when: {row['condition']} I am vomiting blood now."
        self.assertIn("triage nurse now", agent.run(pasted))

    def test_model_proposes_only_known_candidate_and_warns(self):
        class Stub:
            def interpret(self, text, *_):
                return {"candidate_id": "KB007", "age": "36", "warning": "elephant sitting on my chest"}

        agent = Agent(Stub())
        prompt = agent.run("I am due for a routine pulmonary check")
        self.assertIn("coughed up blood", prompt)
        self.assertIsNone(agent.profile.age)
        emergency = agent.run("It feels like an elephant sitting on my chest")
        self.assertIn("triage nurse now", emergency)

    def test_ambiguous_exam_and_booking_gate(self):
        agent = Agent()
        asthma(agent)
        self.assertIn("Pending appointment", agent.run("How should I prepare?"))
        self.assertIn("What exact test", agent.run("I have booked an ultrasound."))
        pack = agent.run("It is a pelvic ultrasound. I am on my period.")
        self.assertIn("cycle-specific", pack)
        self.assertIn("Imaging Zone", pack)

    def test_sedated_escort_and_after_test_snack(self):
        skills = Skills()
        profile = Profile(age=70, fasting=True, sedation=True, surgery=True,
                          department="Gastroenterology & Hepatology")
        prep, timeline, materials, escort, directions = skills.pack(profile, "gastroscopy")
        self.assertIn("adult", escort)
        self.assertIn("Required", escort)
        self.assertIn("after the test", materials)
        self.assertIn("change of clothes", materials)
        self.assertIn("separate slot", timeline)
        self.assertIn("3F, East Zone", directions)

    def test_blood_fasting_and_timing(self):
        skills = Skills()
        p = Profile(age=40, department="Gastroenterology & Hepatology")
        text, timeline, _, escort, where = skills.pack(p, "blood_test")
        self.assertIn("Fast only when instructed", text)
        self.assertIn("Optional", escort)
        self.assertIn("Lab Zone", where)
        self.assertIn("Mock estimate 08:30–10:15", timeline)
        self.assertEqual(render("").count(DISCLAIMER), 1)


if __name__ == "__main__":
    unittest.main()
