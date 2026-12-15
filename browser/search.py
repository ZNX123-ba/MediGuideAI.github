import re
from data.visit_plan import TRIAGE
class NeedsSearch(Exception): pass
class Search:
 records=TRIAGE
 similarities=None
 def reference_scores(self, text):
  if self.similarities is None: raise NeedsSearch(text)
  return self.similarities

 def query(self,text,limit=5):
  def normalize(t):
   return ' '.join(re.findall('[a-z0-9]+',t.lower()))
  norm=normalize(text)
  if not norm: return []
  terms=set(norm.split())
  if self.similarities is None:
   for k,r in TRIAGE.items():
    if norm in [normalize(r[j]) for j in ('id','topic','utterance')]:
     return [(k,2,1)]
   raise NeedsSearch(text)
  if self.similarities:
   hits=[]
   for k,r in TRIAGE.items():
    vec=self.similarities[k]
    topical=max(vec[:2])
    score=max(topical,.84*max(vec[2:]))
    score+=.09*len(terms & set(normalize(' '.join(v for name,v in r.items() if name != 'source_url')).split()))/len(terms)
    if norm in [normalize(v) for name,v in r.items() if v and name != 'source_url']: score+=.4
    hits.append((k,score,topical))
   return sorted(hits,key=lambda row:-row[1])[:limit]
  def tokens(s):
   return set(re.findall('[a-z0-9]+',s.lower()))-set('i my the had me and a an do is has was can it been to have for where what which of with in this would should doctor clinic referred specialist need'.split())
  q=tokens(text)
  hits=[]
  for k,r in TRIAGE.items():
   top=tokens(r['topic'])
   common=q & (top|tokens(r['utterance']))
   score=(len(common)+len(top&q)*.5)/max(len(q),3)
   if k.lower() in q or r['topic'].lower() in text.lower():score=2
   hits.append((k,score,len(common)))
  return sorted(hits,key=lambda row:-row[1])[:limit]
 def candidate(self,h):
  if not h:return ''
  if self.similarities or h[0][1]==2:
   return h[0][0] if h[0][2]>=.6 and (len(h)==1 or h[0][1]-h[1][1]>=.055) else ''
  return h[0][0] if h[0][1]>=.65 and h[0][2]>=2 and h[0][1]-h[1][1]>.1 else ''
INDEX=Search()
