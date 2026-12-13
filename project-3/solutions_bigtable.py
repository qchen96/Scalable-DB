# solutions_bigtable.py -- CS673 Project 3: analytical queries over grid_telemetry.
#
# This script serves as the code base key. It demonstrates idiomatic usage of
# RowSet, RowRange, RowFilterChain, ConditionFilter, and a denormalized secondary
# index table.
#
# Row key of the main table: region#meter_id#reverse_timestamp
#   where reverse_timestamp = 9_999_999_999 - timestamp (10 digits, fixed width)

import time                                  # wall-clock latency of each query
from collections import defaultdict          # per-meter / per-region accumulators
from google.cloud import bigtable            # Client -> Instance -> Table handles
# column_family: GC rules when creating the Q4 index table
# row_filters:   server-side filters (projection, regex, chains, conditions)
# row_set:       RowSet / RowRange to scan only selected key ranges
from google.cloud.bigtable import column_family, row_filters, row_set
import config  # shared IDs (same as ingest) + points the client at the emulator

MAX_TS = 9_999_999_999
INDEX_TABLE_ID = config.TABLE_ID + "_status_idx"   # secondary index for Query 4

client = bigtable.Client(project=config.PROJECT_ID, admin=True)
instance = client.instance(config.INSTANCE_ID)
table = instance.table(config.TABLE_ID)


def get_cell_val(row, family: str, qualifier: bytes) -> str:
    """Helper to extract the latest UTF-8 string value from a Bigtable PartialRowData."""
    return row.cells[family][qualifier][0].value.decode("utf-8")


def prefix_range(prefix: str) -> row_set.RowRange:
    """RowRange covering every key that starts with `prefix`.

    The end key is the prefix with its last byte incremented, e.g. "US-EAST#"
    -> "US-EAST$" ("$" is the byte right after "#"), exclusive.
    """
    start = prefix.encode("utf-8")
    end = start[:-1] + bytes([start[-1] + 1])
    return row_set.RowRange(start_key=start, end_key=end)


def qualifier_exact(name: bytes) -> row_filters.ColumnQualifierRegexFilter:
    """Exact-match qualifier filter (anchored regex; the Python client has no
    separate ColumnQualifierExactFilter)."""
    return row_filters.ColumnQualifierRegexFilter(b"^" + name + b"$")


# ---------------------------------------------------------------------------
# QUERY 1: Bounded RowSet Range Scan (AP-SOUTH#MTR-0042, final 24h)
# ---------------------------------------------------------------------------
# Prompt: Retrieve all readings for AP-SOUTH#MTR-0042 during the final 24 hours
# (timestamp >= 1794009600, meaning reverse_timestamp <= 8205990399).
# Report the reading count, total kwh, and average voltage.
# Expected Answer: 79 readings | 42.6651 kWh | 239.51 V
def query_1():
    t0 = time.time()
    rs = row_set.RowSet()
    # reverse_timestamp <= 8205990399 (since MAX_TS - 1794009600 = 8205990399)
    rs.add_row_range(
        row_set.RowRange(
            start_key=b"AP-SOUTH#MTR-0042#0000000000",
            end_key=b"AP-SOUTH#MTR-0042#8205990399",
            end_inclusive=True,
        )
    )
    proj_filter = row_filters.FamilyNameRegexFilter(b"metrics")
    count, total_kwh, total_volt = 0, 0.0, 0.0
    for row in table.read_rows(row_set=rs, filter_=proj_filter):
        count += 1
        total_kwh += float(get_cell_val(row, "metrics", b"kwh"))
        total_volt += float(get_cell_val(row, "metrics", b"voltage"))
    print(f"[Q1] Count={count}, Total kWh={total_kwh:.4f}, AvgVolt={total_volt/count:.2f}V ({time.time()-t0:.3f}s)")

## output: [Q1] Count=79, Total kWh=42.6651, AvgVolt=239.51V (0.027s)


