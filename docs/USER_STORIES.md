# TraceLedger product backlog

COMP 8800 Major Project 1 — prototype milestone

Priority: P0 = prototype critical; P1 = useful at prototype / complete later; P2 = final research milestone. Status is an initial assessment of the supplied code, not proof of acceptance. Move a card to Done only after its criteria pass on the submission environment. The test IDs refer to proposal section 4.7.

| ID | User story or technical specification | Acceptance criteria | Priority | Initial status | Proposal tests |
|---|---|---|---|---|---|
| US-01 | As an invoice reviewer, I want to upload a CSV so I can load invoice records. | Valid rows create invoice and version rows; original row, batch and hash are saved; repeat identical upload adds zero invoices. | P0 | Coded; verify DB | T1 |
| US-02 | As a reviewer, I want validation errors so incorrect rows cannot affect reports. | Missing supplier, invalid date and nonpositive amount are rejected from invoice tables; invalid source rows and errors remain traceable. | P0 | Coded; verify DB | T1 |
| US-03 | As a developer, I want indexed candidate selection so detection avoids comparing every pair. | Same supplier and either date difference at most 30 days or identical normalized number; no self-pairs or repeated ordered version pair within a run. | P0 | Coded; expand tests | T2, T9 |
| US-04 | As a reviewer, I want exact and fuzzy rules and a trained tree so I can find likely near-duplicates. | Three methods share comparison features; synthetic held-out evaluation is reproducible; no hidden label is used as a feature; no automatic exclusion. | P0 | Demo model trained; verify locally | T3 |
| US-05 | As a reviewer, I want actual model conditions and original records so I can understand an alert. | Stored pair references two fixed versions, the run/model hash, features, score and tree path; replay reproduces the prediction. | P0 | Coded; replay pending locally | T4 |
| US-06 | As a reviewer, I want an impact preview so I can assess an exclusion before approving it. | Preview is read-only; monthly and supplier totals reflect removal of the selected amount; Appendix B total changes 2500.00 to 1250.00. | P0 | Coded; verify DB | T5 |
| US-07 | As a reviewer, I want to confirm, keep both or defer so I control report inclusion. | Confirm records reviewer, time, decision, retained/excluded IDs; keep both or defer creates no exclusion; source records remain. | P0 | Coded; verify DB | T5, T11 |
| US-08 | As a reviewer, I want protection against overlapping alerts so the same amount cannot be subtracted twice. | One active exclusion per invoice; excluded invoice cannot be retained; repeated approval cannot subtract twice. | P0 | Coded; expanded tests pending | T6 |
| US-09 | As a reviewer, I want stale previews rejected and failed approvals rolled back so totals remain consistent. | Approval checks locked revision; changes after preview cause rejection; injected failure leaves no partial decision, exclusion or snapshots. | P0 | Integration tests supplied; run locally | T8 |
| US-10 | As an auditor, I want saved before/after reports so earlier totals remain available. | Snapshot retains version membership, inclusion state and totals; reopening after a correction reproduces the earlier amount. | P0 | Coded; verify DB | T7, T11 |
| US-11 | As a reviewer, I want to correct invoice fields without overwriting original evidence. | Correction creates a new version, increases revision and preserves the earlier version; a new detection run uses current versions. | P1 | Coded; verify DB | T7 |
| US-12 | As a developer, I want relational constraints and parameterized queries so invalid links and SQL-like input are handled safely. | Invalid foreign keys and self-pairs rejected; monetary columns use NUMERIC; invoice text treated as data. | P1 | Coded; expanded tests pending | T9 |
| US-13 | As a researcher, I want fair experiments so the tree is compared against tuned baselines. | Split families before pairing; tune only on validation; five recorded seeds; measure candidate recall and full pair-level precision, recall and F1; report errors honestly. | P2 | One-seed constructed-pair demonstration only | T2, T3 |
| US-14 | As a developer, I want repeatable scale tests so I can assess query performance. | Run 1k, 5k, 10k workloads five times; record machine, median/slowest times, candidate counts; compare to 60 s detection / 2 s preview targets. | P2 | Pending | T10 |
| US-15 | As an instructor, I want reproducible installation and automated testing so I can assess the prototype. | Fresh setup works; Git repository has source and README; CI runs Python and PostgreSQL tests; evidence records actual outcomes. | P0 | Workflow supplied; remote run pending | T11 |
| US-16 | As a researcher, I want realistic synthetic data so results are not driven by easy examples. | About 10k records, ~100 suppliers, 1/5/10% duplicate stress sets, recurring bills, combined errors, saved family splits; manually verify 100 labeled pairs. | P2 | Small demo generator only | T2, T3 |

## Board setup

Create lists: Product Backlog, Prototype To Do, In Progress, Testing, Done. Add a card for each story. Put P0 cards in Prototype To Do and P2 cards in Product Backlog. Use labels P0/P1/P2 and add acceptance criteria as checklists. Link commits, test results or screenshots to cards; do not mark them Done just because code exists.

## Definition of done

Code reviewed and understood, acceptance criteria verified, relevant automated tests pass, evidence recorded, documentation updated and changes committed. Record any remaining limitations in the prototype summary.
