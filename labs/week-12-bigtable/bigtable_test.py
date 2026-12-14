from google.cloud import bigtable
from google.cloud.bigtable import column_family

client = bigtable.Client(project="test", admin=True)
table = client.instance("test").table("my-table")

# Create the table + column family if they don't exist yet
if not table.exists():
    table.create(column_families={"cf": column_family.MaxVersionsGCRule(1)})
    print("Created my-table")

# Write a row
row = table.direct_row(b"row3")
row.set_cell("cf", b"name", b"from python")
row.commit()

# Read all rows
for r in table.read_rows():
    print(r.row_key.decode(), {
        f"{fam}:{col.decode()}": cells[0].value.decode()
        for fam, cols in r.cells.items()
        for col, cells in cols.items()
    })
