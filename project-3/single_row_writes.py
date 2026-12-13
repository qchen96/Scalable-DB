# ingest_bigtable.py prints batched writes (rows/sec)
# to compare with single_row_writes.py.

import time
import pandas as pd
import config   # shared names + emulator host
from google.cloud import bigtable
from google.cloud.bigtable import column_family

N = 5_000     # how many rows to write in each test
BENCH_TABLE = "write_benchmark"   # throwaway table; never touch grid_telemetry

def fresh_table(instance):
    """Delete and recreate the benchmark table, so each test starts empty."""
    table = instance.table(BENCH_TABLE)
    if table.exists():
        table.delete()
    rule = column_family.MaxVersionsGCRule(1)
    table.create(column_families={"metrics": rule, "diagnostics": rule})
    return table

def build_row(table, r):
    """Turn one CSV row into a Bigtable row. Same logic as ingest_bigtable.py."""
    key = f"{r.region}#{r.meter_id}#{r.reverse_timestamp}".encode("utf-8")
    row = table.direct_row(key)
    row.set_cell("metrics", b"kwh", str(r.kwh).encode("utf-8"))
    row.set_cell("metrics", b"voltage", str(r.voltage).encode("utf-8"))
    row.set_cell("metrics", b"amperage", str(r.amperage).encode("utf-8"))
    row.set_cell("diagnostics", b"status", r.status.encode("utf-8"))
    if r.error_code != "":
        row.set_cell("diagnostics", b"error_code", r.error_code.encode("utf-8"))
    return row

def main():
    client = bigtable.Client(project=config.PROJECT_ID, admin=True)
    instance = client.instance(config.INSTANCE_ID)

    # Use the first N rows of the dataset for both tests (same data = fair comparison).
    df = pd.read_csv("smart_grid_telemetry.csv", keep_default_na=False, nrows=N)
    rows = list(df.itertuples(index=False))

    # ---- Test 1: single-row writes (one network round trip per row) ----
    table = fresh_table(instance)
    t0 = time.time()
    # TODO: loop over `rows`; for each one, build it with build_row(...)
    #       and send it on its own with .commit()
    for r in rows:                  # go through the 5,000 rows one by one
        row = build_row(table, r)   # turn this CSV row into a Bigtable row
        row.commit()                # send THIS row now: 1 network round trip
    single_secs = time.time() - t0

    # ---- Test 2: batched writes (all N rows in one mutate_rows call) ----
    table = fresh_table(instance)
    t0 = time.time()
    # TODO: build ALL the rows into a list first, then send the whole list
    #       with ONE table.mutate_rows(...) call
    batch = []                          # empty list to collect rows
    for r in rows:
        batch.append(build_row(table, r))   # build each row; don't send yet
    table.mutate_rows(batch)            # send all 5,000 rows in ONE request
    batch_secs = time.time() - t0

    # ---- Results ----
    print(f"Rows per test : {N:,}")
    print(f"Single-row    : {single_secs:.2f}s total | "
          f"{single_secs / N * 1000:.3f} ms per write | {N / single_secs:,.0f} rows/sec")
    print(f"Batched       : {batch_secs:.2f}s total | {N / batch_secs:,.0f} rows/sec")
    print(f"Speed-up      : {single_secs / batch_secs:.1f}x faster with batching")

    instance.table(BENCH_TABLE).delete()   # clean up the throwaway table

if __name__ == "__main__":
    main()

## Each commit() is a full round trip to the emulator, done 5,000 times in a row. 
# At this pace Test 1 will take a minute or more. Test 2 will then send 
# the same 5,000 rows in one mutate_rows call and should finish in about a second.
# That gap is what the performance log shows.

# printed out: 
# Rows per test : 5,000
# Single-row    : 0.98s total | 0.197 ms per write | 5,078 rows/sec
# Batched       : 3061.90s total | 2 rows/sec
# Speed-up      : 0.0x faster with batching

# Batched took more than 50 minutes to say something is wrong 
# indentation error for line 61 and 62 (with 8 spaces instead of 4):
# table.mutate_rows(batch)            # send all 5,000 rows in ONE request
# batch_secs = time.time() - t0

# after fixing the indentation error, the output is:
# Single-row    : 1.17s total | 0.234 ms per write | 4,267 rows/sec
# Batched       : 0.22s total | 22,851 rows/sec
# Speed-up      : 5.4x faster with batching
