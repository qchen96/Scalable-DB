# Stage 3 Performance Log

Environment: Bigtable emulator on MacBook Air (local, in-memory), google-cloud-bigtable 2.50.2

## Single-row vs. batched writes (single_row_writes.py, 5,000 rows each)
- 1 run: 
Rows per test : 5,000
Single-row    : 1.17s total | 0.234 ms per write | 4,267 rows/sec
Batched       : 0.22s total | 22,851 rows/sec
Speed-up      : 5.4x faster with batching

- 2 run:
Rows per test : 5,000
Single-row    : 0.97s total | 0.194 ms per write | 5,148 rows/sec
Batched       : 0.24s total | 20,937 rows/sec
Speed-up      : 4.1x faster with batching

- 3 run:
Rows per test : 5,000
Single-row    : 1.20s total | 0.239 ms per write | 4,177 rows/sec
Batched       : 0.22s total | 23,001 rows/sec
Speed-up      : 5.5x faster with batching

- 4 run:
Rows per test : 5,000
Single-row    : 0.96s total | 0.192 ms per write | 5,215 rows/sec
Batched       : 0.21s total | 23,565 rows/sec
Speed-up      : 4.5x faster with batching

## Full ingestion (ingest_bigtable.py, 500,000 rows, mutate_rows with batch_size=5,000)

- 1 run: 
Creating table 'grid_telemetry' with Column Families 'metrics' and 'diagnostics'...
Loading 'smart_grid_telemetry.csv' into memory...
Starting batch ingestion of 500,000 rows (batch_size=5,000)...
 -> Ingested 100,000/500,000 rows (22,843 rows/sec)
 -> Ingested 200,000/500,000 rows (22,759 rows/sec)
 -> Ingested 300,000/500,000 rows (22,688 rows/sec)
 -> Ingested 400,000/500,000 rows (22,654 rows/sec)
 -> Ingested 500,000/500,000 rows (22,659 rows/sec)

Completed! Ingested 500,000 rows in 22.07s (22,659 rows/sec).

- 2 run:
Loading 'smart_grid_telemetry.csv' into memory...
Starting batch ingestion of 500,000 rows (batch_size=5,000)...
 -> Ingested 100,000/500,000 rows (21,633 rows/sec)
 -> Ingested 200,000/500,000 rows (22,057 rows/sec)
 -> Ingested 300,000/500,000 rows (21,677 rows/sec)
 -> Ingested 400,000/500,000 rows (21,590 rows/sec)
 -> Ingested 500,000/500,000 rows (21,686 rows/sec)

Completed! Ingested 500,000 rows in 23.06s (21,686 rows/sec).

- 3 run:
Loading 'smart_grid_telemetry.csv' into memory...
Starting batch ingestion of 500,000 rows (batch_size=5,000)...
 -> Ingested 100,000/500,000 rows (21,422 rows/sec)
 -> Ingested 200,000/500,000 rows (22,075 rows/sec)
 -> Ingested 300,000/500,000 rows (21,786 rows/sec)
 -> Ingested 400,000/500,000 rows (21,421 rows/sec)
 -> Ingested 500,000/500,000 rows (21,396 rows/sec)

Completed! Ingested 500,000 rows in 23.37s (21,396 rows/sec).

Result in table: 499,824 rows (176 same-second duplicates overwritten).
- 4 run:
Loading 'smart_grid_telemetry.csv' into memory...
Starting batch ingestion of 500,000 rows (batch_size=5,000)...
 -> Ingested 100,000/500,000 rows (21,239 rows/sec)
 -> Ingested 200,000/500,000 rows (21,950 rows/sec)
 -> Ingested 300,000/500,000 rows (21,522 rows/sec)
 -> Ingested 400,000/500,000 rows (21,617 rows/sec)
 -> Ingested 500,000/500,000 rows (21,696 rows/sec)

Completed! Ingested 500,000 rows in 23.05s (21,696 rows/sec).

## Findings
### Why batching is faster

**Single-row writes** send one request per row, so 5,000 rows means 5,000 requests, each paying the fixed round-trip overhead. **Batched writes** send the same 5,000 rows in a **single mutate_rows request**, so the overhead is paid only once. Across four runs, batching was 4.1–5.5× faster (average 4.9×). 

### Why the speed-up is only about 5× on the emulator, and larger on real Cloud Bigtable

**The speed-up** from batching depends on how big the per-request overhead is.

On the **emulator**, everything runs on my Mac, so each request travels only inside my own computer and the overhead is tiny. In run 1, single-row writes took 1.17 s for 5,000 rows (0.234 ms per write, 4,267 rows/sec), while one batched request took 0.22 s (22,851 rows/sec), a 5.4× speed-up.

On **real Cloud Bigtable**, each request travels over the network to Google's data center. Assuming a typical round trip of about 5 ms (an assumption, not measured), 5,000 single-row writes would take about 5,000 × 5 ms = 25 seconds. The batched write still makes only one round trip, so it would take roughly the same ~0.2 s plus 5 ms. That makes batching more than 100× faster. The more expensive each round trip is, the more batching saves.

### The bug: mutate_rows inside the loop

**The batch code** inside the for loop looked right in python, but two lines were indented 8 spaces instead of 4, so **mutate_rows** ran 5,000 times, each time resending the growing list (1, 2, 3, … up to 5,000 rows), about 12.5M rows in total, and ran for more than 50 minutes. After making corrections of the indentation, batched sent 22,851 rows/sec and it took 0.22s total. 

**The lesson learned**: Python gave no error since the code was valid. But it did the wrong thing.
It was caught because the result made no sense (batching came out 0.0× "faster" than single writes). After the correction was made, batching came out as 4.1–5.5× faster (average 4.9×) which makes sense.