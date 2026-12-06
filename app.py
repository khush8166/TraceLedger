import json
from pathlib import Path

import pandas as pd
import streamlit as st

from traceledger.db import connect, init_schema
from traceledger.detection import detection_history, review_queue, run_detection
from traceledger.imports import import_csv
from traceledger.invoices import correct_invoice, list_invoices
from traceledger.modeling import SETTINGS_PATH
from traceledger.reports import create_snapshot, list_snapshots, overview, reports, snapshot_details
from traceledger.review import approve_exclusion, other_decision, preview_exclusion, review_history

st.set_page_config(page_title="TraceLedger", layout="wide")
st.title("TraceLedger")
st.caption("Duplicate invoice detection and report impact analysis | CAD | Local prototype")

try:
    init_schema()
    with connect() as _conn:
        _conn.execute("SELECT 1")
except Exception as exc:
    st.error("Could not connect to PostgreSQL. Start Docker and check the DATABASE_URL in .env.")
    st.code("docker compose up -d\npython -m scripts.init_db")
    st.exception(exc)
    st.stop()

page = st.sidebar.radio(
    "Navigation",
    ["Overview", "Import invoices", "Detect duplicates", "Review queue",
     "Reports and snapshots", "Invoice corrections", "Review history", "Detection history", "Model evaluation"]
)
st.sidebar.caption("Reviewer decisions never delete source invoices.")


def show_rows(rows):
    if rows:
        st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)
    else:
        st.info("No records found.")


if page == "Overview":
    st.subheader("Database overview")
    info = overview()
    cols = st.columns(4)
    cols[0].metric("Imported invoices", info["invoices"])
    cols[1].metric("Import batches", info["batches"])
    cols[2].metric("Active exclusions", info["exclusions"])
    cols[3].metric("Included amount (CAD)", f"${info['included_total']:,.2f}")
    st.caption(f"Database revision: {info['data_revision']} | Review decisions: {info['review_decisions']}")
    st.markdown("""
    **Suggested demonstration**

    1. For the exact proposal acceptance case, import `data/acceptance_example.csv` into a new database. To try more alerts, import `data/sample_invoices.csv`.
    2. Run detection using the saved decision tree.
    3. Open a flagged pair, inspect its original sources and decision path.
    4. Preview an exclusion, then approve or keep both invoices.
    5. Compare current reports and reopen an earlier snapshot.
    """)

elif page == "Import invoices":
    st.subheader("CSV import")
    st.write("Required columns: `source_record_id`, `supplier_id`, `supplier_name`, `invoice_number`, `invoice_date`, `gross_amount`.")
    st.caption("Dates must be YYYY-MM-DD. Amounts must be positive CAD values with at most two decimal places. Re-uploading an identical file is ignored.")
    uploaded = st.file_uploader("Choose invoice CSV", type="csv")
    if uploaded:
        st.caption(f"Selected file: {uploaded.name} ({uploaded.size:,} bytes)")
        if st.button("Import file", type="primary"):
            try:
                result = import_csv(uploaded.getvalue(), uploaded.name)
                if result["already_imported"]:
                    st.warning(f"File already imported as batch {result['batch_id']}.")
                else:
                    st.success(f"Batch {result['batch_id']}: {result['valid']} valid rows, {result['invalid']} invalid rows.")
                    if result["errors"]:
                        show_rows(result["errors"])
            except Exception as exc:
                st.error(str(exc))
    st.subheader("Current invoices")
    show_rows(list_invoices(100))

elif page == "Detect duplicates":
    st.subheader("Detection run")
    st.write("Candidates share a supplier and have dates within 30 days, or an identical normalized invoice number. The decision tree uses invoice-number similarity, amount difference and date difference.")
    if SETTINGS_PATH.exists():
        details = json.loads(SETTINGS_PATH.read_text(encoding="utf-8"))
        st.caption(f"Model depth: {details['selected_depth']} | Alert score threshold: {details['alert_threshold']} | Fuzzy threshold: {details['fuzzy_threshold']}")
    else:
        st.warning("The saved model is missing. In VS Code Terminal run: `python -m scripts.train_model`.")
    if st.button("Run duplicate detection", type="primary"):
        try:
            with st.spinner("Finding candidate pairs and saving model explanations..."):
                output = run_detection()
            st.success(f"Run {output['run_id']}: {output['candidates']} candidate pairs; {output['flagged']} flagged.")
        except Exception as exc:
            st.error(str(exc))

