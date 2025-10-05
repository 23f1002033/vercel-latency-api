from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from pathlib import Path
import json
import statistics
import logging
from typing import List

app = FastAPI()

# Enable CORS for all origins
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["*"],
)

DATA_FILE = Path(__file__).parent / "q-vercel-latency.json"
# start with empty records; load on startup so import-time errors (missing/bad JSON)
# won't crash the module during deployment
records: List[dict] = []


@app.on_event("startup")
async def load_data_on_startup():
    global records
    try:
        if DATA_FILE.exists():
            with open(DATA_FILE, "r") as f:
                records = json.load(f)
            logging.info(f"Loaded {len(records)} records from {DATA_FILE}")
        else:
            logging.warning(f"Data file not found: {DATA_FILE}; continuing with empty dataset")
            records = []
    except Exception as e:
        logging.exception("Failed to load data file; continuing with empty dataset")
        records = []


def percentile(data: List[float], pct: float) -> float:
    """Compute the percentile (0-100) of a list of numbers using linear interpolation.

    Similar to numpy.percentile with default interpolation.
    """
    if not data:
        raise ValueError("percentile() requires a non-empty data list")
    sorted_data = sorted(data)
    k = (len(sorted_data) - 1) * (pct / 100.0)
    f = int(k)
    c = f + 1
    if f == k:
        return float(sorted_data[int(k)])
    if c >= len(sorted_data):
        return float(sorted_data[-1])
    d0 = sorted_data[f] * (c - k)
    d1 = sorted_data[c] * (k - f)
    return float(d0 + d1)


@app.get("/")
async def root():
    return {"message": "Vercel Latency Analytics API is running."}


@app.post("/api/")
async def get_latency_stats(request: Request):
    payload = await request.json()
    regions_to_process = payload.get("regions", [])
    threshold = payload.get("threshold_ms", 200)

    results = []

    for region in regions_to_process:
        region_records = [r for r in records if r.get("region") == region]
        if not region_records:
            continue

        latencies = [float(r.get("latency_ms", 0)) for r in region_records]
        uptimes = [float(r.get("uptime_pct", 0)) for r in region_records]

        avg_latency = round(statistics.mean(latencies), 2) if latencies else None
        p95_latency = round(percentile(latencies, 95), 2) if latencies else None
        avg_uptime = round(statistics.mean(uptimes), 3) if uptimes else None
        breaches = sum(1 for v in latencies if v > threshold)

        results.append(
            {
                "region": region,
                "avg_latency": avg_latency,
                "p95_latency": p95_latency,
                "avg_uptime": avg_uptime,
                "breaches": breaches,
            }
        )

    return {"regions": results}