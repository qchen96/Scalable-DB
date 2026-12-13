# step 1: generate the dataset
# Goal: create smart_grid_telemetry.csv, 500,000 fake smart-meter readings.
# It'll be identical to every other student's, because the code uses 
# a fixed random seed.
import numpy as np
import pandas as pd
def generate_smart_grid_dataset(
    num_rows: int = 500_000,
    num_meters: int = 1_000,
    seed: int = 42,
    output_file: str = "smart_grid_telemetry.csv"
):
    """
    Generates a deterministic, high-volume smart grid telemetry dataset.
    Using a fixed seed ensures all students work with the exact same dataset.
    """
    print(f"Initializing deterministic generator (seed={seed})...")
    rng = np.random.default_rng(seed)

    # 1. Define Static Dimensions
    # 4 regions; 1,000 meters MTR-0001 to MTR-1000, each fixed to one region
    regions = np.array(["US-EAST", "US-WEST", "EU-CENTRAL", "AP-SOUTH"])
    # Assign each meter permanently to a specific region
    meter_ids = np.array([f"MTR-{i:04d}" for i in range(1, num_meters + 1)])
    meter_to_region = dict(zip(meter_ids, rng.choice(regions, size=num_meters)))

    # 2. Generate Event Identifiers & Timestamps
    # Distribute 500,000 readings across the 1,000 meters

    assigned_meters = rng.choice(meter_ids, size=num_rows)
    assigned_regions = np.array([meter_to_region[m] for m in assigned_meters])

    # Generate timestamps over a 7-day window starting Nov 1, 2026
    start_ts = 1793491200 # 2026-11-01 00:00:00 UTC
    end_ts = start_ts + (7 * 86400)
    timestamps = rng.integers(start_ts, end_ts, size=num_rows)

    # Calculate Reverse Timestamp for Bigtable Row Key optimization
    MAX_TS = 9_999_999_999
    reverse_timestamps = MAX_TS - timestamps

    # 3. Generate Realistic Telemetry Metrics (Vectorized)
    # Normal voltage centers around 240V (std=2.5V), with 2% injected anomalies
    voltage = rng.normal(loc=240.0, scale=2.5, size=num_rows)
    anomaly_mask = rng.random(num_rows) < 0.02
    voltage[anomaly_mask] += rng.choice([-28.0, 26.0], size=anomaly_mask.sum())

    # Amperage follows a skewed log-normal distribution (typical household/commercial load)
    amperage = rng.lognormal(mean=2.2, sigma=0.6, size=num_rows)

    # kWh calculated from power draw (V * A * 0.25 hours / 1000) + slight noise
    kwh = (voltage * amperage * 0.25) / 1000.0

    # 4. Generate Sparse Diagnostic Columns
    # Status is 'OK' unless voltage drops below 220V or spikes above 258V
    status = np.full(num_rows, "OK", dtype="<U8")
    error_code = np.full(num_rows, "", dtype="<U12") # Empty string = sparse/null in Bigtable

    under_voltage = voltage < 220.0
    over_voltage = voltage > 258.0

    status[under_voltage] = "CRITICAL"
    error_code[under_voltage] = "ERR_SAG_220"

    status[over_voltage] = "WARN"
    error_code[over_voltage] = "ERR_SURGE_258"

    # 5. Construct DataFrame & Sort deterministically
    df = pd.DataFrame({
     "region": assigned_regions,
     "meter_id": assigned_meters,
     "timestamp": timestamps,
      "reverse_timestamp": reverse_timestamps,
      "kwh": np.round(kwh, 4),
      "voltage": np.round(voltage, 2),
      "amperage": np.round(amperage, 2),
      "status": status,
      "error_code": error_code
    })

    # Inspect Sample Output
    print("\n--- Sample Generated Records (First 5 Rows) ---")
    print(df.head().to_string(index=False))

    print("\n--- Anomaly Summary (Ground Truth for Grading) ---")
    print(df["status"].value_counts().to_string())

    # Export to CSV
    df.to_csv(output_file, index=False)
    print(f"\nSuccessfully generated {num_rows:,} rows -> '{output_file}'")

if __name__ == "__main__":
    generate_smart_grid_dataset()
#