elif page == "Review queue":
    st.subheader("Review potential duplicates")
    rows = review_queue()
    if not rows:
        st.info("No unreviewed flagged pairs in the latest detection run. Import invoices and run detection first.")
    else:
        st.caption(f"{len(rows)} flagged pairs available for review")
        lookup = {int(row["prediction_id"]): row for row in rows}
        choice = st.selectbox("Select a flagged pair", list(lookup),
                              format_func=lambda key: (
                                  f"Alert {key} | {lookup[key]['number_a']} / {lookup[key]['number_b']} "
                                  f"| score {lookup[key]['model_score']:.2f}"))
        pair = lookup[choice]
        left, right = st.columns(2)
        for column, prefix, name in [(left, "a", "A"), (right, "b", "B")]:
            with column:
                st.markdown(f"#### Invoice {name}")
                st.write(f"**Invoice ID:** {pair[f'invoice_{prefix}_id']}")
                st.write(f"**Number:** {pair[f'number_{prefix}']}")
                st.write(f"**Date:** {pair[f'date_{prefix}']}")
                st.write(f"**Gross amount:** CAD ${pair[f'amount_{prefix}']:,.2f}")
                st.write(f"**Source record:** {pair[f'source_{prefix}']}")
                st.write(f"**CSV:** {pair[f'file_{prefix}']} — row {pair[f'row_{prefix}']}")
                st.write(f"**Fixed version ID:** {pair[f'version_{prefix}_id']}")
        st.write(f"**Supplier:** {pair['supplier_name']} ({pair['supplier_id']})")
        st.write(f"**Model score:** {pair['model_score']:.3f} (classification score, not a guaranteed probability)")
        st.write(f"**Exact rule:** {pair['exact_rule']} | **Fuzzy rule:** {pair['fuzzy_rule']}")
        st.markdown("#### Compared feature values")
        show_rows([pair["feature_values"]])
        st.markdown("#### Actual decision-tree path")
        for step in pair["decision_path"]:
            st.write(f"- {step['field']}: {step['actual']:.4f} {step['operator']} {step['threshold']:.4f}")
        st.caption("The rules above are extracted from the saved decision tree, not generated explanation text.")

        st.markdown("#### Choose which invoice to retain")
        kept_id = st.radio("Retain", [int(pair["invoice_a_id"]), int(pair["invoice_b_id"])],
                           format_func=lambda key: "Invoice A" if key == pair["invoice_a_id"] else "Invoice B",
                           horizontal=True)
        reviewer = st.text_input("Reviewer", value="Demo reviewer")
        note = st.text_input("Review note", value="Reviewed source records and invoice details")
        if st.button("Preview exclusion"):
            try:
                st.session_state["impact_preview"] = preview_exclusion(choice, kept_id)
            except Exception as exc:
                st.session_state.pop("impact_preview", None)
                st.error(str(exc))
        preview = st.session_state.get("impact_preview")
        if preview and preview["prediction_id"] == choice and preview["retained_id"] == kept_id:
            st.markdown("#### Impact preview")
            st.caption(f"Preview computed from database revision {preview['revision']}")
            show_rows([
                {"Report": f"Month {preview['month']}", "Before": preview["before_month"], "After": preview["after_month"]},
                {"Report": f"Supplier {preview['supplier']}", "Before": preview["before_supplier"], "After": preview["after_supplier"]},
                {"Report": "All included invoices", "Before": preview["before_all"], "After": preview["after_all"]}
            ])
            st.write(f"**Proposed reduction: CAD ${preview['reduction']:,.2f}**")
            if st.button("Approve and exclude selected invoice", type="primary"):
                try:
                    saved = approve_exclusion(preview, reviewer, note)
                    st.session_state.pop("impact_preview", None)
                    st.success(f"Decision {saved['decision_id']} saved. Before/after snapshots: {saved['before_snapshot']} and {saved['after_snapshot']}.")
                except Exception as exc:
                    st.error(str(exc))
        a, b = st.columns(2)
        with a:
            if st.button("Keep both invoices"):
                try:
                    result = other_decision(choice, "KEEP_BOTH", reviewer, note)
                    st.session_state.pop("impact_preview", None)
                    st.success(f"Saved decision {result}. Both invoices remain included.")
                except Exception as exc:
                    st.error(str(exc))
        with b:
            if st.button("Leave unresolved"):
                try:
                    result = other_decision(choice, "DEFER", reviewer, note)
                    st.session_state.pop("impact_preview", None)
                    st.success(f"Saved decision {result}. Alert remains in the review queue.")
                except Exception as exc:
                    st.error(str(exc))

