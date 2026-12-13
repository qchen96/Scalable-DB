# Reference: cbt commands and Python client methods

Run `source env.sh` first, so both cbt and Python talk to the local emulator
(`BIGTABLE_EMULATOR_HOST=localhost:8086`).

cbt reads the project and instance from `~/.cbtrc`, which `setup.sh` writes:

```
project = scalable-db-course
instance = smart-grid-emulator
```

---

## Table 1: cbt commands

**Used in this project:**

| Command | What it does | Example | Python client equivalent |
|---|---|---|---|
| `cbt ls` | List all tables | `cbt ls` | `instance.list_tables()` |
| `cbt ls <table>` | List a table's column families and GC rules | `cbt ls grid_telemetry` (shows `versions() > 1`) | `table.list_column_families()` |
| `cbt count <table>` | Count the rows in a table (full scan) | `cbt count grid_telemetry` → 499,824 | `read_rows` + count in code |
| `cbt read <table> prefix=…` | Read all rows whose key starts with a prefix | `cbt read grid_telemetry prefix=US-EAST#MTR-0100# count=5` | `read_rows(row_set=…, limit=5)` |
| `cbt read <table> start=… end=…` | Read a key range (`end` is **exclusive**) | `cbt read grid_telemetry start=US-WEST#MTR-0500#8206184800 end=US-WEST#MTR-0500#8206206400` | `RowSet` + `RowRange` |
| `cbt lookup <table> <row-key>` | Read exactly one row | `cbt lookup grid_telemetry US-EAST#MTR-0100#8205904079` | `table.read_row(key)` |

**Options for `cbt read`:**

| Option | What it does | Python client equivalent |
|---|---|---|
| `prefix=<p>` | Rows whose key starts with `p` | `RowRange` built from the prefix (`prefix_range()`) |
| `start=<k>` / `end=<k>` | Key range; start inclusive, end exclusive | `RowRange(start_key, end_key)` |
| `count=<n>` | Stop after n rows | `read_rows(limit=n)` |
| `columns=<family>:<qualifier>,…` | Return only these columns | `FamilyNameRegexFilter` + `ColumnQualifierRegexFilter` |
| `cells-per-column=<n>` | Only the newest n versions of each cell | `CellsColumnLimitFilter(n)` |
| `keys-only=true` | Print only row keys | `StripValueTransformerFilter(True)` |
| `regex=<re>` | Rows whose key matches a regex (full scan unless combined with a range) | `RowKeyRegexFilter` |
| `reversed=true` | Read rows in reverse key order | No equivalent in this Python client (and not needed: the reverse timestamp already puts newest first) |

**Admin and write commands.** These aren't used in the demo; the Python scripts do this
work instead.

| Command | What it does | Python client equivalent |
|---|---|---|
| `cbt createtable <table> families=metrics:maxversions=1,diagnostics:maxversions=1` | Create a table with its families and GC rules | `table.create(column_families={…})` |
| `cbt createfamily <table> <family>` | Add a column family | `table.column_family(…).create()` |
| `cbt setgcpolicy <table> <family> maxversions=1` | Set a family's GC rule | `MaxVersionsGCRule(1)` |
| `cbt set <table> <row-key> metrics:kwh=0.37` | Write one cell | `direct_row` + `set_cell` + `commit()` |
| `cbt import <table> <csv-file> …` | Bulk-load rows from a CSV file | `mutate_rows(rows)` |
| `cbt deleterow <table> <row-key>` | Delete one row | `row.delete()` + `commit()` |
| `cbt deleteallrows <table>` | Empty a table, keeping its families | `table.truncate()` |
| `cbt deletetable <table>` | Drop a table ⚠ data is gone | `table.delete()` |

**What cbt cannot do** (this is why the queries are written in Python):
- filter on cell values (`status == CRITICAL`, `amperage > 45`);
- if/then filters (`ConditionalRowFilter`);
- several key ranges in one request (multi-range `RowSet`, as in Q10);
- count, sum, average or rank.

---

## Table 2: Python client methods (google-cloud-bigtable)

