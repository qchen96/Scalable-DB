# CS673 Project 3: IoT Telemetry DB with Google Bigtable

Due **Tue, Dec 8, 2026**. Assignment: [CS673-72037-Fa2026-Project-3.pdf](CS673-72037-Fa2026-Project-3.pdf)

Everything runs locally against the **Bigtable emulator**. No cloud account or cost is involved.

---

## Core concepts

### Bigtable's data model
A sparse, sorted, 3D map:

```
(Row Key, ColumnFamily:Qualifier, Timestamp) -> Value
```

There are no SQL queries, JOINs, or secondary indexes. The one fast operation is reading rows by key, or by a
**range or prefix of keys**, because rows are stored sorted by row key. Design the key around your queries.

### Row key: `region#meter_id#reverse_timestamp`
- Bigtable splits the sorted key space into **tablets** spread across nodes.
- Timestamp-first keys send every new write to the end of the table, so one node takes all the traffic.
  That is **hot-spotting**.
- Putting `region#meter_id` first spreads writes across the key space.
- `reverse_timestamp = 9_999_999_999 - timestamp` makes the newest reading sort first, so
  "latest N readings" means reading the first N rows, with no sorting needed.

### Column families and garbage collection
- `metrics`: `kwh`, `voltage`, `amperage` (read often).
- `diagnostics`: `status`, `error_code` (health and anomalies).
- Families are stored together, so a query can read only the family it needs (column family projection).
- GC rules: `MaxVersionsGCRule(1)` keeps only the latest version of each cell. `max_age` expires old data.
- **Sparse columns:** an empty cell costs nothing. About 98% of rows have no `error_code`, so that cell isn't written.

### Batching
`mutate_rows()` sends thousands of rows per request instead of one request per row, which is far faster.
Measure single-row writes against batched writes.

### Querying tools
| Tool | Purpose | Queries |
|---|---|---|
| `RowRange` / `RowSet` | Read keys between a start and end key; several ranges in one call | Q1, Q9, Q10 |
| Prefix scan | All keys starting with e.g. `US-EAST#` | Q2, Q3, Q7 |
| `FamilyNameRegexFilter` | Return only one column family | Q1, Q3, Q8 |
| `ColumnQualifierRegexFilter`, `ValueRegexFilter` | Match column names or values **on the server** | Q2, Q6 |
| `RowFilterChain` / `ConditionFilter` | AND filters together, or "if a row matches X, return the whole row" | Q2 |

**Server-side filtering is graded**, not client-side filtering. Watch out: `ValueRegexFilter` returns only the
matching *cell*. Use a `ConditionFilter` when you need the rest of the row too.

### Simulated secondary index (Query 4)
A second table keyed by the field you search on, for example
`CRITICAL#US-EAST#<reverse_ts>#MTR-0042`. A full-table scan becomes a prefix scan,
at the cost of extra storage and writing every event twice.

---

## Stages and deliverables

### Stage 1: Environment setup
Install the tools:

```bash
brew install --cask google-cloud-sdk
```

```bash
gcloud components install beta bigtable cbt
```

Start the emulator and leave this terminal running:

```bash
gcloud beta emulators bigtable start --host-port=localhost:8086
```

In a second terminal, point clients at the emulator and set up Python:

```bash
export BIGTABLE_EMULATOR_HOST=localhost:8086
```

```bash
python3 -m venv .venv && source .venv/bin/activate && pip install google-cloud-bigtable pandas numpy jupyter
```

Configure `cbt`. The names must match the Python scripts:

```bash
printf "project = scalable-db-course\ninstance = smart-grid-emulator\n" > ~/.cbtrc
```

Check the connection. Before ingesting it prints nothing; after ingesting it prints `grid_telemetry`:

```bash
cbt ls
```

Deliverable: a `setup.sh` or `README` that does all of this with zero manual configuration.

**Done.** One command runs all of the above and verifies it:

```bash
./setup.sh
```

Then, in each new terminal, run this to activate the venv and set the emulator host:

```bash
source env.sh
```

| File | Purpose |
|---|---|
| `setup.sh` | Installs anything missing, starts the emulator, creates `.venv`, writes `~/.cbtrc`, verifies the connection |
| `env.sh` | Per-terminal environment (venv + `BIGTABLE_EMULATOR_HOST`) |
| `config.py` | Single source for the project, instance and table IDs; every script imports it |
| `verify_connection.py` | Creates a test table, writes and reads a row, deletes the table |
| `requirements.txt` | Python packages |

The emulator keeps data **in memory only**. If it stops (or the Mac restarts), run `./setup.sh` again and re-run the ingest.

Useful `cbt` commands once the data is loaded:

```bash
cbt ls grid_telemetry
```

```bash
cbt count grid_telemetry
```

```bash
cbt read grid_telemetry prefix=US-EAST#MTR-0100 count=5
```

| Error | Fix |
|---|---|
| `command not found: cbt` | `gcloud components install cbt` |
| Credentials or permission errors | `export BIGTABLE_EMULATOR_HOST=localhost:8086` in that terminal |
| `connection refused` | Start the emulator |
| `cbt ls` empty after ingest | Make project and instance in `~/.cbtrc` match the scripts |

### Stage 2: Schema design ADR (30% of the grade)
- Access patterns (the queries).
- Row key anatomy, with a diagram.
- Rejected keys and why they hot-spot or are slow:
  - timestamp first;
  - `meter_id#timestamp`;
  - region only.
- Column families and GC rules.
- Timestamp collisions: 176 readings in the same second get overwritten.
  Fix it by appending a sequence number or milliseconds to the key.

### Stage 3: Data generation and ingestion (20%)
1. `generate_data.py`: the generator from PDF pp. 4–5 (seed=42, 500,000 rows).
2. `ingest_bigtable.py`: the ingest script from PDF pp. 6–8, which uses `mutate_rows` batches.
3. **Add** a single-row write benchmark (`row.commit()` on about 5,000 rows) and log rows/sec for single vs. batched writes.

### Stage 4: Queries and benchmarks (25%)
- `solutions_bigtable.py` or a notebook with Queries 1–10, checked against the expected answers in the PDF.
- Q1 check: **79 readings | 42.6651 kWh | 239.51 V**.
- Build the index table for Q4. Time full scans against prefix scans.

### Stage 5: Presentation (25%)
- Live demo: a `cbt read ... prefix=...` or script lookup that returns in under a second.
- Scaling discussion: tablet splitting, compaction, read/write amplification.
- Cost estimate for 10 billion rows: estimate bytes per row, multiply by 10 billion,
  then use the Bigtable pricing calculator for node count and monthly cost.

---

## Gotchas in the PDF
- **Project IDs don't match.** Ingest uses `scalable-db-course`, but solutions uses `cs673_scalable-db-course`.
  Use the same one everywhere, or the query script finds no table.
- **`ERR_SURGE_258` is stored as `ERR_SURGE_25`.** The `<U12` dtype holds only 12 characters. Match either value in Q6.
- **A.1 says "~5.2 days", but the code generates 7 days.** The expected answers come from the code.
- **The `__main__` block on p. 11 is missing underscores.** Write it as `if __name__ == "__main__":`.

## Dataset

The full dataset (`smart_grid_telemetry.csv`, 500,000 rows, ~30 MB) is too large to preview on GitHub, so it is not committed.
`smart_grid_telemetry_sample.csv` holds the first 1,000 rows. Recreate the full file exactly (fixed seed 42) with:

```bash
python generate_data.py
```
