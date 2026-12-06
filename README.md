# TraceLedger

A local prototype for explainable duplicate invoice detection, review decisions, and historical report impact analysis. This repository implements a focused demonstration of the COMP 8800 proposal. The prototype is not a production accounting system.

## 1. What each technology does

- Docker Compose starts PostgreSQL. Docker runs the database, not the Python web application.
- PostgreSQL stores invoices, fixed record versions, comparison evidence, human decisions, exclusions and report snapshots.
- Python runs import validation, feature comparisons, model training and review transactions.
- scikit-learn trains a small decision tree and exposes its actual decision paths.
- Streamlit displays a local browser interface at `http://localhost:8501`.
- Psycopg sends parameterized SQL queries to PostgreSQL.

For a single-user local demonstration, no separate REST API or cloud service is necessary.

## 2. Requirements

- macOS with VS Code and Docker Desktop
- Python 3.12 or 3.13 and `pip`
- 8 GB RAM recommended, approximately 5 GB disk space
- Terminal access inside VS Code

If Python is not installed, obtain the macOS installer from https://www.python.org/downloads/macos/ . Docker Desktop instructions: https://docs.docker.com/desktop/setup/install/mac-install/ .

### Verify software in VS Code Terminal

```bash
python3 --version
docker --version
docker compose version
```

Open Docker Desktop before running the next steps. Wait until its engine has started.

## 3. Open the project

1. Unzip `TraceLedger_Prototype.zip` into a permanent folder, such as `Documents/TraceLedger_Prototype`.
2. Open VS Code.
3. Select **File > Open Folder** and select `TraceLedger_Prototype`.
4. Select **Terminal > New Terminal**.
5. Make sure the Terminal is in the directory containing `docker-compose.yml`, `requirements.txt`, and `app.py`.

## 4. Create a Python environment

A virtual environment isolates this project's Python packages from the rest of your computer.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

Once activated, the Terminal usually displays `(.venv)` before the prompt. When returning later, run `source .venv/bin/activate` again.

If VS Code asks which Python interpreter to use, select `.venv/bin/python`.

## 5. Start PostgreSQL

```bash
docker compose up -d
docker compose ps
```

`up -d` starts the database in the background as a Docker service. The Compose file uses PostgreSQL 17 and stores database files in a persistent Docker volume. It exposes port **5433 only on localhost**, avoiding interference with a local PostgreSQL instance using 5432.

To check readiness:

```bash
docker compose exec db pg_isready -U traceledger -d traceledger
```

Expected output includes `accepting connections`.

## 6. Set up the connection and database tables

```bash
cp .env.example .env
python -m scripts.init_db
```

The `.env` file gives Python the local PostgreSQL connection string. It contains a demonstration password and is excluded from Git. Use different credentials before any nonlocal deployment.

`init_db` runs `sql/schema.sql`. It creates all tables, relationships, indexes, database validation constraints, and integrity triggers. Re-running it is supported for the same prototype schema.

To view the database directly:

```bash
docker compose exec db psql -U traceledger -d traceledger
```

At the `traceledger=#` prompt:

```sql
\dt
SELECT * FROM data_revision;
\q
```

Optional: in DBeaver Community, create a PostgreSQL connection using host `127.0.0.1`, port `5433`, database `traceledger`, username `traceledger`, password `traceledger_dev`.

## 7. Train the decision tree

```bash
python -m scripts.train_model
```

This generates a synthetic **training dataset of pair examples** in memory, divides the synthetic bill families into 60% training, 20% validation and 20% held-out test families, and chooses tree settings and a fuzzy-rule threshold using validation data. It prints the final metrics and saves:

- `artifacts/decision_tree.joblib` — current trained model
- `artifacts/evaluation.json` — settings and synthetic evaluation results
- `artifacts/model_history/<file hash>.joblib` — preserved copy of the trained model

The saved model is local and does not use a paid AI API. The reported metrics are **demonstration results for one synthetic seed**, not generalizable estimates of workplace accuracy. The full proposal calls for a five-seed experiment and a 10,000-record workload; those are later milestones.

## 8. Generate demonstration CSV data

```bash
python -m scripts.make_sample_data
```

Creates:

- `data/sample_invoices.csv` — larger generated dataset
- `data/acceptance_example.csv` — the two-invoice example from Appendix B (included in the zip)
- `data/sample_truth_NOT_FOR_MODEL.csv` — separate labels for checking planted cases

The generated import has fictional supplier records, near-duplicates and legitimate recurring charges. The hidden family labels are **not** passed into detection features.

To make a bigger file later:

```bash
python -m scripts.make_sample_data --count 1000 --seed 42 --output data/sample_1000.csv
```

Do not import test-label CSV files as invoices.

## 9. Start the interface

```bash
python -m streamlit run app.py
```

Your browser should open `http://localhost:8501`.

Use the sidebar in this sequence:

1. **Overview** — see invoice count, active exclusions and included total.
2. **Import invoices** — to reproduce the exact proposal example, upload `data/acceptance_example.csv` **first into an empty database**. For a larger review queue later, import `data/sample_invoices.csv`.
3. **Detect duplicates** — generate candidate pairs and save a decision-tree score and actual path for each pair.
4. **Review queue** — compare source invoice records, see the path, choose an invoice to retain, and preview the before/after totals.
5. **Approve and exclude** — save a decision and one active exclusion in a database transaction. Or use **Keep both** / **Leave unresolved** without excluding anything.
6. **Reports and snapshots** — view gross totals by month or supplier, including the saved report before and after approval.
7. **Invoice corrections** — create a new invoice version while keeping the earlier version and its old evidence intact.
8. **Review history** — see decisions with timestamps and reviewer names.
9. **Detection history** — inspect saved version pairs and paths from earlier runs.
10. **Model evaluation** — inspect the synthetic rule-vs-model comparison.

