# TraceLedger preliminary ER diagram

The following diagram uses the same entities as the submitted proposal's Appendix A, expanded to include primary keys and key foreign-key relationships.

```mermaid
erDiagram
    SUPPLIERS ||--o{ INVOICES : supplies
    IMPORT_BATCHES ||--o{ IMPORT_ROWS : contains
    IMPORT_ROWS ||--o| INVOICES : creates
    INVOICES ||--|{ INVOICE_VERSIONS : versions
    MODEL_VERSIONS ||--o{ DETECTION_RUNS : used_by
    DETECTION_RUNS ||--o{ PREDICTIONS : produces
    INVOICE_VERSIONS ||--o{ PREDICTIONS : compared_as_A
    INVOICE_VERSIONS ||--o{ PREDICTIONS : compared_as_B
    PREDICTIONS ||--o{ REVIEW_DECISIONS : reviewed_in
    REVIEW_DECISIONS ||--o| ACTIVE_EXCLUSIONS : approves
    INVOICES ||--o| ACTIVE_EXCLUSIONS : excluded_invoice
    REPORT_SNAPSHOTS ||--o{ SNAPSHOT_ITEMS : captures
    INVOICE_VERSIONS ||--o{ SNAPSHOT_ITEMS : freezes

    SUPPLIERS {
      varchar supplier_id PK
      varchar supplier_name
    }
    IMPORT_BATCHES {
      bigint batch_id PK
      char file_hash UK
      timestamp uploaded_at
    }
    IMPORT_ROWS {
      bigint row_id PK
      bigint batch_id FK
      jsonb original_values
      text validation_error
    }
    INVOICES {
      bigint invoice_id PK
      varchar supplier_id FK
      bigint source_row_id FK
      int current_version
    }
    INVOICE_VERSIONS {
      bigint version_id PK
      bigint invoice_id FK
      int version_number
      date invoice_date
      numeric gross_amount
    }
    MODEL_VERSIONS {
      bigint model_id PK
      char file_hash UK
      jsonb settings
    }
    DETECTION_RUNS {
      bigint run_id PK
      bigint model_id FK
      bigint input_revision
    }
    PREDICTIONS {
      bigint prediction_id PK
      bigint run_id FK
      bigint version_a_id FK
      bigint version_b_id FK
      jsonb feature_values
      jsonb decision_path
    }
    REVIEW_DECISIONS {
      bigint decision_id PK
      bigint prediction_id FK
      text outcome
      bigint retained_invoice_id FK
      bigint excluded_invoice_id FK
    }
    ACTIVE_EXCLUSIONS {
      bigint excluded_invoice_id PK, FK
      bigint retained_invoice_id FK
      bigint decision_id FK
    }
    REPORT_SNAPSHOTS {
      bigint snapshot_id PK
      bigint data_revision
      numeric included_total
    }
    SNAPSHOT_ITEMS {
      bigint snapshot_id PK, FK
      bigint version_id PK, FK
      boolean is_included
      numeric amount
    }
```

`data_revision` is a one-row table used for concurrency control. It has no foreign-key relationship in this ER diagram. The actual physical schema is `sql/schema.sql`.
