# ADR-001: Schema design for `grid_telemetry`

CS673 Project 3, Stage 2
- **Data:** 1,000 smart meters, 4 regions, 500,000 readings (seed 42) → 499,824 rows

## Context

Bigtable stores rows **sorted by row key** and has no SQL, joins or secondary indexes. The only fast reads are a single key, a key range or a key prefix. The schema is therefore designed from the queries:

| Access pattern | Queries | Served by |
|---|---|---|
| Latest N readings for one meter | Q5 | Prefix `region#meter#`, newest first, `limit=5` |
| One meter over a time window | Q1, Q9 | Bounded `RowRange` on reverse timestamps |
| Everything in one region | Q2, Q3, Q7 | Prefix scan `region#` + server-side filters |
| Anomalies fleet-wide by status | Q4 | Secondary index table |

## Decision 1: Row key `region#meter_id#reverse_timestamp`

![Row key anatomy: US-EAST# (region), MTR-0042# (meter ID), 8205990399 (reverse timestamp)](diagrams/row_key.png)

- **Region first:** writes are spread over four parts of the key space; a region is one prefix scan.
- **Meter second:** one meter's readings are contiguous, so a meter or time window is one range read.
- **Reverse timestamp last** (`9,999,999,999 − ts`, fixed 10 digits): the newest reading sorts first, so
  "latest 5" is the first 5 rows (Q5: 0.004 s). `ts ≥ T` becomes `reverse_ts ≤ 9,999,999,999 − T`.

![Sorted key space with real keys, showing the slice each query reads](diagrams/key_space.png)

### Rejected keys

| Key | Problem |
|---|---|
| `timestamp#meter_id` | Every new write goes to the end of the key space: one tablet, one node, a **hot-spot**. Adding nodes doesn't help. |
| `meter_id#timestamp` | No hot-spot, but the newest reading is last, so "latest N" reads the whole history. No region prefix. |
| `region#timestamp` | Only 4 prefixes, each appending at its end: **4 hot-spots**. |

![Timestamp-first key sends all writes to one tablet; region-first key spreads writes over all tablets](diagrams/hotspot.png)

## Decision 2: Column families and GC

![grid_telemetry table: metrics family (kwh, voltage, amperage), diagnostics family (status, error_code)](diagrams/table.png)

- **`metrics`** (`kwh`, `voltage`, `amperage`): numbers read by analytics.
  **`diagnostics`** (`status`, `error_code`): device health. Families are stored separately, so a query
  reads only the one it needs.
- **GC: `MaxVersionsGCRule(1)`** keeps the latest version only. In production, add a 30-day max age
  (`GCRuleUnion` with `MaxAgeGCRule`).
- **Sparse column:** `error_code` is written only when present (9,913 of 499,824 rows, 1.98%); a missing
  cell takes no storage.

## Decision 3: Secondary index for fleet-wide anomalies

Status is not in the main key, so "all CRITICAL events" would need a full scan. The table
`grid_telemetry_status_idx` uses the key `status#region#reverse_ts#meter_id` and points back to the main row.

![Index key CRITICAL#US-EAST#8205905853#MTR-0964 points to main row US-EAST#MTR-0964#8205905853](diagrams/index.png)

Q4: full scan about 15–23 s vs. 8 prefix scans about 0.24 s (roughly 60–90× faster), with identical counts.
Cost: about 2% extra rows, and every anomaly is written twice.

## Consequences

- Meter and time-window reads take milliseconds; writes spread across tablets.
- Queries not by region or meter need a full scan or an index table.
- **Timestamp collisions:** two readings from one meter in the same second share a key, so 176 were
  overwritten. If no overwrites are allowed, append a sequence number (`…#reverse_ts#seq`) or use
  millisecond timestamps.
