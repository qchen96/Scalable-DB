// Peeking the file: the first 5 documents in the collection trips
use('citibike');
print('\n===== First 5 documents =====');
printjson(db.trips.find({}).limit(5).toArray());

// count total number of documents: 15
use('citibike');
print('\n===== Total number of documents =====');
printjson(db.trips.countDocuments({}));

// Q1: all trips with tripduration >= 600: 5/15
use('citibike');
print('\n===== Q1: tripduration >= 600 =====');
printjson(db.trips.find({
    tripduration:{$gte: 600}
}).toArray());

//Q2:all trips initiated by usertype of "Customer" : 1/15
use('citibike');
print('\n===== Q2: usertype "Customer" =====');
printjson(db.trips.find({
    usertype: "Customer"
}).toArray());

//Q3: all trips started at "8 Ave & W 33 St": 4/15
use('citibike');
print('\n===== Q3: started at "8 Ave & W 33 St" =====');
printjson(db.trips.find({
    start_station_name:'8 Ave & W 33 St'
}).toArray());

//Q4:trips with user's birth_year is null: 1/15
use('citibike');
print('\n===== Q4: birth_year is null =====');
printjson(db.trips.find({
    birth_year:null
}).toArray());

//Q5:trips for the riders to be females and born after 1975: 1/15
use('citibike');
print('\n===== Q5: female riders born after 1975 =====');
printjson(db.trips.find({
    gender: 2,
    birth_year:{$gt: 1975}
}).toArray());

//Q6:count total number of trips using bikeid of 23828: 2/15
use('citibike');
print('\n===== Q6: trips with bikeid 23828 (countDocuments) =====');
printjson(db.trips.countDocuments({
    bikeid: 23828
}));
//Q6:using aggregation
use('citibike');
print('\n===== Q6: trips with bikeid 23828 (aggregation) =====');
printjson(db.trips.aggregate([
    {$match:{bikeid:23828}},
    {$group:{_id:null,count:{$sum:1}}}
]).toArray());
//Q7:sort trips in descending order based on tripduration:show top 3
use('citibike');
print('\n===== Q7: top 3 by tripduration (aggregation) =====');
printjson(db.trips.aggregate([
    {$sort:{tripduration:-1}},
    {$limit: 3}
]).toArray());

//Q7: using find instead aggregate
use('citibike');
print('\n===== Q7: top 3 by tripduration (find) =====');
printjson(db.trips.find({}).sort({tripduration: -1}).limit(3).toArray());

//Q8:calculate the average tripduration for each user type
use('citibike');
print('\n===== Q8: average tripduration per usertype =====');
printjson(db.trips.aggregate([
    {$group:{_id:'usertype',avg_tripduration:{$avg:'$tripduration'}}}
]).toArray());

//Q9:find/sort descending for number of trips started form each distinct station
use('citibike');
print('\n===== Q9: trips per start station =====');
printjson(db.trips.aggregate([
    // {$sum:1} counts one trip for each document
    {$group: {_id: "$start_station_name",total_trips: { $sum: 1 }}},
    //total_trips is a new field name holds the number of trips
    {$sort: { total_trips: -1 }} // -1: descending order
]).toArray());

//Q10:find the age of each rider since 2016, filter out null for birth_year
   //project fields of bikeid,birth_year,a new field of rider_age
use('citibike');
print('\n===== Q10: rider age in 2016 =====');
printjson(db.trips.aggregate([
    {$match: {birth_year: { $ne: null }}},
    {$project: {
            _id: 0,
            bikeid: 1,
            birth_year: 1,
            rider_age: { $subtract: [2016, "$birth_year"] }}}
]).toArray());

//Q11:filter trips longer than 300 seconds, group by gender, find max trip duration
use('citibike');
print('\n===== Q11: max tripduration per gender (> 300s) =====');
printjson(db.trips.aggregate([
    {$match:{tripduration:{$gt:300}}},
    {$group:{_id:'$gender',max_trip_duration:{$max:'$tripduration'}}}
]).toArray());

//Geo-Spatial Querying, creating 2dsphere index
use('citibike');
db.trips.createIndex({
    start_station_location: "2dsphere"
});
db.trips.createIndex({
    end_station_location: "2dsphere"
});

//Q12:Find trips started within 1km of the ESB area: 7/15
use('citibike');
print('\n===== Q12: within 1 km of ESB =====');
printjson(db.trips.find({
    end_station_location: {
        $near: {
            $geometry: {
                type: "Point",
                coordinates: [-73.9900, 40.7500]
            },
            $maxDistance: 1000
        }
    }
}).toArray());

//Q13:all trips started outside 0.5km but within 2.5k: 5/15
use('citibike');
print('\n===== Q13: started between 0.5 km and 2.5 km of ESB =====');
printjson(db.trips.find({
    start_station_location: {
        $near: {
            $geometry: {
                type: "Point",
                coordinates: [-73.9900, 40.7500]
            },
            $minDistance: 500,
            $maxDistance: 2500
        }
    }
}).toArray());

//Q14:all trips whose destination is within 1.5K of Chelsea Park:5/15
use('citibike');
print('\n===== Q14: destination within 1.5 km of Chelsea Park =====');
printjson(db.trips.aggregate([
    {
        $geoNear: {
            near: {
                type: "Point",
                coordinates: [-73.9997, 40.7483]
            },
            distanceField: "distance",
            maxDistance: 1500,
            spherical: true,
            key: "end_station_location"
        }
    },
    {
        $group: {
            _id: null,
            avg_tripduration: {
                $avg: "$tripduration"
            }
        }
    }
]).toArray());

//Q15:trips starting falls in a rectangular boundary of Midtown: 9/15
use('citibike');
print('\n===== Q15: started inside Midtown box =====');
printjson(db.trips.find({
    start_station_location: {
        $geoWithin: { //inside a specified area
            $box: [ //a rectangular boundary
                [-74.000, 40.740],  // Bottom-left corner
                [-73.980, 40.760]   // Top-right corner
            ]
        }
    }
}).toArray());

//Q16: Find trips starting within 2 km of Times Square: 9/15
// Exclude unknown gender and group by gender
// Group by gender, total number of trips, average rider birth year
use('citibike');
print('\n===== Q16: within 2 km of Times Square, by gender =====');
printjson(db.trips.aggregate([
    {
        $geoNear: {
            near: {
                type: "Point",
                coordinates: [-73.9851, 40.7589]
            },
            distanceField: "distance",
            maxDistance: 2000,
            spherical: true,
            key: "start_station_location"
        }
    },
    {
        $match: {
            gender: { $ne: 0 }
        }
    },
    {
        $group: {
            _id: "$gender",
            total_trips: { $sum: 1 },
            avg_birth_year: { $avg: "$birth_year" }
        }
    }
]).toArray());

//Extra Credit: to understand distribution and scale
//Scenario: The Citibike tracking application has scaled from 15 records to 15 billion records. The database
//must now be distributed across a horizontally sharded MongoDB cluster to balance read and write
//performance.
//Review the following three proposed Shard Keys for the trips collection:
//1. { _id: "hashed" }
//2. { start_station_id: 1 }
//3. { start_station_id: 1, start_time: 1 } (Compound Shard Key)
//Your Task: Provide a written evaluation (300–400 words) analyzing how each of these choices impacts
//Write-Targeting (Cardinality/Frequency) and Read-Isolation (specifically for the Geospatial queries
//written in Part C). Identify which shard key causes "scatter-gather" routing for spatial queries, and
//recommend the best strategy for balancing high write ingestion with regional geospatial lookups.