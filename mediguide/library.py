"""Search all upload versions. Only current records govern routing."""
import csv, json, sqlite3, hashlib, re
from .rules import ROOT

BASE = ROOT / "data"
MANIFEST = json.loads((BASE/"manifest.json").read_text())
LIBRARY = BASE/"library.sqlite3"
DOCS = {}
with sqlite3.connect(LIBRARY) as db:
    db.execute("CREATE VIRTUAL TABLE IF NOT EXISTS passages USING fts5(filename,role,body)")
    db.execute("DELETE FROM passages")
    for filename, meta in MANIFEST.items():
        raw=(BASE/"uploads"/filename).read_bytes()
        if hashlib.sha256(raw).hexdigest()!=meta["sha256"]:
            raise ValueError(filename)
        text=raw.decode("utf-8-sig")
        if meta["role"]!="historical":
            DOCS[filename[13:]]=text
        db.executemany("INSERT INTO passages VALUES(?,?,?)",
                       [(filename,meta["role"],part) for part in text.split("\n\n") if part.strip()])
SOURCES=list(csv.DictReader(DOCS["sources.csv"].splitlines()))
CARDS={part.strip().split()[0]:part.strip() for part in DOCS["department_cards.txt"].split("===") if part.strip()}
NOTES={part.split()[0]:part.strip() for part in DOCS["Pathway_Index.md"].split("\n### ")[1:]}

def references(keys):
    return {"source_index":[r for r in SOURCES if keys.intersection(r["linked_ids"].split())],
            "pathways":{k:NOTES[k] for k in keys if k in NOTES},
            "department_reference":{k:CARDS[k] for k in keys if k in CARDS},
            "workflow_reference":DOCS["workflow.txt"],
            "scope":DOCS["README.md"].split("## File guide")[0]}
