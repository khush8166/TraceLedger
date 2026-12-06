# Prototype feasibility and evidence record

## Purpose

The prototype addresses the uncertainty that a trained classifier, fixed invoice versions and transactional financial reporting can be integrated into one local database application. This is a milestone, not the final experiment. No production data is used.

## Technical uncertainties

| ID | Uncertainty | Prototype experiment | Evidence to retain | Current result |
|---|---|---|---|---|
| U1 | Can near-duplicates be found without treating every recurring bill as a duplicate? | Train a small tree and compare with exact/fuzzy baselines; review a known typo pair and a legitimate recurring example. | evaluation.json, actual reviewed cases and errors | One-seed synthetic comparison supplied; local verification pending |
| U2 | Can a prediction be explained using its actual model and input versions? | Run detection, correct a source invoice, replay archived paths. | Prediction IDs, fixed version IDs, model hash, replay output | Code supplied; DB replay pending |
| U3 | Can financial impact be predicted exactly? | Import Appendix B pair; preview and approve one exclusion. | Before/after totals and snapshot IDs | Expected 2500.00 to 1250.00; verify locally |
| U4 | Can overlapping alerts and stale previews avoid double subtraction? | Test repeated approval, overlapping pairs, intervening correction. | Test output and database queries | Safeguards coded; expanded overlap testing pending |
| U5 | Can approval remain atomic if a write fails? | Inject failure using supplied integration test. | pytest output and no partial state | Integration verification pending |
| U6 | Can candidate selection scale to 10k records? | Inspect candidate query and index usage; measure workloads later. | EXPLAIN ANALYZE, timing table and candidate recall | Full performance experiment pending |

## QA record (complete after execution)

Use actual results only. Suggested status: PASS, FAIL, NOT RUN. Expected values below are not observed results.

| Test | Expected | Actual / evidence | Status |
|---|---|---|---|
| T1 | Valid import, invalid rows rejected, identical file imports once | | NOT RUN |
| T2 | Candidate date/number window and no duplicate/self-pairs | | NOT RUN |
| T3 | Held-out comparison and confusion counts | | NOT RUN |
| T4 | Saved explanation reproduced | | NOT RUN |
| T5 | Appendix B 2500.00 to 1250.00; only affected groups change | | NOT RUN |
| T6 | No repeated exclusion; retained record remains included | | NOT RUN |
| T7 | Old snapshot and evidence unchanged after correction | | NOT RUN |
| T8 | Failure rollback and stale-preview rejection | | NOT RUN |
| T9 | Foreign keys, self-pair check and safe SQL text | | NOT RUN |
| T10 | 1k/5k/10k timings, five measured runs each | | NOT RUN |
| T11 | Fresh setup, import, detect, preview, approve, restart, reopen | | NOT RUN |

## Submission checklist

- Source code ZIP or accessible repository and exact commit ID
- User stories and acceptance criteria (USER_STORIES.md and Trello board capture)
- Architecture and ER diagram (PROJECT_BLUEPRINT.md and ER_DIAGRAM.md)
- README with setup, data generation and test commands
- Screenshots: empty/healthy database, imported invoices, flagged pair and path, before/after impact, saved snapshot, test output, Trello board, CI run
- Actual local test outputs and CI result (if run); failures and remaining gaps documented
- Short feasibility summary: what was tested, observed, unresolved and planned next

Record date, macOS version, CPU, RAM, Python version, PostgreSQL version, commit hash and dataset seed. Do not report final performance or accuracy targets as achieved without measured evidence.
