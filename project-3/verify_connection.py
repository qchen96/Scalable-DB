"""verify_connection.py: Stage 1 check that Python can reach the Bigtable emulator.

What it does
------------
1. Connects to the emulator using the IDs in config.py.
2. Creates a throwaway table called "connectivity_check".
3. Writes one row, then reads it back and checks the value.
4. Deletes the table, so it leaves nothing behind.

How to run
----------
    python verify_connection.py

Exit code 0 means everything works; 1 means something failed, with a hint.
setup.sh runs this automatically as its final check.
"""

import os
import sys
import time

# Must be imported before the Bigtable client is created: it sets
# BIGTABLE_EMULATOR_HOST so the client connects to the local emulator.
import config
from google.cloud import bigtable
from google.cloud.bigtable import column_family

# Temporary table used only for this test; deleted at the end.
TEST_TABLE = "connectivity_check"


def main() -> int:
    # Show where we're connecting, to make misconfiguration easy to spot.
    print(f"Emulator : {os.environ['BIGTABLE_EMULATOR_HOST']}")
    print(f"Project  : {config.PROJECT_ID}")
    print(f"Instance : {config.INSTANCE_ID}")

    # admin=True allows table management (create/delete), not just reads/writes.
    client = bigtable.Client(project=config.PROJECT_ID, admin=True)
    instance = client.instance(config.INSTANCE_ID)
    table = instance.table(TEST_TABLE)

    try:
        t0 = time.time()

        # Start clean in case a previous run was interrupted mid-test.
        if table.exists():
            table.delete()

        # A table needs at least one column family. "cf" keeps 1 version per cell.
        table.create(column_families={"cf": column_family.MaxVersionsGCRule(1)})

        # Write one cell: row key "test#row", column cf:hello, value "bigtable".
        # Bigtable stores keys and values as raw bytes, hence the b"..." literals.
        row = table.direct_row(b"test#row")
        row.set_cell("cf", b"hello", b"bigtable")
        row.commit()

        # Read the row back. cells[family][qualifier] is a list of versions,
        # newest first; [0] is the latest.
        value = table.read_row(b"test#row").cells["cf"][b"hello"][0].value

        # Clean up the test table.
        table.delete()
        elapsed_ms = (time.time() - t0) * 1000
    except Exception as exc:
        # Any error above (connection refused, timeout, ...) means setup is broken.
        print(f"\nFAILED: {type(exc).__name__}: {exc}")
        print("Is the emulator running? Start it with ./setup.sh")
        return 1

    # The connection worked, but make sure the data round-tripped correctly too.
    if value != b"bigtable":
        print(f"\nFAILED: read back {value!r}, expected b'bigtable'")
        return 1

    print(f"\nOK: created a table, wrote and read a row, deleted it ({elapsed_ms:.0f} ms)")

    # List the real tables in the instance (e.g. grid_telemetry after Stage 3).
    existing = [t.table_id for t in instance.list_tables()]
    print(f"Tables in instance: {existing or '(none yet)'}")
    return 0


if __name__ == "__main__":
    # Pass main()'s return value to the shell as the exit code.
    sys.exit(main())