# ---------------------------------------------------------------------------
# QUERY 2: Regional Critical Fault Audit (Prefix Scan + RowFilterChain + ConditionFilter)
# ---------------------------------------------------------------------------
# Prompt: Find all CRITICAL voltage sag events (status == "CRITICAL") in US-EAST.
# Report the event count, minimum voltage, and average fault voltage.
# Expected Answer: 1,250 events | 204.11 V min | 211.94 V avg
def query_2():
    t0 = time.time()
    rs = row_set.RowSet()
    rs.add_row_range(prefix_range("US-EAST#"))

    # Predicate (evaluated on the server): diagnostics:status == "CRITICAL"
    is_critical = row_filters.RowFilterChain(filters=[
        row_filters.CellsColumnLimitFilter(1),  # latest version only (GC is lazy)
        row_filters.FamilyNameRegexFilter(b"diagnostics"),
        qualifier_exact(b"status"),
        row_filters.ValueRegexFilter(b"^CRITICAL$"),
    ])
    # A ValueRegexFilter alone would return only the matching status cell.
    # ConditionFilter returns a *different* cell (voltage) from rows that match;
    # rows that don't match return nothing and never leave the server.
    cond = row_filters.ConditionalRowFilter(
        base_filter=is_critical,
        true_filter=row_filters.RowFilterChain(filters=[
            row_filters.CellsColumnLimitFilter(1),  # latest version only (GC is lazy)
            row_filters.FamilyNameRegexFilter(b"metrics"),
            qualifier_exact(b"voltage"),
        ]),
    )
    volts = [float(get_cell_val(row, "metrics", b"voltage"))
             for row in table.read_rows(row_set=rs, filter_=cond)]
    print(f"[Q2] Events={len(volts):,}, MinVolt={min(volts):.2f}V, "
          f"AvgVolt={sum(volts)/len(volts):.2f}V ({time.time()-t0:.3f}s)")


# ---------------------------------------------------------------------------
# QUERY 3: Top Energy Consumers in Europe (Prefix + Column Projection)
# ---------------------------------------------------------------------------
# Prompt: Rank the Top 3 meters in EU-CENTRAL by cumulative kwh consumed
# across the 7-day window.
# Expected Answer:
# 1. MTR-0713: 369.9693 kWh
# 2. MTR-0981: 367.9252 kWh
# 3. MTR-0739: 364.8744 kWh
def query_3():
    t0 = time.time()
    rs = row_set.RowSet()
    rs.add_row_range(prefix_range("EU-CENTRAL#"))
    # Project down to just metrics:kwh -- voltage/amperage/diagnostics are never sent.
    proj_filter = row_filters.RowFilterChain(filters=[
        row_filters.CellsColumnLimitFilter(1),  # latest version only (GC is lazy)
        row_filters.FamilyNameRegexFilter(b"metrics"),
        qualifier_exact(b"kwh"),
    ])
    meter_kwh = defaultdict(float)
    for row in table.read_rows(row_set=rs, filter_=proj_filter):
        meter_id = row.row_key.decode("utf-8").split("#")[1]
        meter_kwh[meter_id] += float(get_cell_val(row, "metrics", b"kwh"))
    top_3 = sorted(meter_kwh.items(), key=lambda x: x[1], reverse=True)[:3]
    print(f"[Q3] Top 3 meters in EU-CENTRAL by kWh ({time.time()-t0:.3f}s):")
    for rank, (meter, kwh) in enumerate(top_3, 1):
        print(f"     {rank}. {meter}: {kwh:.4f} kWh")


# ---------------------------------------------------------------------------
# QUERY 4: Fleet-Wide Anomaly Matrix (Full Scan vs. Secondary Index Table)
# ---------------------------------------------------------------------------
# Prompt: Count all CRITICAL and WARN events grouped by region, then compare
# full-table scan latency against a denormalized secondary index table
# (status#region#reverse_timestamp#meter_id).
# Expected Answer:
# o AP-SOUTH: 1,217 CRITICAL | 1,289 WARN
# o EU-CENTRAL: 1,228 CRITICAL | 1,265 WARN
# o US-EAST: 1,250 CRITICAL | 1,301 WARN
# o US-WEST: 1,193 CRITICAL | 1,170 WARN
ANOMALY_STATUSES = ("CRITICAL", "WARN")
REGIONS = ("AP-SOUTH", "EU-CENTRAL", "US-EAST", "US-WEST")

# Server-side filter: keep only the status cell, and only when it is CRITICAL or WARN.
# Rows whose filtered result is empty are not returned at all.
ANOMALY_FILTER = row_filters.RowFilterChain(filters=[
    row_filters.CellsColumnLimitFilter(1),  # latest version only (GC is lazy)
    row_filters.FamilyNameRegexFilter(b"diagnostics"),
    qualifier_exact(b"status"),
    row_filters.ValueRegexFilter(b"^(CRITICAL|WARN)$"),
])


