# MediGuide AI

**[Open MediGuide AI on GitHub Pages](https://znx123-ba.github.io/MediGuideAI.github/)** · English demo · No sign-in required

MediGuide AI helps users explore hospital departments and plan a fictional visit. The demo is for education only. It has no connection to hospital appointments and is not clinically validated. Never enter real patient information.

## Browser edition

The `docs/` directory contains a snapshot of the published site, including the Python runtime, search model, knowledge records and licenses. It runs locally in the browser without API keys. To serve it on your computer, run the following from the project root and open http://localhost:8080.

```sh
python -m http.server 8080 --bind 127.0.0.1 --directory docs
```

The first semantic search downloads model assets from the same site. A keyword search is available when model loading fails. Run `node tests/browser.cjs` with Node 22 or newer to test the bundled application. Editing Python source does not automatically refresh this snapshot.

### Publishing to GitHub Pages

GitHub Pages serves the files in `/docs` on `main` at [https://znx123-ba.github.io/MediGuideAI.github/](https://znx123-ba.github.io/MediGuideAI.github/). Push changes to that directory to update the live site. Keep asset paths relative to the project URL and retain `docs/.nojekyll` to serve the bundled files unchanged. Check the [deployment runs](https://github.com/ZNX123-ba/MediGuideAI.github/actions) after publishing.

The browser edition runs the navigation rules and search locally. It needs no Python server, API key or ChatGPT account. Never include secrets in the published files.

## Python edition

Use Python 3.12 with SQLite FTS5 and install the dependencies in a virtual environment.

```sh
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m mediguide.web
```

On Windows PowerShell, activate the environment with `.venv\Scripts\Activate.ps1`. The Python service starts on http://localhost:3000. Use it in a trusted development environment. The application rebuilds local SQLite indexes from the records and upload manifest. The static demo and the development server use different runtimes.

## Local retrieval

The model files under models/ are the tokenizer and quantized ONNX encoder from [sentence-transformers/all-MiniLM-L6-v2](https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2) (Apache 2.0). The source paths are tokenizer.json and onnx/model_quint8_avx2.onnx, saved as tokenizer.json and model.onnx. The preview runs CPU inference locally. The index is rebuilt on startup if the inputs or model change.

The SQLite documents table stores each full source record, filename and five normalized 384-dimensional float32 embeddings in the order defined by GROUPS in mediguide/search.py. The main file contains 90 records. Three supplemental first visits are indexed separately by source. Queries use cosine similarity, word overlap and exact matches. The reference panel shows up to eight hits. Scores are search signals, not clinical probabilities. The optional chat model receives matching rows under matched_records. No fine-tuning occurs. Emergency screening takes precedence. Never infer that a similar record proves eligibility.

Run `python -m unittest discover -s tests -v` to check source coverage, sample paraphrases, safety and simulated model requests.

## English website

Run `python -m mediguide.web` from this directory and visit http://localhost:3000.
Use fictional information. The website uses the supplied directory for locations and the course planning estimates for visit durations. The mock map and schedule below apply to the CLI. A structured booking bypasses model interpretation and preserves the matching case. Open safety checks remain reminders. Booking does not confirm clinical eligibility.

The optional interpreter uses `mediguide/context.py` to select relevant records from both card files, reviews, test links, service records and routing rules. The supplied `data/visit_plan.py` produces scenario plans. A potential link cannot establish a booked test. No key is required for the local paths. Setting OPENAI_API_KEY on the server enables sending fictional chat data and retrieved material to OpenAI. Do not enter real patient data.

## Run

```sh
python -m mediguide --offline
python -m unittest discover -s tests -v
```

For hybrid mode, provide `OPENAI_API_KEY` in the environment and run `python -m mediguide`.
`MEDIGUIDE_MODEL` defaults to `gpt-4.1-mini`. The model receives fictional conversation context and candidate records, and returns structured evidence and an optional known scenario ID. The agent controls safety checks, routing confirmation, the displayed text and all logistics. Local mode remains available if the model cannot be reached. Use `/reset` for a new patient and `/quit` to exit.

Try these turns in order:

1. `My asthma has been stable lately. Where can I book my usual review?`
2. `I am 36, female. It has been stable for three months. No increased breathlessness and no blood.`
3. `I have booked an afternoon appointment. What should I bring?`

For a different case, reset and paste the full patient wording from a supplied visit card. Reply to the check and confirm the listed conditions. Natural-language coverage in local mode includes the two focused follow-up examples and the uploaded patient wording.

## Layout

| Path | Purpose |
| --- | --- |
| `mediguide/agent.py` | Dialogue state, scenario selection, booking and preparation gates, and the required response template |
| `mediguide/dialogue.py` | Optional OpenAI dialogue interpreter |
| `mediguide/safety.py` | Local red-flag and medication screening before model or logistics calls |
| `mediguide/rules.py` | Deterministic engines for the five data-driven skills |
| `skills/prep_rules.json` | Exact-order preparation and special considerations |
| `skills/time_simulation.json` | Morning/afternoon schedules, consultation blocks and exam timing |
| `skills/materials_checklist.json` | Registration, test-specific, fasting and surgery materials |
| `skills/escort_logic.json` | Sedation, children, older adults and mobility support |
| `skills/wayfinding.json` | Fictional building, floor and zone, plus a mock booking URL |
| `data/` | Supplied outpatient, review, routing and service data plus local screening patterns and a supported-exam catalog |
| `tests/` | Regression checks for the 67 supplied prompts, multi-turn state, safety bypass and prep rules |

The booking URL uses the reserved `.example` domain. Specialty links point to the supplied hospital information. Clock times, map locations and escort policies labeled mock are fictional. The timing simulator assumes a separate, same-day test block only for an explicitly named booked test. It omits a combined finish if blocks do not fit. A consultation-first case never creates a test order. If a patient is instructed to fast, the appointment letter controls the interval and permitted fluids. A possible pregnancy is disclosed to imaging staff before X-ray. Menstrual guidance depends on the exact exam. Planned surgery and sedation follow the facility's own instructions.

The prototype does not diagnose, book, validate authorizations or provide clinical clearance. Tests cover scripted examples and a stubbed model integration. The rules and LLM may both miss urgent paraphrases. Use fictional details only.
