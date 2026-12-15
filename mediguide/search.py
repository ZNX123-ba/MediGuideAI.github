"""Local retrieval. No chat messages or query vectors are stored."""
import hashlib
import json
import re
import sqlite3
import sys
from .rules import ROOT

sys.path.insert(0, str(ROOT / ".vendor"))
import numpy as np
import onnxruntime as ort
from tokenizers import Tokenizer

ort.disable_telemetry_events()
FILES = [ROOT / 'data' / name for name in ('knowledge_base.jsonl', 'first_visit.jsonl')]
MODEL = ROOT / 'models'
DB = ROOT / 'data' / 'search.sqlite3'
FIELDS = 'id action topic utterance condition department rationale clarifying_question next_step source_scope source_url'.split()
GROUPS = [('topic',), ('utterance',), ('condition','clarifying_question'), ('rationale','next_step'), ('id','action','department','source_scope')]
TOKEN = re.compile('[a-z0-9]+')

def normalize(s):
    return ' '.join(TOKEN.findall(s.lower()))


class Search:
    def __init__(self):
        self.records = {}
        digest = hashlib.sha256(repr(GROUPS).encode())
        for path in FILES:
            raw = path.read_bytes()
            digest.update(raw)
            for line in raw.decode('utf-8-sig').splitlines():
                r = json.loads(line)
                if r['id'] in self.records or set(r) != set(FIELDS) or any(not isinstance(v,str) for v in r.values()):
                    raise ValueError(f"Invalid or duplicate record in {path}: {r.get('id')}")
                self.records[r['id']] = r
        for name in ('model.onnx','tokenizer.json'):
            digest.update((MODEL / name).read_bytes())
        self.tokenizer = Tokenizer.from_file(str(MODEL / 'tokenizer.json'))
        self.tokenizer.enable_padding()
        self.tokenizer.no_truncation()
        opt = ort.SessionOptions()
        opt.intra_op_num_threads = 2
        self.session = ort.InferenceSession(str(MODEL / 'model.onnx'),opt,providers=['CPUExecutionProvider'])
        self.keys = list(self.records)
        self.labels = {normalize(r[k]):r['id'] for r in self.records.values() for k in ('id','topic','utterance')}
        with sqlite3.connect(DB,timeout=60) as db:
            db.execute('CREATE TABLE IF NOT EXISTS documents(id TEXT PRIMARY KEY,source TEXT,record TEXT,vectors BLOB,version TEXT)')
            rows = db.execute('SELECT id,record,vectors FROM documents WHERE version=? ORDER BY rowid',(digest.hexdigest(),)).fetchall()
            if [r[0] for r in rows] != self.keys:
                chunks = [' '.join(row[k] for k in group) for row in self.records.values() for group in GROUPS]
                embeddings = np.vstack([self.encode(chunks[i:i+12], True) for i in range(0,len(chunks),12)])
                self.matrix = embeddings.reshape(len(self.keys),len(GROUPS),-1)
                db.execute('DELETE FROM documents')
                db.executemany('INSERT INTO documents VALUES(?,?,?,?,?)', [
                    (key,(FILES[1] if key.startswith("NEW") else FILES[0]).name,json.dumps(self.records[key]),vec.tobytes(),digest.hexdigest())
                    for key,vec in zip(self.keys,self.matrix)])
            else:
                self.records = {key:json.loads(record) for key,record,_ in rows}
                self.matrix = np.stack([np.frombuffer(row[2],dtype=np.float32) for row in rows]).reshape(len(rows),len(GROUPS),-1)
        self.fields = [set(normalize(v) for k,v in row.items() if v and k!='source_url') for row in self.records.values()]
        self.words = [set(TOKEN.findall(' '.join(v for k,v in row.items() if k!='source_url').lower())) for row in self.records.values()]

    def encode(self,texts,source=False):
        tokens = self.tokenizer.encode_batch(texts)
        if source and any(len(t.ids)>256 for t in tokens):
            raise ValueError('Source segment too long. Split the field group before indexing.')
        feed = {k:np.array([getattr(t,attr)[:256] for t in tokens],dtype=np.int64)
                for k,attr in [('input_ids','ids'),('attention_mask','attention_mask'),('token_type_ids','type_ids')]}
        states = self.session.run(None,feed)[0]
        pooled = (states*feed['attention_mask'][:,:,None].astype(np.float32)).sum(axis=1)
        return pooled/np.maximum(np.linalg.norm(pooled,axis=1,keepdims=True),1e-8)

    def reference_vectors(self):
        from .library import extra_segments
        if not hasattr(self,"auxiliary"):
            groups = extra_segments()
            chunks = [text for row in groups.values() for text in row]
            vectors = np.vstack([self.encode(chunks[i:i+12], True) for i in range(0,len(chunks),12)])
            self.auxiliary = list(groups), vectors.reshape(len(groups),5,-1)
        return self.auxiliary

    def reference_scores(self,text):
        keys, vectors = self.reference_vectors()
        query = self.encode([text])[0]
        return {**dict(zip(self.keys,self.matrix @ query)), **dict(zip(keys,vectors @ query))}

    def query(self,text,limit=5):
        normalized = normalize(text)
        if not normalized:
            return []
        exact = self.labels.get(normalized)
        terms = set(normalized.split())
        similarities = self.matrix @ self.encode([text])[0]
        topical = similarities[:,:2].max(axis=1)
        score = np.maximum(topical,similarities[:,2:].max(axis=1)*0.84)
        score += np.array([.09*len(terms & w)/len(terms) for w in self.words])
        score += np.array([.40 if normalized in fields else 0 for fields in self.fields])
        if exact:
            score[self.keys.index(exact)] = 2
        return [(self.keys[i],float(score[i]),float(topical[i])) for i in np.argsort(-score)[:limit]]

    def candidate(self,hits):
        if not hits:
            return ''
        key,score,sim = hits[0]
        if (sim < .60 or (len(hits)>1 and score-hits[1][1]<.055)):

            return ''
        return key


INDEX = Search()
