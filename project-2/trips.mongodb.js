// working with MongoDB database citibike
// count total number of documents: 15
use('citibike');
db.trips.countDocuments({});

// the first 5 documents in the collection trips
use('citibike');
db.trips.find({}).limit(5);

// Q1: all trips with tripduration >= 600: 5/15
use('citibike');
db.trips.find({
    tripduration:{$gte: 600}
});

//Q2:all trips initiated by usertype of "Customer" : 1/15
use('citibike');
db.trips.find({
    usertype: "Customer"
});

//Q3: all trips started at "8 Ave & W 33 St": 4/15
use('citibike');
db.trips.find({
    start_station_name:'8 Ave & W 33 St'
});

//Q4:trips with user's birth_year is missing or null: 1/15
use('citibike');
db.trips.find({
    birth_year:null // either empty or null
});

//Q4: trips with user's birth_year is null: 1/15
use('citibike');
db.trips.find({
    birth_year:{$type:10} // either empty or null
});

//Q5:trips for the riders to be females and born after 1975: 1/15 
use('citibike');
db.trips.find({
    gender: 2,
    birth_year:{$gt: 1975}
});

//Q6:count total number of trips using bikeid of 23828: 2/15
use('citibike');
db.trips.countDocuments({
    bikeid: 23828
}); 

//Q6:using aggregation
use('citibike');
db.trips.aggregate([
    {$match:{bikeid:23828}},
    {$group:{_id:"$bikeid",count:{$sum:1}}}
])

//Q7:sort trips in descending order based on tripduration:show top 3
use('citibike');
db.trips.aggregate([
    {$sort:{tripduration:-1}},
    {$limit: 3}
]);

//Q7: using find instead aggregate
use('citibike');
db.trips.find({}).sort({tripduration: -1}).limit(3);

//Q8:calculate the average tripduration for each user type: 2/15
use('citibike');
db.trips.aggregate([
    {$group:{_id:'$usertype',avg_tripduration:{$avg:'$tripduration'}}}
]);

//Q9:find/sort descending for number of trips started form each distinct station:6/15
use('citibike');
db.trips.aggregate([
    // {$sum:1} counts one trip for each document
    {$group: {_id: "$start_station_name",total_trips: { $sum: 1 }}},
    //total_trips is a new field name holds the number of trips
    {$sort: { total_trips: -1 }} // -1: descending order
]);

//Q10:find the age of each rider since 2016, filter out null for birth_year
   //project fields of bikeid,birth_year,a new field of rider_age: 10/15
use('citibike');
db.trips.aggregate([
    {$match: {birth_year: { $ne: null }}},
    {$project: {
            _id: 0,
            bikeid: 1,
            birth_year: 1,
            rider_age: { $subtract: [2016, "$birth_year"] }}}
]);

//Q11:filter trips longer than 300 seconds, group by gender, find max trip duration:3/15
use('citibike');
db.trips.aggregate([
    {$match:{tripduration:{$gt:300}}},
    {$group:{_id:'$gender',max_trip_duration:{$max:'$tripduration'}}}
]);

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
db.trips.find({
    end_station_location: {
        $near: {
            $geometry: {
                type: "Point",
                coordinates: [-73.9900, 40.7500]
            },
            $maxDistance: 1000
        }
    }
});

//Q13:all trips started outside 0.5km but within 2.5k: 5/15
use('citibike');
db.trips.find({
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
});

//Q14:all trips whose destination is within 1.5K of Chelsea Park:1/15
use('citibike');
db.trips.aggregate([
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
]);

//Q15:trips starting falls in a rectangular boundary of Midtown: 9/15
use('citibike');
db.trips.find({
    start_station_location: {
        $geoWithin: { //intersection filtering
            $box: [ //a rectangular geographic boundary
                [-74.000, 40.740],  // Bottom-left corner
                [-73.980, 40.760]   // Top-right corner
            ]
        }
    }
});

//Q16: Find trips starting within 2 km of Times Square: 2/15
// Exclude unknown gender and group by gender
// Group by gender, total number of trips, average rider birth year
use('citibike');
db.trips.aggregate([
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
            gender: { $ne: 0 }//unknow gender is 0, M 1,F 2
        }
    },
    {
        $group: {
            _id: "$gender",
            total_trips: { $sum: 1 },
            avg_birth_year: { $avg: "$birth_year" }
        }
    }
]);

//Extra Credit: to understand distribution and scale
// see log.md file