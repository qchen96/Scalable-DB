Part D: Distributed Systems Essay (Simulated Sharding Design) – Optional 

/ Extra Credit! 

To showcase an understanding of Foundations of Distribution & Scale, answer the following architectural design question based on the dataset: 

Scenario: The Citibike tracking application has scaled from 15 records to 15 billion records. The database must now be distributed across a horizontally sharded MongoDB cluster to balance read and write performance. 

Review the following three proposed Shard Keys for the trips collection: 

1. { _id: "hashed" } 

2. { start_station_id: 1 } 

3. { start_station_id: 1, start_time: 1 } (Compound Shard Key) 

Your Task: Provide a written evaluation (300–400 words) analyzing how each of these choices impacts Write-Targeting (Cardinality/Frequency) and Read-Isolation (specifically for the Geospatial queries written in Part C). Identify which shard key causes "scatter-gather" routing for spatial queries, and recommend the best strategy for balancing high write ingestion with regional geospatial lookups. 

-- Evaluation of Shard Key Strategies 

As the Citi Bike database grows from 15 records to 15 billion records, selecting an appropriate shard key becomes essential for balancing write performance, data distribution, and geospatial query efficiency. Three proposed shard keys offer different trade-offs. 

1. Hashed Shard Key: { _id: "hashed" } 

The _id field has extremely high cardinality because each trip has a unique identifier. Hashing distributes incoming records relatively evenly across shards, reducing write hotspots and supporting high-volume ingestion. However, geographic information is not encoded in the shard key. Consequently, geospatial queries using $geoWithin, $near, or $geoNear cannot identify relevant shards from location predicates alone. MongoDB must perform scatter-gather routing, sending queries to multiple shards and combining the results. This increases network traffic and query overhead. 

2. Range Shard Key: { start_station_id: 1 } 

This strategy groups trips by starting station, potentially improving read isolation when queries specify an exact start_station_id. However, station IDs have relatively low cardinality compared with individual trips, and popular stations generate disproportionately high traffic. This uneven frequency can create write hotspots and unbalanced shard workloads. Additionally, MongoDB cannot split records sharing the same shard key value across multiple shards. Geospatial queries based solely on coordinates still require scatter-gather routing because station IDs are not directly included in their filters. 

3. Compound Shard Key: { start_station_id: 1, start_time: 1 } 

This compound key provides greater cardinality by combining station identifiers with trip timestamps. It can distribute records from the same station across different time ranges, reducing some limitations of the station-only key. Queries specifying both station ID and time range may benefit from targeted shard access. However, sequential timestamps can create write hotspots within active station ranges. Furthermore, geospatial queries filtering only on coordinates remain scatter-gather operations because they do not specify the shard key prefix. 

Recommendation 

For the three proposed options, { _id: "hashed" } is the strongest choice for balanced, high-volume write ingestion, but it does not provide geographic read isolation. All three shard keys cause scatter-gather routing for the coordinate-only spatial queries in Part C. 

For a workload requiring both efficient ingestion and regional geospatial lookups, a more effective long-term strategy would combine a high-cardinality, geographically informed shard-key design with appropriate 2dsphere indexes. The application could also maintain a geographic region or station identifier for query targeting. This approach requires evaluating geographic skew, shard-key cardinality, and actual query patterns before deployment. 