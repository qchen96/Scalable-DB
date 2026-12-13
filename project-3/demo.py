# demo.py -- live demo for the Stage 5 presentation.
#
# Runs only the fast, key-range queries against the populated emulator, so the
# whole demo finishes in well under a second. Run it after `source env.sh`:
#
# Each query prints its own wall-clock time.

import time

import solutions_bigtable as s

print("Row key: region#meter_id#reverse_timestamp\n")

t0 = time.time()
s.query_1()   # one meter, last 24 hours: bounded RowRange
s.query_5()   # latest 5 readings: first 5 keys of one meter's range
print()

s.query_9()   # one meter, 6-hour window: exact start/end keys
print()
s.query_10()  # three meters in three regions: one RPC, multi-range RowSet
print(f"\nAll four lookups: {time.time() - t0:.3f}s total")
