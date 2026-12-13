"""config.py: shared settings imported by every Python script in this project.

Why this file exists
--------------------
The assignment PDF uses two different project IDs: "scalable-db-course" in the
ingest script and "cs673_scalable-db-course" in the solutions script. The
emulator keeps tables separate per project and instance, so the query script
would find no table. Every script imports its IDs from here instead, so they
always point at the same table.

Usage
-----
    import config                      # import this BEFORE creating a client
    from google.cloud import bigtable
    client = bigtable.Client(project=config.PROJECT_ID, admin=True)
    table = client.instance(config.INSTANCE_ID).table(config.TABLE_ID)

Changing PROJECT_ID or INSTANCE_ID, change them in setup.sh too, because
setup.sh writes them into ~/.cbtrc for the cbt command-line tool.
"""

import os

# Address of the local Bigtable emulator started by setup.sh.
EMULATOR_HOST = "localhost:8086"

# Names of the Bigtable project, instance and table. With the emulator these
# don't have to be created first: any names work, as long as all scripts agree.
PROJECT_ID = "scalable-db-course"
INSTANCE_ID = "smart-grid-emulator"
TABLE_ID = "grid_telemetry"

# The Google client library checks BIGTABLE_EMULATOR_HOST when a client is
# created. If it's set, the client talks to the local emulator; if not, it
# tries the real Google Cloud and fails without credentials.
# setdefault keeps any value you exported yourself and fills it in otherwise.
os.environ.setdefault("BIGTABLE_EMULATOR_HOST", EMULATOR_HOST)
