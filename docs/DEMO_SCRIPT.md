# Prototype demonstration checklist

## Preparation

```bash
source .venv/bin/activate
docker compose up -d
python -m scripts.init_db
python -m scripts.train_model
python -m scripts.make_sample_data
python -m streamlit run app.py
```

For the precise CAD 2,500 -> CAD 1,250 acceptance scenario, first import `data/acceptance_example.csv` into an empty database and run detection. After that, you may import `data/sample_invoices.csv` for a larger demonstration. If you import the larger file first, the grand totals will contain additional invoices. If you want to demonstrate import live, use a freshly generated file with different bytes and a new seed.

## Demonstration, approximately 6 to 8 minutes

1. **Problem (45 seconds).** Duplicate supplier invoices can have changed punctuation, dates or typing errors. Similar genuine recurring invoices can also be mistaken for duplicates.
2. **Architecture (45 seconds).** Show `docs/PROJECT_BLUEPRINT.md`: Streamlit -> Python services -> PostgreSQL; saved decision-tree file used by detection.
3. **Database design (60 seconds).** Show the ER diagram and three important ideas: invoice versions, predictions referencing fixed versions, and separate active exclusions.
4. **Import (45 seconds).** Show one import batch and the source rows. Explain validation and file hashing. Re-import an identical CSV and observe that nothing new is added.
5. **Detection (60 seconds).** Run a detection and point out the candidate count, model score, exact rule, fuzzy rule and saved decision path.
6. **Review (90 seconds).** Open a potential duplicate. Read the two source references and model path. Choose which invoice to retain and display the impact preview before approval.
7. **Transaction (60 seconds).** Approve. Show the revised current monthly and supplier totals and the before/after snapshots.
8. **History (60 seconds).** Correct a retained invoice, create a fresh detection run and reopen the earlier snapshot. Explain why historical values remain unchanged.
9. **Evaluation (45 seconds).** Show precision/recall/F1 for the exact, fuzzy and tree methods. Identify the synthetic-data limitation and the remaining five-seed tests.

## Your proposal's acceptance example

- A: INV-1048, September 10, 2026, CAD 1,250.00
- B: INV104B, September 11, 2026, CAD 1,250.00
- Supplier: ABC Supplies
- Expected preview when excluding B: total decreases from CAD 2,500.00 to CAD 1,250.00 if the two invoices are the only included invoices.
- After approval, the pre-approval snapshot should still show CAD 2,500.00.

This acceptance example is also represented by the `CSV` constant in `tests/test_workflow_db.py`.

## Evidence to capture for submission

- Docker container running and PostgreSQL tables created
- ER diagram and data dictionary
- Import interface showing source rows and a rejected-row example
- Candidate count and review queue
- Pair comparison with actual model decision path
- Monthly and supplier total before/after preview
- Saved reviewer decision and active exclusion
- Original and updated report snapshots
- Unit and integration test output (do not claim integration success unless you ran it)
- Model evaluation table with sample sizes, seed and clearly stated limitations

## Five-day prototype work plan

| Day | Tasks | Evidence |
|---|---|---|
| 1 | Install dependencies, start Docker, initialize tables, inspect schema | Running database and ER diagram |
| 2 | Generate CSV, train model, import data, run detection | Example import and flagged pairs |
| 3 | Work through review choices, report preview, transaction, snapshots | Before/after walkthrough |
| 4 | Test malformed data, repeat upload, corrections, stale preview, rollback | Recorded test results and fixes |
| 5 | Practice demonstration, collect screenshots, write what works and what remains | Submission package and honest limitation list |
