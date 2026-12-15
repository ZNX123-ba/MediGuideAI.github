"""Reproduce the closed course edition using only the repository and local encoder."""
from pathlib import Path
import hashlib
import json
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from mediguide.library import DOCS, FILES
from mediguide.search import INDEX

DEST = ROOT / "docs"
BROWSER = ROOT / "browser"


def check_generated():
    # Both Python helpers are the pinned, reviewed course versions. The export
    # tool only runs during this development check, never on the patient page.
    with tempfile.TemporaryDirectory() as temp:
        temp = Path(temp)
        for name, body in DOCS.items():
            if name.endswith((".py", ".json", ".jsonl")):
                (temp/name).write_text(body, encoding="utf8")
        subprocess.run([sys.executable,"-B","export_cards.py"],cwd=temp,check=True)
        for name in ("visit_cards.txt","service_cards.txt","Pathway_Index.md"):
            if (temp/name).read_text(encoding="utf8") != DOCS[name]:
                raise ValueError("Generated reference differs from upload: "+name)


def build():
    check_generated()
    package = {"data/"+k:v for k,v in DOCS.items()}
    for skill in ("prep_rules","time_simulation","materials_checklist","escort_logic","wayfinding"):
        path = f"skills/{skill}.json"
        package[path] = (ROOT/path).read_text()
    package["data/__init__.py"] = ""
    for name in ("agent","booking","catalog","context","followup","guidance","library","rules","safety","visit","__init__"):
        path = "mediguide/"+name+".py"
        package[path] = (ROOT/path).read_text()
    # Only detection patterns are shipped. Never add links, old records, invented
    # geography, scheduling defaults or a remote interpreter to the factual index.
    patterns = json.loads((ROOT/"data/safety_patterns.json").read_text())
    package["data/safety_patterns.json"] = json.dumps({"rules":patterns["rules"]})
    package["data/change_signals.json"] = (ROOT/"data/change_signals.json").read_text()
    package["mediguide/search.py"] = (BROWSER/"search.py").read_text()
    package["bridge.py"] = (BROWSER/"bridge.py").read_text()
    aux, vectors = INDEX.reference_vectors()
    vocab = INDEX.tokenizer.get_vocab()
    keys = list(INDEX.keys)+aux
    matrix = INDEX.matrix.astype("<f4").tobytes()+vectors.astype("<f4").tobytes()
    assert len(matrix)==len(keys)*5*384*4
    terms = json.dumps({"keys":keys, "vocab":vocab},ensure_ascii=False,sort_keys=True,separators=(",",":"))
    guide = json.dumps(package,ensure_ascii=False,sort_keys=True,separators=(",",":"))
    shutil.copyfile(BROWSER/"intent.js", DEST/"intent.js")
    fingerprint = hashlib.sha256(guide.encode()+terms.encode()+matrix+
        (DEST/"intent.js").read_bytes()+(DEST/"intent/manifest.json").read_bytes()).hexdigest()[:12]
    page = (ROOT/"mediguide/web.html").read_text()
    start, end = page.index("<!-- runtime -->"), page.index("<!-- end runtime -->")
    page = page[:start]+(BROWSER/"runtime.html").read_text()+page[end+len("<!-- end runtime -->"):]
    (DEST/"index.html").write_text(page.replace("__BUILD__", fingerprint))
    (DEST/"guide.json").write_text(guide)
    (DEST/"embeddings.bin").write_bytes(matrix)
    (DEST/"terms.json").write_text(terms)
    shutil.copyfile(ROOT/"models/model.onnx", DEST/"model.onnx")
    print(f"{fingerprint}: {len(FILES)} files, {len(INDEX.keys)} routing records, {len(aux)} additional reference vectors × 5")


if __name__=="__main__":
    build()
