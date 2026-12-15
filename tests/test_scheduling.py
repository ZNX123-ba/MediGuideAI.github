import unittest
from mediguide.agent import Agent
from mediguide.library import NOTES,VISITS,DOCS
from data.visit_plan import LINKS,SERVICES,compose
QUESTION="No, I feel fine. I need to book a Resting ECG. Can I do it the same day"

class Scheduling(unittest.TestCase):
    def test_screenshot(self):
        class Probe:
            def interpret(self,msg,p,data):
                self.data=data
                return {}
        probe=Probe()
        a=Agent(probe)
        a.run(a.scenarios['KB001']['utterance'],web=True)
        reply=a.run(QUESTION,web=True)
        for value in ['KB001','SVC011','60–90','2/F','3946 6633','5–10','30 minutes']:
            self.assertIn(value,reply)
        self.assertNotIn("All conditions",reply)
        self.assertFalse(a.profile.booked)
        self.assertIn("60–90",a.run('Can I do it today?',web=True))
        self.assertIn('KB001',probe.data['supporting_files']['pathways'])
        self.assertIn('SVC011',probe.data['services'])
        self.assertEqual((len(NOTES),len(VISITS),len(DOCS)),(67,67,13))
        self.assertNotIn("sources.csv",DOCS)
        self.assertNotIn("department_cards.txt",DOCS)
        self.assertIn("triage nurse now",a.run(QUESTION+" But now I have chest pain.",web=True))

    def test_links(self):
        for link in LINKS:
            a=Agent()
            key,sid=link['triage_id'],link['service_id']
            a.profile.pending=key
            answer=a.run(f"Can I book {sid} on the same day?",web=True)
            opt=next(o for o in compose(key)['options'] if o['service_id']==sid)
            self.assertIn(opt['time_explanation'],answer)
            self.assertIn(SERVICES[sid]['centre_phone'],answer)