def build_status_index(batch_size: int = 5_000):
    """(Re)build the denormalized secondary index table.

    Row key: status#region#reverse_timestamp#meter_id, one row per CRITICAL/WARN
    reading. In production this would be written at ingest time alongside the
    main-table row (double write); here we backfill it from the main table.
    """
    idx = instance.table(INDEX_TABLE_ID)
    if idx.exists():
        idx.delete()
    idx.create(column_families={"ref": column_family.MaxVersionsGCRule(1)})

    t0 = time.time()
    batch, written = [], 0
    for row in table.read_rows(filter_=ANOMALY_FILTER):
        region, meter_id, rev_ts = row.row_key.decode("utf-8").split("#")
        status = get_cell_val(row, "diagnostics", b"status")
        idx_row = idx.direct_row(f"{status}#{region}#{rev_ts}#{meter_id}".encode("utf-8"))
        # Pointer back to the main-table row, so a reader can fetch full details.
        idx_row.set_cell("ref", b"row_key", row.row_key)
        batch.append(idx_row)
        if len(batch) >= batch_size:
            idx.mutate_rows(batch)
            written += len(batch)
            batch.clear()
    if batch:
        idx.mutate_rows(batch)
        written += len(batch)
    print(f"[Q4] Built index '{INDEX_TABLE_ID}': {written:,} rows ({time.time()-t0:.3f}s)")
    return idx


def query_4(rebuild_index: bool = False):
    # --- (a) Full-table scan of the main table ---------------------------------
    t0 = time.time()
    scan_counts = {r: {s: 0 for s in ANOMALY_STATUSES} for r in REGIONS}
    for row in table.read_rows(filter_=ANOMALY_FILTER):  # no row_set = whole table
        region = row.row_key.decode("utf-8").split("#")[0]
        scan_counts[region][get_cell_val(row, "diagnostics", b"status")] += 1
    scan_time = time.time() - t0

    # --- (b) Prefix scans on the secondary index -------------------------------
    idx = instance.table(INDEX_TABLE_ID)
    if rebuild_index or not idx.exists():
        idx = build_status_index()

    # Only the keys matter: strip values and return one cell per row.
    keys_only = row_filters.RowFilterChain(filters=[
        row_filters.CellsColumnLimitFilter(1),  # latest version only (GC is lazy)
        row_filters.CellsRowLimitFilter(1),
        row_filters.StripValueTransformerFilter(True),
    ])
    t0 = time.time()
    idx_counts = {r: {s: 0 for s in ANOMALY_STATUSES} for r in REGIONS}
    rs = row_set.RowSet()
    for status in ANOMALY_STATUSES:
        for region in REGIONS:
            rs.add_row_range(prefix_range(f"{status}#{region}#"))
    for row in idx.read_rows(row_set=rs, filter_=keys_only):
        status, region = row.row_key.decode("utf-8").split("#")[:2]
        idx_counts[region][status] += 1
    idx_time = time.time() - t0

    assert scan_counts == idx_counts, "index and full scan disagree"
    for region in REGIONS:
        c = scan_counts[region]
        print(f"[Q4] {region}: {c['CRITICAL']:,} CRITICAL | {c['WARN']:,} WARN")
    print(f"[Q4] Full-table scan: {scan_time:.3f}s | Secondary index: {idx_time:.3f}s "
          f"({scan_time/idx_time:.0f}x faster)")


