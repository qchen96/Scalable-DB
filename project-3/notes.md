# CS673 Project 3: Smart Grid Telemetry on Bigtable: speaker notes

## Slide 1: Smart grid telemetry on Google Bigtable

Hi everyone. For Project 3 I built the storage backend for a smart-grid telemetry system on Google Bigtable, running entirely on the local Bigtable emulator on my laptop. No Google Cloud account, no cost. Every number I measured comes from the emulator; only the cost slide at the end is a projection to real Cloud Bigtable. I’ll walk through the schema decisions, the ingestion pipeline, the ten analytical queries, a live demo, and then what this would look like and cost at 10 billion rows. About 12 minutes, then questions.

## Slide 2: 1,000 smart meters, four regions, one Bigtable table

The dataset: a utility with 1,000 smart meters across four regions. Each reading has kWh, voltage, amperage, a status (OK, WARN or CRITICAL) and an error code when something goes wrong. Half a million readings over seven days, generated with seed 42, so everyone’s numbers match.

The key point for everything that follows: Bigtable only does one thing fast, which is read rows by key or by a range of keys. So I designed the schema backwards from the access patterns.

## Slide 3: Row key anatomy: region#meter_id#reverse_timestamp

This is the most important slide. The key has three parts.

Region first spreads writes: new readings arrive from all 1,000 meters at once, and they land all over the key space instead of at one end.

Meter ID second keeps one meter’s history contiguous, so “all readings for meter 42” is a single range scan.

Reverse timestamp last: 9,999,999,999 minus the epoch seconds. Because it’s zero-padded to 10 digits and rows are sorted lexicographically, the newest reading has the smallest key, so it comes first. That’s why Query 5, the 5 latest readings, takes 4 milliseconds: Bigtable reads the first 5 rows and stops.

## Slide 4: Two column families, split by how they are read

Two families, grouped by access pattern. Metrics holds the numbers that analytics read all the time. Diagnostics holds status and error code. Families are stored separately, so a query that only needs kWh never touches diagnostics.

GC rule: keep one version of each cell. In production I’d combine that with a max age, say 30 days, so raw telemetry expires automatically.

And sparse columns: about 98% of rows have no error code, so the ingest script just doesn’t write that cell. In Bigtable a missing cell takes zero storage, unlike a NULL column in a relational row.

## Slide 5: Keys we rejected, and why

Why not something simpler? Three alternatives.

Timestamp first is the classic mistake. Time only goes up, so every write lands at the end of the table, on one tablet, on one node. That’s hot-spotting, and adding nodes doesn’t help because they all sit idle.

Meter then forward timestamp fixes the hot-spot, but the newest data is at the end of each meter’s range, so “latest readings” means scanning the whole history. And there’s no region prefix.

Region only gives just four prefixes, so four hot ranges.

Our key avoids all three problems.

## Slide 6: 176 readings were silently overwritten

One subtle problem. The generator uses one-second timestamps, so occasionally a meter produces two readings in the same second. Same region, same meter, same reverse timestamp: same row key. The second write overwrites the first, so 500,000 readings become 499,824 rows.

If losing data isn’t acceptable, the fix is to make the key unique: add a sequence number or use millisecond resolution.

And a side effect I found while doing Query 6: when the overwritten reading had an error code and the new one didn’t, the new write replaced status but left the old error code behind, because we never write an empty error code. So my Q6 checks that the error code’s timestamp matches the status timestamp, and skips the 3 stale ones.

## Slide 7: Batching was 4.9× faster, even on a local emulator

Stage 3: ingestion. I compared writing 5,000 rows one at a time with row.commit() against one mutate_rows call. Four runs each. Single-row writes averaged about 4,700 rows per second; batched, about 22,600. So about 5 times faster.

Why only 5x? On the emulator the round trip is inside my laptop, a fraction of a millisecond. On real Bigtable every request crosses the network. If a round trip is 5 milliseconds, which is my assumption, not a measurement, 5,000 single writes take 25 seconds, while the batch is still one round trip. The more expensive the round trip, the more batching saves.

## Slide 8: 12.5 million rows sent. 51 minutes.

A quick story, because it taught me the most. My first batched benchmark took over 50 minutes. Two lines were indented 8 spaces instead of 4, so mutate_rows ran inside the for loop, once per row, each time resending the whole growing list. 1 plus 2 plus up to 5,000 is about 12.5 million row writes.

Python was perfectly happy. It was valid code doing the wrong thing. I only caught it because the numbers were absurd: batching looked slower than single writes. After fixing the indentation, batching ran in 0.22 seconds. Lesson: if a benchmark contradicts the theory, suspect the benchmark first.

## Slide 9: All 10 queries match the expected answers

Stage 4. All ten queries return exactly the ground-truth numbers in the assignment. Times are from a run tonight on the emulator on my laptop.

Notice the time column: it splits into two groups. Anything that reads a narrow key range, Q1, Q5, Q9, Q10, takes milliseconds. Anything that has to scan a region or the whole table takes seconds. Next slide makes that visible.

## Slide 10: Range reads: milliseconds. Scans: seconds.

Same timings on a log scale, where each step to the right is ten times slower. The amber bars are queries the row key was designed for: Bigtable seeks straight to the range and reads only those rows, 2 to 50 milliseconds. The grey bars must read a whole region or the whole table, 125,000 to 500,000 rows, and take seconds.

That gap is about 4 orders of magnitude, and it grows with the table: a range read stays the same speed at 10 billion rows, a full scan gets 20,000 times slower. That’s the whole argument for designing the key around the queries.

## Slide 11: Filters run on the server, not in Python