elif page == "Reports and snapshots":
    st.subheader("Invoice reports")
    if st.button("Save snapshot of current reporting state"):
        try:
            saved = create_snapshot("Manual snapshot")
            st.success(f"Snapshot {saved} saved.")
        except Exception as exc:
            st.error(str(exc))
    snapshots = list_snapshots()
    options = [None] + [row["snapshot_id"] for row in snapshots]
    lookup = {row["snapshot_id"]: row for row in snapshots}
    selected = st.selectbox("Report version", options, format_func=lambda x:
                            "Current reports" if x is None else f"Snapshot {x} — {lookup[x]['title']} (revision {lookup[x]['data_revision']})")
    monthly, supplier = reports(selected)
    left, right = st.columns(2)
    with left:
        st.markdown("#### Gross totals by month")
        show_rows(monthly)
    with right:
        st.markdown("#### Gross totals by supplier")
        show_rows(supplier)
    if selected is not None:
        st.caption(f"Saved included total: CAD ${lookup[selected]['included_total']:,.2f}")
        with st.expander("Show the exact invoice versions saved in this snapshot"):
            show_rows(snapshot_details(selected))

elif page == "Invoice corrections":
    st.subheader("Create an invoice version")
    st.write("A correction creates a new invoice version rather than changing the previous record. The next detection run uses the new version.")
    items = list_invoices(300)
    if not items:
        st.info("Import invoices first.")
    else:
        choices = {row["invoice_id"]: row for row in items}
        selected_id = st.selectbox("Invoice", list(choices),
                                   format_func=lambda key: f"{key} — {choices[key]['invoice_number']} (v{choices[key]['version_number']})")
        record = choices[selected_id]
        number = st.text_input("Corrected invoice number", value=record["invoice_number"], key=f"number-{selected_id}")
        invoice_date = st.date_input("Corrected invoice date", value=record["invoice_date"], key=f"date-{selected_id}")
        amount = st.text_input("Corrected gross amount (CAD)", value=str(record["gross_amount"]),
                               key=f"amount-{selected_id}")
        note = st.text_input("Reason for correction", key=f"note-{selected_id}")
        if st.button("Save new version", type="primary"):
            try:
                version = correct_invoice(selected_id, number, invoice_date, amount, note)
                st.success(f"Invoice {selected_id} now points to version {version}. Older version stays available.")
            except Exception as exc:
                st.error(str(exc))

elif page == "Review history":
    st.subheader("Reviewer decision history")
    show_rows(review_history())
    st.caption("Decisions are append-only. Active exclusions are separate from original invoice records.")

elif page == "Detection history":
    st.subheader("Saved predictions and fixed evidence")
    stored = detection_history(200)
    if not stored:
        st.info("No predictions saved yet.")
    else:
        by_id = {row["prediction_id"]: row for row in stored}
        selected = st.selectbox("Saved prediction", list(by_id),
                                format_func=lambda key: (
                                    f"Prediction {key} | Run {by_id[key]['run_id']} | "
                                    f"{by_id[key]['number_a']} / {by_id[key]['number_b']}"))
        item = by_id[selected]
        st.write(f"**Model:** {item['model_name']} | **Model file SHA-256:** {item['file_hash']}")
        st.write(f"**Detection run:** {item['run_id']} | **Input revision:** {item['input_revision']}")
        st.write(f"**Compared:** invoice {item['invoice_a_id']} version {item['version_a']} and "
                 f"invoice {item['invoice_b_id']} version {item['version_b']}")
        st.write(f"**Saved score:** {item['model_score']:.3f} | **Flagged:** {item['is_flagged']}")
        st.markdown("#### Recorded comparison features")
        st.json(item["feature_values"])
        st.markdown("#### Recorded decision-tree path")
        st.json(item["decision_path"])
        st.caption("These records remain stored after an invoice is corrected or a later model is trained.")

elif page == "Model evaluation":
    st.subheader("Synthetic evaluation")
    if not SETTINGS_PATH.exists():
        st.warning("Train the model from Terminal: `python -m scripts.train_model`.")
    else:
        data = json.loads(SETTINGS_PATH.read_text(encoding="utf-8"))
        st.write(f"Training family split: {data['groups']['train']} / {data['groups']['validation']} / {data['groups']['test']}")
        st.write(f"Test examples: {data['test_pairs']} | Candidate recall: {data['candidate_recall']:.1%}")
        show_rows([{"method": method, **stats} for method, stats in data["methods"].items()])
        st.warning(data["limitations"])