# ---------------------------------------------------------------------------
# QUERY 5: Most Recent (N) Readings Lookup (Reverse-Timestamp Ordering + limit=5)
# ---------------------------------------------------------------------------
# Prompt: Fetch the 5 most recent telemetry readings for US-EAST#MTR-0100. Explain how
# reverse-timestamp Row Keys allow Bigtable to answer this query by reading only the first 5 keys
# in the tablet without sorting.
# Expected Answer:
# 1. US-EAST#MTR-0100#8205904079 (ts=1794095920, 0.3692 kWh, 235.33 V, OK)
# 2. US-EAST#MTR-0100#8205904245 (ts=1794095754, 0.5707 kWh, 237.02 V, OK)
# 3. US-EAST#MTR-0100#8205905055 (ts=1794094944, 2.3843 kWh, 243.06 V, OK)
# 4. US-EAST#MTR-0100#8205905669 (ts=1794094330, 0.7054 kWh, 236.80 V, OK)
# 5. US-EAST#MTR-0100#8205906445 (ts=1794093554, 0.6777 kWh, 241.07 V, OK)
#
# Why this is cheap: Bigtable stores rows sorted lexicographically by key, and
# reverse_timestamp = 9_999_999_999 - timestamp is zero-padded to 10 digits, so
# within the US-EAST#MTR-0100# prefix a newer reading has a *smaller* key and sorts
# first. The newest 5 readings are therefore the first 5 keys of the prefix range.
# With limit=5 the server seeks to the start of the range, streams 5 rows and stops:
# no sort, no scan of the meter's other ~480 rows, and nothing extra sent to the client.
def query_5():
    t0 = time.time()
    rs = row_set.RowSet()
    rs.add_row_range(prefix_range("US-EAST#MTR-0100#"))
    rows = table.read_rows(row_set=rs, limit=5)
    print(f"[Q5] 5 most recent readings for US-EAST#MTR-0100:")
    for i, row in enumerate(rows, 1):
        key = row.row_key.decode("utf-8")
        ts = MAX_TS - int(key.split("#")[2])
        kwh = float(get_cell_val(row, "metrics", b"kwh"))
        volt = float(get_cell_val(row, "metrics", b"voltage"))
        status = get_cell_val(row, "diagnostics", b"status")
        print(f"     {i}. {key} (ts={ts}, {kwh:.4f} kWh, {volt:.2f} V, {status})")
    print(f"[Q5] ({time.time()-t0:.3f}s)")


# ---------------------------------------------------------------------------
# QUERY 6: Sparse Column Presence Scan (Column Qualifier Exact Filter)
# ---------------------------------------------------------------------------
# Prompt: Query the diagnostics:error_code qualifier across the entire table to
# count how many rows actually contain a populated error_code cell, broken down
# by error code value. (Note: In the starter generator, <U12 truncates
# ERR_SURGE_258 to ERR_SURGE_25; both represent the exact same 5,025 surge rows).
# Expected Answer:
# o ERR_SURGE_25 (or ERR_SURGE_258): 5,025 rows
# o ERR_SAG_220: 4,888 rows
# o Total Sparse Cells Present: 9,913 out of 499,824 rows (1.98% density)
def query_6():
    t0 = time.time()
    # Server side: only rows that HAVE an error_code cell are returned (~2% of the
    # table); for those, send the latest status + error_code cells.
    has_error_code = row_filters.RowFilterChain(filters=[
        row_filters.FamilyNameRegexFilter(b"diagnostics"),
        qualifier_exact(b"error_code"),
    ])
    err_filter = row_filters.ConditionalRowFilter(
        base_filter=has_error_code,
        true_filter=row_filters.RowFilterChain(filters=[
            row_filters.CellsColumnLimitFilter(1),  # latest version only (GC is lazy)
            row_filters.FamilyNameRegexFilter(b"diagnostics"),
        ]),
    )
    code_counts = defaultdict(int)
    stale = 0
    for row in table.read_rows(filter_=err_filter):
        diag = row.cells["diagnostics"]
        err_cell, status_cell = diag[b"error_code"][0], diag[b"status"][0]
        # Timestamp collision: when two readings share a key, the 2nd write overwrites
        # status but (being sparse) never writes error_code, so the 1st write's
        # error_code survives. It belongs to the latest reading only if it was
        # written in the same mutation as the latest status.
        if err_cell.timestamp < status_cell.timestamp:
            stale += 1
            continue
        code_counts[err_cell.value.decode("utf-8")] += 1
    present = sum(code_counts.values())
    sparse_time = time.time() - t0

    # Total row count for the density figure: keys only, one stripped cell per row.
    t1 = time.time()
    keys_only = row_filters.RowFilterChain(filters=[
        row_filters.CellsColumnLimitFilter(1),  # latest version only (GC is lazy)
        row_filters.CellsRowLimitFilter(1),
        row_filters.StripValueTransformerFilter(True),
    ])
    total_rows = sum(1 for _ in table.read_rows(filter_=keys_only))
    count_time = time.time() - t1

    for code, n in sorted(code_counts.items(), key=lambda x: x[1], reverse=True):
        print(f"[Q6] {code}: {n:,} rows")
    print(f"[Q6] Total sparse cells present: {present:,} out of {total_rows:,} rows "
          f"({present/total_rows:.2%} density), {stale} stale cells from key collisions skipped "
          f"(sparse scan {sparse_time:.3f}s, row count {count_time:.3f}s)")