The rubric grades server-side filtering over client-side, so three techniques.

One: ConditionalRowFilter in Q2. The condition, status equals CRITICAL, is evaluated on the server, and only for matching rows does it return the voltage cell. Non-matching rows never leave the server. Note the trap: a ValueRegexFilter on its own only returns the cell that matched, so you’d get “CRITICAL” but not the voltage.

Two: Q7, amperage over 45. Bigtable can’t compare numbers. But values are stored as strings, so a regular expression on the string, two digits from 45 up or three or more digits, filters about 99% of rows on the server. Python then does the exact strict comparison on what’s left.

Three: column projection, so only the columns a query needs are sent. Q3 uses FamilyNameRegexFilter plus ColumnQualifierRegexFilter to send only kWh. Q8 uses ColumnRangeFilter: column names are stored sorted, amperage, kwh, voltage, so the range from amperage to kwh is exactly the two columns Q8 needs.

## Slide 12: A second table as the index: 60–90× faster

Query 4 counts CRITICAL and WARN events per region. Without help, Bigtable has to scan all half-million rows: 15 to 23 seconds, depending on the run.

So I built a second table whose key starts with the status, then region, then reverse timestamp, then meter. Each row just points back to the main-table key. Now “all CRITICAL events in US-EAST” is a prefix scan. Eight prefixes, one per status and region, about a quarter of a second: 60 to 90 times faster. The full scan's time varies from run to run, so the ratio does too. The script asserts both approaches give identical counts.

Trade-off: it’s denormalization. Extra storage, two writes for every anomaly, and in production the ingest pipeline must write both tables, or the index goes stale. Here it’s 2% extra rows, which is cheap.

## Slide 13: Sub-second lookups on the populated emulator

Switch to the terminal now. It’s already in the project folder with source env.sh done.

First: time cbt read grid_telemetry prefix=US-EAST#MTR-0100 count=2. Point out the key ends 8205904079: that’s the newest reading, first, without any sort. The total is about a third of a second, and most of that is starting the cbt program.

Second: python demo.py. It runs Q1, Q5, Q9 and Q10. Read out the times: single-digit to tens of milliseconds, against half a million rows.

If the emulator isn’t running: ./setup.sh then python ingest_bigtable.py, about 25 seconds. Do this before class, not live.

## Slide 14: What changes when the table is 20,000× bigger

The emulator is a single in-memory process: no tablets spread over nodes, no compaction, no network. So this slide is about how real Cloud Bigtable would behave with our schema. At petabyte scale three things matter.

Tablet splitting: Bigtable splits a tablet when it gets big or busy and moves pieces to other nodes. That only helps if the load is spread across keys. Ours is, by region and meter. A timestamp-first key would always write to the last tablet, so splitting and adding nodes wouldn’t help.

Compaction: Bigtable writes to a log and memory first, then flushes immutable files and merges them in the background. GC only actually removes old versions at compaction, which is why my queries still ask for only the latest cell version. Compaction costs CPU, so Google recommends keeping nodes below about 70% CPU.

Amplification: on the write side, the index table doubles anomaly writes and compaction rewrites data. On the read side, a full-table aggregation like Q8 reads everything to produce four numbers. At 10 billion rows that’s terabytes per query, so I’d maintain a rollup table, for example daily totals per region, written at ingest.

## Slide 15: One reading takes about 220 bytes

For the cost estimate I first needed bytes per row, so I measured it on the real dataset rather than guessing. Bigtable stores every cell with its full row key, family, qualifier and timestamp. We have four cells per row, so the 28-byte key is stored four times: 112 bytes. Timestamps: 32. Column names: 56. The actual values are only 18 bytes. Average: about 220 bytes per row.

So only 8% is data. Shorter names, like “m” instead of “metrics”, or packing values as binary would cut this a lot, and Bigtable compresses on disk. I use 220 as a conservative, uncompressed figure.

## Slide 16: About 2.2 TB on 3 nodes, roughly $1,770 a month

Everything so far ran free on the emulator. The assignment asks what production would cost, so this is a projection, not a bill. Now the math for 10 billion rows. 10 billion times 220 bytes is 2.2 terabytes, about 2,050 gibibytes.

Storage on SSD at about 17 cents per GiB per month: around $350.

Node count is driven by whichever is larger, storage or throughput. Storage: an SSD node holds up to 5 TB, so 2.2 TB needs less than half a node. Throughput: if those 10 billion rows arrive over a month, that’s about 3,900 writes per second, and a node handles roughly 10,000. Also under one node.

But I’d provision 3 nodes, not 1: headroom to keep CPU under 70%, room for compaction, and for scans to run without hurting writes. 3 nodes at 65 cents an hour for 730 hours is about $1,424.

Total about $1,770 a month, or $820 at the bare minimum. Add a second cluster for replication and high availability and it roughly doubles.

## Slide 17: Questions?

To wrap up: three things. The row key is the index, and designing it around the queries is what made most of them take milliseconds. Batch writes, push filtering to the server, and when the key can’t answer a question, add a small index table. And at 10 billion rows this is a modest cluster: about 2.2 terabytes, 3 nodes, under two thousand dollars a month.

Thank you. Happy to take questions.

Likely questions: Why not put the status in the main key? (Then per-meter time queries break, and the key would change when status changes.) Why reverse timestamp instead of a reversed scan? (Bigtable reads forward only, efficiently.) What if one meter is very chatty? (One row per reading keeps rows small; a hot meter is still one of thousands of ranges.) How would you avoid the collision loss? (Add a sequence number or millisecond time to the key.)