Use **Ctrl+C** in Terminal to stop Streamlit. Docker can remain running or be stopped separately.

## 10. Run automated checks

```bash
python -m pytest -q
```

The no-database unit tests check normalization, comparisons, validation, and decision paths.

For optional **integration tests**, create a separate database and use it for the test suite:

```bash
docker compose exec db psql -U traceledger -d postgres -c "CREATE DATABASE traceledger_test;"
export TRACELEDGER_TEST_DATABASE_URL="postgresql://traceledger:traceledger_dev@localhost:5433/traceledger_test"
python -m pytest -q
```

Integration tests **reset data inside `traceledger_test`**. Never point them at the main `traceledger` database. They check repeat import, a complete approval, rollback on injected failure, saved snapshots, corrections and stale-preview rejection.

### Verify saved predictions against the archived models

After a detection run, use:

```bash
python -m scripts.replay_explanations
```

This checks that each stored feature vector matches its fixed invoice versions and that the archived model reproduces the saved score, alert result and decision-tree path. It supports the explanation fidelity requirement in the proposal.

## 11. Files in this project

| Path | Purpose |
|---|---|
| `app.py` | Streamlit pages and button actions |
| `docker-compose.yml` | PostgreSQL container, local port and data volume |
| `.env.example` | Template for database credentials |
| `requirements.txt` | Python package versions |
| `sql/schema.sql` | Tables, keys, foreign keys, checks, indexes and triggers |
| `sql/inspect.sql` | Example SQL for directly checking project data |
| `traceledger/db.py` | Database connections and revision handling |
| `traceledger/imports.py` | Validate CSV and import rows without duplicate file uploads |
| `traceledger/invoices.py` | List invoices and create corrected versions |
| `traceledger/features.py` | Normalization, similarity, rule baselines and tree paths |
| `traceledger/modeling.py` | Read model artifact and register saved model version |
| `traceledger/detection.py` | SQL candidate selection, predictions and detection history |
| `traceledger/review.py` | Preview logic, decisions, locks and atomic approval |
| `traceledger/reports.py` | Current SQL totals and historical report snapshots |
| `scripts/init_db.py` | Database initialization command |
| `scripts/make_sample_data.py` | Fictional invoices and separate truth labels |
| `scripts/train_model.py` | Train, validate and compare model to baselines |
| `scripts/replay_explanations.py` | Recheck saved prediction scores and paths against archived models |
| `tests/` | Unit and optional PostgreSQL integration tests |
| `docs/ER_DIAGRAM.md` | Database entity relationship diagram |
| `docs/PROJECT_BLUEPRINT.md` | Design explanation and data dictionary |
| `docs/DEMO_SCRIPT.md` | Walkthrough and acceptance evidence |
| `docs/PROPOSAL_ALIGNMENT.md` | Requirement-to-code checklist with unfinished work identified |

## 12. Troubleshooting

**Docker command not working:** Open Docker Desktop and verify `docker compose version`. If the engine is not running, start it and repeat `docker compose up -d`.

**Connection refused on port 5433:** Run `docker compose ps` and `docker compose logs db`. Ensure the PostgreSQL container is healthy. Verify `.env` exists.

**`ModuleNotFoundError`:** Activate `.venv` and run `python -m pip install -r requirements.txt` again. Do not run the app under a different Python interpreter.

**No flagged invoices:** Run the training and sample generator commands, import the correct invoice CSV, and run detection. Confirm sample imports were successful.

**No new invoices after repeat upload:** This is intentional. Identical file bytes have the same SHA-256 hash and will not be imported twice.

**A corrected invoice no longer appears in review:** The old prediction remains historically preserved, but it does not refer to the current invoice version. Run detection again.

**Reset the database:** `docker compose down` stops and removes containers while keeping data. `docker compose down -v` also removes the persistent database volume and **deletes the project database**. Only use `-v` when deliberately starting over.

## 13. Prototype vs. final scope

Implemented for the prototype: local CSV import, invalid row tracking, duplicate upload prevention, PostgreSQL relational history, candidate SQL, exact and fuzzy rules, decision tree model, recorded paths, review choices, impact previews, transaction revision checks, active exclusion uniqueness, preserved report snapshots, correction versions, prior prediction inspection, one-seed synthetic evaluation, and preliminary tests.

Not yet complete relative to the full proposal: five repeated test seeds, automated generation of 1%/5%/10% stress datasets with production-scale evaluation, manual verification of 100 pair labels, 1,000/5,000/10,000 invoice performance runs, formal database-normalization write-up, full T1–T11 test matrix, report filters, and a polished final research report. The instructor's prototype rubric should determine which of those must be moved into the submission.

## 14. Prototype submission material

- `docs/USER_STORIES.md` contains the prioritized product backlog and acceptance criteria, suitable for Trello cards.
- `docs/PROTOTYPE_EVIDENCE.md` identifies technical uncertainties, experiments, the QA record and evidence checklist.
- `.github/workflows/ci.yml` trains a fresh model and runs unit and integration tests against a dedicated PostgreSQL service on GitHub Actions. It does not deploy the application. Its first remote execution must be verified in your repository.

Keep the repository private unless course rules require otherwise. Do not commit `.env`, personal data or credentials. Generated model artifacts are ignored by Git, so train the model after a fresh clone. Record actual results and mark stories Done only after verifying the acceptance criteria.