# ---------------------------------------------------------------------------
# QUERY 7: High-Load Amperage Spike Detection (US-WEST Prefix + Client/Server Filtering)
# ---------------------------------------------------------------------------
# Prompt: Scan US-WEST to identify all readings where amperage > 45.0 Amps. Report the spike
# count, maximum amperage, and average kwh during those spikes.
# Expected Answer: 462 spikes | 151.79 A max | 3.3047 kWh avg
def query_7():
    t0 = time.time()
    rs = row_set.RowSet()
    rs.add_row_range(prefix_range("US-WEST#"))

    # Server side: Bigtable can't compare numbers, only match regexes on bytes.
    # Values are written as str(float) (e.g. "45.0", "151.79"), so this regex keeps
    # every amperage >= 45 -- a coarse pre-filter that drops ~99% of rows on the server.
    amp_ge_45 = row_filters.RowFilterChain(filters=[
        row_filters.CellsColumnLimitFilter(1),  # latest version only (GC is lazy)
        row_filters.FamilyNameRegexFilter(b"metrics"),
        qualifier_exact(b"amperage"),
        row_filters.ValueRegexFilter(rb"^(4[5-9]|[5-9][0-9]|[1-9][0-9]{2,})\..*$"),
    ])
    cond = row_filters.ConditionalRowFilter(
        base_filter=amp_ge_45,
        true_filter=row_filters.RowFilterChain(filters=[
            row_filters.CellsColumnLimitFilter(1),  # latest version only (GC is lazy)
            row_filters.FamilyNameRegexFilter(b"metrics"),
            row_filters.ColumnQualifierRegexFilter(b"^(kwh|amperage)$"),
        ]),
    )
    # Client side: the exact strict comparison (drops amperage == 45.0 exactly).
    spikes, max_amp, total_kwh = 0, 0.0, 0.0
    for row in table.read_rows(row_set=rs, filter_=cond):
        amp = float(get_cell_val(row, "metrics", b"amperage"))
        if amp > 45.0:
            spikes += 1
            max_amp = max(max_amp, amp)
            total_kwh += float(get_cell_val(row, "metrics", b"kwh"))
    print(f"[Q7] Spikes={spikes:,}, MaxAmp={max_amp:.2f}A, "
          f"AvgKWh={total_kwh/spikes:.4f} ({time.time()-t0:.3f}s)")


# ---------------------------------------------------------------------------
# QUERY 8: Regional Capacity & Load Aggregation (Full-Table Column Projection)
# ---------------------------------------------------------------------------
# Prompt: Compute the total reading count, total kwh, and average amperage
# across each of the 4 regions using column projection (kwh and amperage only).
# Expected Answer:
# o AP-SOUTH: 126,553 readings | 82,074.3382 kWh | 10.81 A avg
# o EU-CENTRAL: 127,882 readings | 82,899.6733 kWh | 10.80 A avg
# o US-EAST: 126,381 readings | 82,000.6210 kWh | 10.81 A avg
# o US-WEST: 119,008 readings | 77,179.9608 kWh | 10.81 A avg
def query_8():
    t0 = time.time()
    # ColumnRangeFilter: qualifiers are sorted (amperage < kwh < voltage), so the
    # inclusive range metrics:[amperage, kwh] is exactly the two columns we need.
    proj_filter = row_filters.RowFilterChain(filters=[
        row_filters.CellsColumnLimitFilter(1),  # latest version only (GC is lazy)
        row_filters.ColumnRangeFilter(
            "metrics",
            start_column=b"amperage",
            end_column=b"kwh",
            inclusive_start=True,
            inclusive_end=True,
        ),
    ])
    stats = defaultdict(lambda: [0, 0.0, 0.0])  # region -> [count, kwh, amperage]
    for row in table.read_rows(filter_=proj_filter):
        s = stats[row.row_key.decode("utf-8").split("#")[0]]
        s[0] += 1
        s[1] += float(get_cell_val(row, "metrics", b"kwh"))
        s[2] += float(get_cell_val(row, "metrics", b"amperage"))
    for region in sorted(stats):
        n, kwh, amp = stats[region]
        print(f"[Q8] {region}: {n:,} readings | {kwh:,.4f} kWh | {amp/n:.2f} A avg")
    print(f"[Q8] ({time.time()-t0:.3f}s)")


