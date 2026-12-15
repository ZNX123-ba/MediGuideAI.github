import json
import sqlite3
import unittest
import numpy as np
from mediguide.search import INDEX, DB, FILES
from mediguide.agent import Agent
from mediguide.context import context


class TestIndex(unittest.TestCase):
    def test_upload(self):
        data = [json.loads(line) for line in FILES[0].read_text().splitlines()]
        self.assertEqual(len(data), 90)
        with sqlite3.connect(DB) as db:
            stored = {k:json.loads(value) for k,value in db.execute(
                'select id,record from documents where source=?',(FILES[0].name,))}
        self.assertEqual(stored,{r["id"]:r for r in data})
        self.assertEqual(INDEX.matrix.shape,(93,5,384))
        self.assertTrue(np.allclose(np.linalg.norm(INDEX.matrix,axis=2),1,atol=1e-4))
        for row in data:
            for key in ('id','topic','utterance'):
                self.assertEqual(INDEX.query(row[key],1)[0][0],row['id'])

    def test_model_evidence(self):
        agent = Agent()
        for key,record in INDEX.records.items():
            evidence = context(record['utterance'],agent.profile,agent.scenarios,'')
            self.assertEqual(evidence['matched_records'][key],record)

    def test_paraphrases(self):
        for key,text in {
            'KB014':'My doctor found protein in my pee several times',
            'KB024':'My GP told me to see someone because my thyroid labs came back abnormal',
            'KB052':'I need my annual glaucoma check',
            'KB017':'I need to arrange dialysis after relocating',
            'KB060':'I want to book a vaccine for my toddler',
            'KB022':'My physician keeps seeing elevated glucose on repeat bloodwork',
            'KB050':'My voice is hoarse and my throat is sore',
            'R011':'I see blood when I pee',
            'R007':'My stools are black and sticky'
        }.items():
            with self.subTest(key=key):
                self.assertEqual(INDEX.query(text)[0][0],key)
                reply = Agent().run(text,web=True)
                self.assertIn(key,reply)
                if key.startswith('R'):
                    self.assertIn('triage nurse now',reply)
                else:
                    self.assertNotIn('we recommend:',reply)

    def test_uncertain(self):
        for q in ('Where can I park?', 'I do not have glaucoma.', 'I need a clinic.'):
            self.assertFalse(Agent().run(q,web=True).startswith('Checking whether'))
            a=Agent()
            a.run(q,web=True)
            self.assertFalse(a.profile.pending or a.profile.department)
