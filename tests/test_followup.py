import unittest
from mediguide.agent import Agent, DISCLAIMER

EAR = "My left ear feels blocked and I hear ringing."
DROP = "No, it just dropped in left ear."
BLOCK = "NO, I just feel blooked."


class FollowUp(unittest.TestCase):
    def start(self):
        a = Agent()
        self.assertIn('Has your hearing suddenly dropped', a.run(EAR,web=True))
        return a

    def test_screenshot(self):
        a = self.start()
        for msg in (DROP, BLOCK, "I booked on Monday 10am"):
            answer = a.run(msg,web=True)
            self.assertIn("[R014]",answer)
            self.assertNotIn("Has your hearing suddenly dropped",answer)
            self.assertNotIn("Your booked visit",answer)
            self.assertTrue(answer.endswith(DISCLAIMER))
        self.assertIn('[R014]',a.prepare_booking('Otorhinolaryngology (ENT)','Monday','10:00'))

    def test_negative(self):
        for msg in (BLOCK, "No, it did not drop.", "I can hear normally.", "Only plugged", "No sudden hearing change.", "Nope"):
            with self.subTest(msg=msg):
                a = self.start()
                reply = a.run(msg,web=True)
                self.assertIn("Otorhinolaryngology (ENT) [KB046]",reply)
                self.assertIn("Previous hearing tests",reply)
                self.assertIn("1/F",reply)
                self.assertNotIn("Has your hearing suddenly dropped",reply)
                pack = a.run("I have booked on Monday 10am",web=True)
                self.assertIn("Monday 10:00",pack)
                self.assertIn("Only the consultation",pack)

    def test_changed(self):
        for msg in ("Yes, only my left ear.", "It just dropped.", "I'm unsure.", "No, I can't hear on the right."):
            self.assertIn('[R014]',self.start().run(msg,web=True))
        a = self.start()
        a.run(BLOCK,web=True)
        self.assertIn('[R014]',a.run("It just dropped now.",web=True))

    def test_priority(self):
        for row in Agent().priority.values():
            with self.subTest(rule=row['id']):
                result = Agent().run(row["utterance"],web=True)
                self.assertIn('[' + row["id"] + ']',result)
                self.assertIn(row["clarifying_question"] if row["action"]=="clarify" else "Routine plan paused",result)
                self.assertTrue(result.endswith(DISCLAIMER))

    def test_first_visit(self):
        for key in ['NEW001','NEW002','NEW003']:
            a=Agent()
            a.run(a.records[key]['utterance'],web=True)
            self.assertIn('How old',a.run('No to all.',web=True))
            answer=a.run('I am 32, female. A few seconds.' if key=='NEW001' else 'I am 32, female.',web=True)
            if key=='NEW001' and 'How long' in answer:
                answer=a.run('5 seconds',web=True)
            self.assertIn(a.scenarios[key]['department'],answer)

    def test_multi_turn_safety(self):
        a=Agent()
        a.run('I might be pregnant.',web=True)
        self.assertIn('R017',a.run('I have some spotting.',web=True))
        self.assertIn('R022', Agent().run('Should I take twice my dose?',web=True))
        for k in ['KB002','KB007','KB009']:
            a=Agent()
            a.run(a.records[k]['utterance'],web=True)
            self.assertIn('Clinic to contact:',a.run('No.',web=True))
