import os
import time
import pandas as pd
## shared project/instance/table names
import config 
from google.cloud import bigtable
from google.cloud.bigtable import column_family
def create_and_populate_bigtable(
    csv_path: str = "smart_grid_telemetry.csv",
    project_id: str = config.PROJECT_ID,       # was "scalable-db-course"
    instance_id: str = config.INSTANCE_ID,     # was "smart-grid-emulator"
    table_id: str = config.TABLE_ID,           # was "grid_telemetry"
    batch_size: int = 5_000
):
    
# Ensure the script points to the local emulator
    if "BIGTABLE_EMULATOR_HOST" not in os.environ:
        os.environ["BIGTABLE_EMULATOR_HOST"] = "localhost:8086"
        print("BIGTABLE_EMULATOR_HOST not set. Defaulting to localhost:8086")

    # 1. Initialize Client, Instance, and Table
    client = bigtable.Client(project=project_id, admin=True)
    instance = client.instance(instance_id)
    table = instance.table(table_id)

    # Recreate table cleanly if it already exists
    if table.exists():
        print(f"Table '{table_id}' exists. Deleting for a clean ingestion run...")
        table.delete()
    print(f"Creating table '{table_id}' with Column Families 'metrics' and 'diagnostics'...")

    # Keep only the latest version of each cell
    max_versions_rule = column_family.MaxVersionsGCRule(1)
    column_families = {
        "metrics": max_versions_rule,
        "diagnostics": max_versions_rule
    }
    table.create(column_families=column_families)
    
    # 2. Load Generated CSV Data
    print(f"Loading '{csv_path}' into memory...")
    df = pd.read_csv(csv_path, keep_default_na=False)
    total_rows = len(df)

    # 3. Batch Ingestion using mutate_rows()
    print(f"Starting batch ingestion of {total_rows:,} rows (batch_size={batch_size:,})...")
    start_time = time.time()

    rows_batch = []
    ingested_count = 0
    
    for row in df.itertuples(index=False):
        # Construct composite Row Key: region#meter_id#reverse_timestamp
        row_key = f"{row.region}#{row.meter_id}#{row.reverse_timestamp}".encode("utf-8")
        bt_row = table.direct_row(row_key)

        # Populate 'metrics' Column Family (all values stored as UTF-8 strings or packed bytes)
        bt_row.set_cell("metrics", b"kwh", str(row.kwh).encode("utf-8"))
        bt_row.set_cell("metrics", b"voltage", str(row.voltage).encode("utf-8"))
        bt_row.set_cell("metrics", b"amperage", str(row.amperage).encode("utf-8"))

        # Populate 'diagnostics' Column Family
        bt_row.set_cell("diagnostics", b"status", row.status.encode("utf-8"))

        # SPARSE COLUMN OPTIMIZATION: Only write error_code if non-empty
        if row.error_code != "":
            bt_row.set_cell("diagnostics", b"error_code", row.error_code.encode("utf-8"))
        rows_batch.append(bt_row)

        # Flush batch to Bigtable when batch_size is reached
        if len(rows_batch) >= batch_size:
            table.mutate_rows(rows_batch)
            ingested_count += len(rows_batch)
            rows_batch.clear()
            if ingested_count % 100_000 == 0:
                elapsed = time.time() - start_time
                print(f" -> Ingested {ingested_count:,}/{total_rows:,} rows ({ingested_count / elapsed:,.0f} rows/sec)")
    # Flush any remaining rows
    if rows_batch:
       table.mutate_rows(rows_batch)
       ingested_count += len(rows_batch)
    total_time = time.time() - start_time
    print(f"\nCompleted! Ingested {ingested_count:,} rows in {total_time:.2f}s "
          f"({ingested_count / total_time:,.0f} rows/sec).")
    
if __name__ == "__main__":
    create_and_populate_bigtable()
##