# ---------------------------------------------------------------------------
# QUERY 9: Mid-Week 6-Hour Window Slice (Exact Start/End RowRange)
# ---------------------------------------------------------------------------
# Prompt: Extract all readings for US-WEST#MTR-0500 during the 6-hour peak
# window on Day 4 (1793793600 <= timestamp < 1793815200, corresponding to
# 8206184800 <= reverse_timestamp <= 8206206399). Report the reading count,
# sum of kwh, and peak amperage.
# Expected Answer: 16 readings | 9.5702 kWh | 28.57 A peak
def query_9():
    t0 = time.time()
    rs = row_set.RowSet()
    # timestamp <  1793815200  ->  reverse_ts >= MAX_TS - 1793815200 + 1 = 8206184800
    # timestamp >= 1793793600  ->  reverse_ts <= MAX_TS - 1793793600     = 8206206399
    rs.add_row_range(
        row_set.RowRange(
            start_key=b"US-WEST#MTR-0500#8206184800",
            end_key=b"US-WEST#MTR-0500#8206206399",
            start_inclusive=True,
            end_inclusive=True,
        )
    )
    proj_filter = row_filters.RowFilterChain(filters=[
        row_filters.CellsColumnLimitFilter(1),  # latest version only (GC is lazy)
        row_filters.FamilyNameRegexFilter(b"metrics"),
        row_filters.ColumnQualifierRegexFilter(b"^(kwh|amperage)$"),
    ])
    count, total_kwh, peak_amp = 0, 0.0, 0.0
    for row in table.read_rows(row_set=rs, filter_=proj_filter):
        count += 1
        total_kwh += float(get_cell_val(row, "metrics", b"kwh"))
        peak_amp = max(peak_amp, float(get_cell_val(row, "metrics", b"amperage")))
    print(f"[Q9] Count={count}, Total kWh={total_kwh:.4f}, PeakAmp={peak_amp:.2f}A ({time.time()-t0:.3f}s)")


# ---------------------------------------------------------------------------
# QUERY 10: Multi-Meter Cross-Region Batch Scan (Multi-Prefix RowSet)
# ---------------------------------------------------------------------------
# Prompt: Execute a single read_rows() RPC call using a RowSet containing three non-contiguous
# row ranges for US-EAST#MTR-0001, AP-SOUTH#MTR-0002, and EU-CENTRAL#MTR-0003. Report
# each meter's reading count, total kwh, and average voltage.
# Expected Answer:
# o US-EAST#MTR-0001: 489 readings | 317.4794 kWh | 240.24 V avg
# o AP-SOUTH#MTR-0002: 480 readings | 315.9760 kWh | 240.01 V avg
# o EU-CENTRAL#MTR-0003: 518 readings | 336.9773 kWh | 240.24 V avg
def query_10():
    t0 = time.time()
    meters = ["US-EAST#MTR-0001", "AP-SOUTH#MTR-0002", "EU-CENTRAL#MTR-0003"]
    rs = row_set.RowSet()
    for m in meters:
        rs.add_row_range(prefix_range(m + "#"))
    proj_filter = row_filters.RowFilterChain(filters=[
        row_filters.CellsColumnLimitFilter(1),  # latest version only (GC is lazy)
        row_filters.FamilyNameRegexFilter(b"metrics"),
        row_filters.ColumnQualifierRegexFilter(b"^(kwh|voltage)$"),
    ])
    stats = {m: [0, 0.0, 0.0] for m in meters}  # meter -> [count, kwh, voltage]
    # One read_rows() call; results arrive in key order, not RowSet order.
    for row in table.read_rows(row_set=rs, filter_=proj_filter):
        s = stats[row.row_key.decode("utf-8").rsplit("#", 1)[0]]
        s[0] += 1
        s[1] += float(get_cell_val(row, "metrics", b"kwh"))
        s[2] += float(get_cell_val(row, "metrics", b"voltage"))
    for m in meters:
        n, kwh, volt = stats[m]
        print(f"[Q10] {m}: {n} readings | {kwh:.4f} kWh | {volt/n:.2f} V avg")
    print(f"[Q10] ({time.time()-t0:.3f}s)")


if __name__ == "__main__":
    query_1()
    query_2()
    query_3()
    query_4()
    query_5()
    query_6()
    query_7()
    query_8()
    query_9()
    query_10()
