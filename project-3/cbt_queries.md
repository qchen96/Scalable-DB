# cbt equivalents of the 10 queries

cbt can select rows by key (start / end / prefix / count) and choose columns, but it
**cannot filter on values or compute anything** (no count, sum, average or ranking).

- **Full equivalents:** the key-range queries (Q1, Q5, Q9, Q10) and the index lookups (Q4).
- **Raw data only:** for the value-filter and aggregation queries (Q2, Q3, Q6, Q7, Q8),
  cbt can fetch the data, but the filtering and maths still need the Python code.

Set up first:

```bash
source env.sh
```

Notes:

- cbt's `end=` is **exclusive**. A Python query with an inclusive end key therefore
  needs +1 on the last digit.
- The ✓ queries were run against the emulator, and their row counts match the
  expected answers.

Useful flags and tricks:

| Flag or trick | What it does |
|---|---|
| `keys-only=true` | Print only the row keys |
| `cells-per-column=1` | Latest version only (same as `CellsColumnLimitFilter(1)`) |
| `count=N` | Stop after N rows |
| `\| grep -c '^"'` | Count the rows returned (each row key is printed in quotes) |
| `2>/dev/null` | Hide the "-creds flag unset" message |

---

## Q1 ✓: Time-Bounded Meter Telemetry (Bounded RowSet Range Scan)

> **Project PDF prompt:** Retrieve all readings for AP-SOUTH#MTR-0042 during the final 24 hours (timestamp >= 1794009600, meaning reverse_timestamp <= 8205990399). Report the reading count, total kwh, and average voltage.

```bash
cbt read grid_telemetry start=AP-SOUTH#MTR-0042#0000000000 end=AP-SOUTH#MTR-0042#8205990400 columns=metrics:kwh,metrics:voltage
```

- Count: **79** rows.
- Total kWh and average voltage have to be computed by hand.

## Q2: Regional Critical Fault Audit (Prefix Scan + RowFilterChain)

> **Project PDF prompt:** Find all CRITICAL voltage sag events (status == "CRITICAL") in US-EAST. Report the event count, minimum voltage, and average fault voltage.

```bash
cbt read grid_telemetry prefix=US-EAST# columns=diagnostics:status,metrics:voltage
```

- Returns every US-EAST row (~126K).
- cbt has no `status == CRITICAL` filter (the Python code uses `ConditionalRowFilter` +
  `ValueRegexFilter`).

## Q3: Top Energy Consumers in Europe (Prefix + Column Family Projection)

> **Project PDF prompt:** Rank the Top 3 meters in EU-CENTRAL by cumulative kwh consumed across the 7-day window.

```bash
cbt read grid_telemetry prefix=EU-CENTRAL# columns=metrics:kwh
```

- Returns every EU-CENTRAL kWh value.
- The per-meter totals and the top-3 ranking need code.

## Q4 ✓: Fleet-Wide Anomaly Matrix (Full Scan vs. Secondary Index Table)

