"""Pick the next job to run."""


def priority(job):
    base = {"high": 3, "normal": 2, "low": 1}[job["level"]]
    return base * 10 + min(job.get("waited", 0), 9)


def next_job(jobs):
    if not jobs:
        return None
    return max(jobs, key=priority)["name"]


def overdue(jobs, limit=5):
    return sorted(j["name"] for j in jobs if j.get("waited", 0) > limit)
