import csv
from datetime import date, timedelta
from pathlib import Path
import random

ROOT = Path(__file__).resolve().parents[1]


def generate(count=180, seed=42, output=None):
    rng = random.Random(seed)
    output = Path(output) if output else ROOT / "data" / "sample_invoices.csv"
    output.parent.mkdir(parents=True, exist_ok=True)
    rows = []
    truth = []
    for i in range(count):
        supplier = (i % 12) + 1
        number = f"INV-{10000 + i}"
        day = date(2026, 8, 1) + timedelta(days=rng.randrange(90))
        amount = f"{rng.randrange(75, 3500)}.00"
        original = {
            "source_record_id": f"SRC-{i+1:05d}", "supplier_id": f"SUP-{supplier:03d}",
            "supplier_name": f"Example Supplier {supplier}", "invoice_number": number,
            "invoice_date": day.isoformat(), "gross_amount": amount
        }
        rows.append(original)
        truth.append((original["source_record_id"], f"FAMILY-{i:05d}", "original"))
        if i % 12 == 0:
            duplicate = original.copy()
            duplicate["source_record_id"] = f"COPY-{i+1:05d}"
            duplicate["invoice_number"] = number.replace("-", "") if i % 24 == 0 else number[:-1] + "B"
            duplicate["invoice_date"] = (day + timedelta(days=1)).isoformat()
            rows.append(duplicate)
            truth.append((duplicate["source_record_id"], f"FAMILY-{i:05d}", "duplicate"))
        if i % 15 == 0:
            recurring = original.copy()
            recurring["source_record_id"] = f"RECUR-{i+1:05d}"
            recurring["invoice_date"] = (day + timedelta(days=29)).isoformat()
            rows.append(recurring)
            truth.append((recurring["source_record_id"], f"RECUR-{i:05d}", "legitimate recurring"))
    with output.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    truth_path = output.with_name("sample_truth_NOT_FOR_MODEL.csv")
    with truth_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["source_record_id", "original_bill_family", "case_type"])
        writer.writerows(truth)
    print(f"Wrote {len(rows)} rows to {output}")
    print(f"Truth labels for manual checks: {truth_path}")
    return output


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--count", type=int, default=180)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--output", default=None)
    args = parser.parse_args()
    generate(args.count, args.seed, args.output)
