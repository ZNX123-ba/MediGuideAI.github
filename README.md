# MediGuide AI

**[Open MediGuide AI on GitHub Pages](https://znx123-ba.github.io/MediGuideAI.github/)** · English demo · No sign-in required

MediGuide AI helps users explore hospital departments and plan a fictional visit. The demo is for education only. It has no connection to hospital appointments and is not clinically validated. Never enter real patient information.

## What the published guide uses

The English GitHub Pages app runs in the browser. It loads static assets from this project, including the Pyodide runtime, the course records and a local MiniLM search encoder. Questions and appointment details stay in the tab. There is no live booking, generative API, external search or retrieval from hospital websites. The browser restricts connections to the same origin. Use fictional examples only.

Open **Search the knowledge base** and try `SVC011`, `Resting ECG`, `ABPM` or `KB046`. Choose **View full record** to see related cases, tests and source files. The **Browse all 13 project files** menu opens local text for review. Original reference URLs remain in the unmodified source archive. Search results and replies omit outbound citations. Viewing a reference does not change the chat state or create a booking.

For a booked test with no consultation, select **Test only · no consultation** in the appointment form. Only give the test name and details stated on the appointment letter. For a symptom or a change in symptoms, use the chat and follow the hospital staff's instructions.

## Active edition

The 13 files listed in `mediguide/library.py` are pinned by digest in `data/manifest.json`. Historical files, the old department cards and the earlier source index are excluded. Technical files are available as reference text and cannot supply an additional diagnosis, clinic, order or medication instruction.

| Files | Role |
| --- | --- |
| `knowledge_base.jsonl`, `first_visit.jsonl` | 90 main records and 3 first visits |
| `routing_rules.json` | 26 priority, clarification and handoff records, also present in the main set |
| `scenario_review.jsonl`, `test_links.json` | 67 visit plans, 48 conditional links across 46 scenarios |
| `service_directory.jsonl` | 26 services with preparation, location, timing and contact details |
| `visit_cards.txt`, `service_cards.txt`, `Pathway_Index.md` | Full cards, scenario notes and cross-references |
| `workflow.txt`, supplied `README.md` | Workflow and interpretation conventions, available for review separately from clinical entries |
| `visit_plan.py`, `export_cards.py` | Runtime plan composition and build-time regeneration checks |

The library finds 119 unique IDs. Plan and test vectors can rank reference matches but cannot select a clinic or confirm an order. Language recognition, safety checks and the fixed disclaimer are application controls. The earlier fictional logistics in `legacy/mock_skills/` and the experimental remote adapter are excluded from the published bundle. Neither the website nor the command-line entry point enables external model calls. The app can miss phrasings and return an incorrect match. Its coverage tests are not clinical validation.

## Local dialogue and visit planning

The GitHub Pages edition runs the Python agent in Pyodide. The five JSON files in `skills/` control the fields and rules evaluated by `mediguide/visit.py`. The build copies each file into `docs/guide.json`. The application reads them from its in-memory file system. The supplied `compose` and `navigation_reply` functions format eligible case plans. A booking adds a five-part pack. The timing calculation uses the reported time and structured allowances, with separate handling for integrated, consecutive and later visits. A reported booking does not reserve a hospital slot.

After a clinic or service is identified, a worker can load SmolLM2-135M-Instruct from the same site (about 99 MB on first use). The worker reads the last message, the current question and relevant visit details to select a follow-up topic. Its output vocabulary contains only preparation, time, documents, companion, location and other. The agent retains the fictional profile, checks warnings first and handles explicit instructions deterministically. The model can route an indirect service question or bring a relevant part of the pack to the top. It cannot clear a clinical check, confirm an order or generate medical facts. Mistakes are possible. Expand the full plan to check all five sections. New case clears the active dialogue.

The page works in rules mode during startup, with Data Saver enabled, on timeout or if the worker fails. The Python development server and CLI use rules without the browser worker. There is no hospital booking integration. Only the uploaded information can supply times, directions or test instructions.

### Model provenance

The bundled weights derive from HuggingFaceTB/SmolLM2-135M-Instruct (Apache 2.0, see `docs/licenses/smollm2.txt`). The optional release tool `python tools/build_intent.py PATH` expects the original `onnx/model_q4.onnx` and `tokenizer.json` together under PATH as `model_q4.onnx` and `tokenizer.json`. It needs onnx, onnxruntime and numpy. It verifies the source model digest, quantizes the token embeddings to int8, restricts the output projection to six tokens and splits the graph into checksummed files. It is unnecessary for a normal page build.

## Run and publish

Serve the existing snapshot with the following command and open http://localhost:8080.

```sh
python -m http.server 8080 --bind 127.0.0.1 --directory docs
```

To work on the Python version, use Python 3.12 and install dependencies in a virtual environment. Run the following commands from the project root.

```sh
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python tools/build_pages.py
python -m unittest discover -s tests -v
node tests/browser.cjs
```

Use Node 22 or newer for the browser runtime checks. On Windows PowerShell activate the environment with `.venv\Scripts\Activate.ps1`. Run `python -m mediguide.web` for the Python development server on port 3000 or `python -m mediguide --offline` for the terminal guide.

The build uses the two pinned Python helpers to verify both card files and the pathway index against the structured data. Review any new helper code before updating the manifest. The build packages the shared interface in `mediguide/web.html` with the browser adapter in `browser/`, regenerates the 93 triage, 67 planning and 26 service vector groups, and writes the static edition to `docs/`. Run it again after source edits. Retain `docs/.nojekyll` and push the updated `docs/` to `main` to deploy through GitHub Pages.

The local search model uses the tokenizer and quantized ONNX encoder from sentence-transformers/all-MiniLM-L6-v2 (Apache 2.0). Bundled runtime and model licenses are in `docs/licenses/`. The first semantic search loads the model from the same site. A lexical fallback remains available if that fails.
