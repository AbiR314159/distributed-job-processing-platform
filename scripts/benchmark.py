import argparse
import json
import time

import httpx


parser = argparse.ArgumentParser()
parser.add_argument("--jobs", type=int, default=12)
parser.add_argument("--seconds", type=float, default=0.5)
parser.add_argument("--output", required=True)
args = parser.parse_args()

base = "http://127.0.0.1:8000"

client = httpx.Client(timeout=15)

start = time.monotonic()

job_ids = []

for i in range(args.jobs):
    response = client.post(
        f"{base}/jobs",
        json={
            "task_type": "sleep",
            "payload": {
                "seconds": args.seconds,
                "benchmark_job": i,
            },
        },
    )

    response.raise_for_status()
    job_ids.append(response.json()["id"])


deadline = time.monotonic() + 60
jobs = {}

while time.monotonic() < deadline:
    for job_id in job_ids:
        response = client.get(
            f"{base}/jobs/{job_id}"
        )

        response.raise_for_status()
        jobs[job_id] = response.json()

    failed = [
        job
        for job in jobs.values()
        if job["status"] == "failed"
    ]

    if failed:
        raise RuntimeError(failed)

    completed = sum(
        job["status"] == "completed"
        for job in jobs.values()
    )

    if completed == args.jobs:
        break

    time.sleep(0.1)


elapsed = time.monotonic() - start

assert len(jobs) == args.jobs
assert all(
    job["status"] == "completed"
    for job in jobs.values()
)

workers = sorted({
    job["result"]["_worker"]
    for job in jobs.values()
})

result = {
    "jobs": args.jobs,
    "seconds_per_job": args.seconds,
    "elapsed_seconds": round(elapsed, 3),
    "throughput_jobs_per_second": round(
        args.jobs / elapsed,
        3,
    ),
    "distinct_workers": len(workers),
    "workers": workers,
}

with open(args.output, "w") as file:
    json.dump(result, file, indent=2)

print(json.dumps(result, indent=2))
