import unittest
from mediguide.agent import Agent, DISCLAIMER
from mediguide.context import EXAMS, VISITS, RULES, context
from data.visit_plan import SERVICES, REVIEWS, LINKS

CASE = ("I am a 28-year-old female with recurring upper stomach pain and bloating after meals "
        "for two weeks. No severe pain or fever. Which department should I book, and how do I make an appointment?")
GI = 'Gastroenterology & Hepatology'


class VisitTests(unittest.TestCase):
    def test_booking(self):
        for mode in ('form', 'chat'):
            a = Agent()
            self.assertIn('KB009', a.run(CASE, web=True))
            answer = (a.prepare_booking(GI, 'Monday','09:30') if mode == 'form' else
                      a.run('I have booked Gastroenterology & Hepatology on Monday at 09:30. Consultation only.', web=True))
            for term in ('meal and pain diary', 'previous abdominal investigations', 'Monday 09:30',
                         'check-in starts at 09:30', '10:00–10:30','enquiry point', 'Only the consultation', DISCLAIMER):
                self.assertIn(term, answer)
            self.assertNotIn('Before registering', answer)
            self.assertIn('triage nurse now', a.run('I passed black, tarry stools.', web=True))

    def test_services(self):
        a = Agent()
        a.run(CASE, web=True)
        for sid, service in SERVICES.items():
            result = a.prepare_booking(GI, 'Monday', '09:30', sid)
            for key in ('preparation', 'bring_for_this_test','centre_phone','companion','timing_scope'):
                self.assertIn(service[key],result)
            self.assertIn(sid,result)

    def test_index(self):
        self.assertEqual(set(VISITS),set(REVIEWS))
        self.assertEqual(set(EXAMS),set(SERVICES))
        self.assertEqual((len(VISITS),len(EXAMS),len(LINKS),len(RULES)), (67,26,48,26))
        a = Agent()
        for key in VISITS:
            evidence = context('',a.profile,a.scenarios,key)
            self.assertEqual(set(evidence['services']),{x['service_id'] for x in LINKS if x['triage_id']==key})
            self.assertIn(REVIEWS[key]['bring'], evidence['visits'][key]['card'])

    def test_dialogue(self):
        class Probe:
            def interpret(self,text,profile,evidence):
                self.data = evidence
                return {}
        probe = Probe()
        a = Agent(probe)
        a.run(a.scenarios['KB002']['utterance'],web=True)
        self.assertIn('SVC015',probe.data['services'])
        self.assertIn('KB002',probe.data['visits'])
        self.assertEqual(probe.data['routing_rules'],RULES)
        result = a.run("I have booked on Monday 10am", web=True)
        self.assertNotIn('SVC015',result)
        self.assertIn('SVC015',a.run('I also booked ABPM', web=True))

    def test_model_payload(self):
        import io
        import json
        from unittest.mock import patch
        from mediguide.dialogue import LLMDialogue
        with patch('mediguide.dialogue.urlopen') as request:
            request.return_value = io.BytesIO(b'{"choices":[{"message":{"content":"{}"}}]}')
            agent = Agent(LLMDialogue('dummy','test'))
            agent.run(agent.scenarios['KB002']['utterance'],web=True)
            payload = json.loads(request.call_args.args[0].data)
            refs = json.loads(payload['messages'][1]['content'])['reference_data']
            self.assertEqual(refs['matched_records']['KB002'],agent.records['KB002'])
            self.assertIn('SVC015',refs['services'])
            self.assertEqual(refs['visits']['KB002']['card'], VISITS['KB002'])
            self.assertEqual(refs['services']['SVC015']['directory'], SERVICES['SVC015'])
            self.assertEqual(len(refs['routing_rules']),26)
            agent.run('I am vomiting blood.',web=True)
            request.assert_called_once()