**Connect**

| Method | What it does | Where it's used |
|---|---|---|
| `bigtable.Client(project=…, admin=True)` | Create the client. `admin=True` allows creating and deleting tables | All scripts |
| `client.instance(INSTANCE_ID)` | Handle to the instance (smart-grid-emulator) | All scripts |
| `instance.table(TABLE_ID)` | Handle to a table (grid_telemetry) | All scripts |

**Manage tables (admin)**

| Method | What it does | Where it's used |
|---|---|---|
| `instance.list_tables()` | List tables | verify_connection.py, ingest_bigtable.py |
| `table.exists()` | Check whether the table exists | ingest_bigtable.py, single_row_writes.py, verify_connection.py, build_status_index |
| `table.create(column_families={…})` | Create the table with families and GC rules | ingest_bigtable.py, single_row_writes.py, verify_connection.py, build_status_index |
| `table.delete()` | Drop the table | single_row_writes.py, verify_connection.py, build_status_index |
| `column_family.MaxVersionsGCRule(1)` | GC rule: keep only the newest version of each cell | Table creation |

**Write**

| Method | What it does | Where it's used |
|---|---|---|
| `table.direct_row(row_key)` | Start building a row. Nothing is sent yet | ingest_bigtable.py, single_row_writes.py |
| `row.set_cell(family, qualifier, value)` | Add one cell to the row | Same |
| `row.commit()` | Send **one** row: one round trip | single_row_writes.py (Test 1) |
| `table.mutate_rows(rows)` | Send **many** rows in one request (≤ 100,000 mutations) | ingest_bigtable.py (batches of 5,000), single_row_writes.py (Test 2), build_status_index |

**Read**

| Method | What it does | Where it's used |
|---|---|---|
| `table.read_row(key)` | Read one row by its full key | verify_connection.py |
| `table.read_rows(row_set=…, filter_=…, limit=…)` | Stream rows for key ranges, with server-side filters. **The main read method** | All 10 queries |
| `row_set.RowSet()` | A set of keys and ranges to read in one request | Q1, Q2, Q3, Q4, Q5, Q7, Q9, Q10 |
| `row_set.RowRange(start_key, end_key, …)` | One key range (inclusive/exclusive ends can be set) | Q1, Q9, `prefix_range()` |
| `rs.add_row_range(range)` | Add a range to the RowSet. Q10 adds three | Same |

**Filters** (`from google.cloud.bigtable import row_filters`; all run on the server)

| Filter | What it does | Where it's used |
|---|---|---|
| `RowFilterChain(filters=[…])` | Apply several filters in sequence (AND) | Most queries |
| `ConditionalRowFilter(base_filter, true_filter)` | If a row matches `base_filter`, return `true_filter`'s cells | Q2, Q6, Q7 |
| `FamilyNameRegexFilter(b"metrics")` | Only cells from this column family | Most queries |
| `ColumnQualifierRegexFilter(b"^kwh$")` | Only these qualifiers (regex) | Q2, Q3, Q4, Q6, Q7, Q9, Q10 |
| `ColumnRangeFilter(family, start_column, end_column)` | A sorted range of qualifiers (`amperage`…`kwh`) | Q8 |
| `ValueRegexFilter(b"^CRITICAL$")` | Match on cell values (bytes regex) | Q2, Q4, Q7 |
| `CellsColumnLimitFilter(1)` | Newest version only (GC is lazy) | Almost every query |
| `CellsRowLimitFilter(1)` | Only the first cell of each row | Q4, Q6 (key-only counts) |
| `StripValueTransformerFilter(True)` | Return keys and cells but empty values | Q4, Q6 (key-only counts) |

**Reading a returned row**

| Expression | What it gives |
|---|---|
| `row.row_key` | The row key (bytes) → `.decode("utf-8")` |
| `row.cells["metrics"][b"kwh"][0].value` | The newest value of `metrics:kwh` (bytes) |
| `row.cells[family][qualifier][0].timestamp` | That cell's write timestamp (used by Q6 to detect stale cells) |