> **Project PDF prompt:** Count all CRITICAL and WARN events grouped by region, then compare full-table scan latency against a denormalized secondary index table (status#region#reverse_timestamp#meter_id).

```bash
cbt read grid_telemetry_status_idx prefix=CRITICAL#US-EAST# keys-only=true | grep -c '^"'
```

To get all 8 counts at once:

```bash
for s in CRITICAL WARN; do
  for r in AP-SOUTH EU-CENTRAL US-EAST US-WEST; do
    echo "$s $r $(cbt read grid_telemetry_status_idx prefix=$s#$r# keys-only=true 2>/dev/null | grep -c '^"')"
  done
done
```

Checked results:

| Region | CRITICAL | WARN |
|---|---|---|
| US-EAST | 1,250 | 1,301 |
| AP-SOUTH | 1,217 | 1,289 |

## Q5 ✓: Most Recent (N) Readings Lookup (Reverse-Timestamp Ordering + limit=5)

> **Project PDF prompt:** Fetch the 5 most recent telemetry readings for US-EAST#MTR-0100. Explain how reverse-timestamp Row Keys allow Bigtable to answer this query by reading only the first 5 keys in the tablet without sorting.

```bash
cbt read grid_telemetry prefix=US-EAST#MTR-0100# count=5
```

- A full equivalent: the reverse timestamp makes the first 5 keys the newest 5.

## Q6 ✓: Sparse Column Presence Scan (ColumnQualifierExactFilter)

> **Project PDF prompt:** Query the diagnostics:error_code qualifier across the entire table to count how many rows actually contain a populated error_code cell, broken down by error code value. (Note: In the starter generator, <U12 truncates ERR_SURGE_258 to ERR_SURGE_25; both represent the exact same 5,025 surge rows).

```bash
cbt read grid_telemetry columns=diagnostics:error_code keys-only=true | grep -c '^"'
```

- Returns **9,916** rows (about 13 s, full table scan).
- Python reports **9,913**. It skips the **3 stale error_code cells** left behind by
  key collisions by comparing cell timestamps, and cbt cannot do that check.
- The breakdown by error code needs code.

## Q7: High-Load Amperage Spike Detection (US-WEST Prefix + Client/Server Filtering)

> **Project PDF prompt:** Scan US-WEST to identify all readings where amperage > 45.0 Amps. Report the spike count, maximum amperage, and average kwh during those spikes.

```bash
cbt read grid_telemetry prefix=US-WEST# columns=metrics:amperage,metrics:kwh
```

- Returns every US-WEST row.
- The `amperage > 45` test, the max and the average need code.

## Q8: Regional Capacity & Load Aggregation (Full-Table Column Projection)

> **Project PDF prompt:** Compute the total reading count, total kwh, and average amperage across each of the 4 regions using column projection (kwh and amperage only).

```bash
cbt read grid_telemetry columns=metrics:amperage,metrics:kwh
```

- Returns the whole table (~500K rows).
- The per-region aggregation needs code.

## Q9 ✓: Mid-Week 6-Hour Window Slice (Exact Start/End RowRange)

> **Project PDF prompt:** Extract all readings for US-WEST#MTR-0500 during the 6-hour peak window on Day 4 (1793793600 <= timestamp < 1793815200, corresponding to 8206184800 <= reverse_timestamp <= 8206206399). Report the reading count, sum of kwh, and peak amperage.

```bash
cbt read grid_telemetry start=US-WEST#MTR-0500#8206184800 end=US-WEST#MTR-0500#8206206400 columns=metrics:kwh,metrics:amperage
```

- Count: **16** rows.
- The kWh sum and peak amperage have to be computed by hand.

## Q10 ✓: Multi-Meter Cross-Region Batch Scan (Multi-Prefix RowSet)

> **Project PDF prompt:** Execute a single read_rows() RPC call using a RowSet containing three non-contiguous row ranges for US-EAST#MTR-0001, AP-SOUTH#MTR-0002, and EU-CENTRAL#MTR-0003. Report each meter's reading count, total kwh, and average voltage.

```bash
cbt read grid_telemetry prefix=US-EAST#MTR-0001# columns=metrics:kwh,metrics:voltage
cbt read grid_telemetry prefix=AP-SOUTH#MTR-0002# columns=metrics:kwh,metrics:voltage
cbt read grid_telemetry prefix=EU-CENTRAL#MTR-0003# columns=metrics:kwh,metrics:voltage
```

- Counts: **489 / 480 / 518** rows.
- This takes **3 separate requests**. The Python version sends one `read_rows` call
  with a multi-range `RowSet`, which cbt cannot do.

---

## Summary: cbt vs. the Python client

| | cbt | Python client |
|---|---|---|
| Key ranges, prefixes, `count` | Yes | Yes |
| Choose columns | Yes (`columns=`) | Yes (family / qualifier / range filters) |
| Latest version only | Yes (`cells-per-column=1`) | Yes (`CellsColumnLimitFilter(1)`) |
| Filter on values (`== CRITICAL`, `> 45`) | No | Yes (`ValueRegexFilter`, `ConditionalRowFilter`) |
| Several ranges in one request | No | Yes (multi-range `RowSet`) |
| Count / sum / average / rank | No | Yes (in code) |

> cbt is for looking at the data: key ranges, prefixes and column selection. The Python
> client is needed for server-side value filters, multi-range RowSets in one call, and
> any aggregation.
