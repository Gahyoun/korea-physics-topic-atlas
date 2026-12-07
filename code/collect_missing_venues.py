"""Checkpoint OpenAlex primary sources for the fixed, local 2014–2025 paper frame."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from decimal import Decimal
import getpass
import hashlib
import json
import math
import os
from pathlib import Path
import sqlite3
import threading
import time
import zlib

import pyarrow.parquet as pq
import requests

CAP = Decimal(".50")
PRICE = Decimal(".0001")
API = "https://api.openalex.org"
FIELDS = "id,primary_location,type,doi"


def now():
    return datetime.now(timezone.utc).isoformat()


def rate(auth):
    r = requests.get(
        API + "/rate-limit", headers=auth, allow_redirects=False, timeout=25
    )
    if r.status_code != 200:
        raise RuntimeError(f"Budget lookup HTTP {r.status_code}")
    d = r.json()["rate_limit"]
    return {
        k: d[k]
        for k in ("daily_remaining_usd", "prepaid_remaining_usd", "prepaid_balance_usd")
        if k in d
    }


def run(root, credential, workers):
    cache = root / "lookup/venue_pages.sqlite"
    frame = root / "lookup/galaxy_bibliography.parquet"
    with sqlite3.connect(cache) as db:
        db.execute("create table if not exists seed(wid text primary key)")
        db.execute(
            "create table if not exists page(requested text primary key,utc text,cost text,sha text,body blob)"
        )
        db.execute("create table if not exists audit(utc text,stage text,info text)")
        if not db.execute("select count(*) from seed").fetchone()[0]:
            records = pq.read_table(
                frame, columns=["wid", "source_id", "source_name", "source_type", "doi"]
            )
            missing = [
                r["wid"]
                for r in records.to_pylist()
                if not all(
                    r[k] for k in ("source_id", "source_name", "source_type", "doi")
                )
            ]
            db.executemany(
                "insert into seed values(?)", [(w,) for w in sorted(set(missing))]
            )
        seeds = [w for w, in db.execute("select wid from seed order by wid")]
        done = {q for q, in db.execute("select requested from page")}
        spent = sum(
            (Decimal(c) for c, in db.execute("select cost from page")), Decimal(0)
        )
    batches = ["|".join(seeds[i : i + 100]) for i in range(0, len(seeds), 100)]
    auth = {"Authorization": "Bearer " + credential}
    budget = rate(auth)
    cash = sum(
        Decimal(str(budget.get(k, 0)))
        for k in ("daily_remaining_usd", "prepaid_remaining_usd")
    )
    remaining = min(CAP - spent, cash)
    todo = [b for b in batches if b not in done]
    projected = len(todo) * PRICE
    if projected > remaining:
        raise RuntimeError(f"Remaining budget {remaining}, projected {projected}")
    with sqlite3.connect(cache) as db:
        db.execute(
            "insert into audit values(?,?,?)",
            (
                now(),
                "start",
                json.dumps(
                    dict(
                        remaining=str(remaining),
                        cost=str(spent),
                        budget=budget,
                        rows=len(seeds),
                        batches=len(batches),
                        todo=len(todo),
                    )
                ),
            ),
        )
    print(
        "Missing records",
        len(seeds),
        "batches",
        len(todo),
        "projected",
        str(projected),
        "remaining account",
        str(cash),
        flush=True,
    )
    lock = threading.Lock()
    state = dict(last=0.0, spent=Decimal(0), reserved=Decimal(0))
    local = threading.local()

    def fetch(batch):
        if not hasattr(local, "http"):
            local.http = requests.Session()
            local.http.headers.update(auth)
        for attempt in range(7):
            with lock:
                if state["spent"] + state["reserved"] + PRICE > remaining:
                    raise RuntimeError("Authorized budget limit reached")
                state["reserved"] += PRICE
                time.sleep(max(0, state["last"] + 0.053 - time.monotonic()))
                state["last"] = time.monotonic()
            try:
                r = local.http.get(
                    API + "/works",
                    params={
                        "filter": "openalex:" + batch,
                        "per_page": 100,
                        "select": FIELDS,
                    },
                    timeout=(15, 65),
                    allow_redirects=False,
                )
            except requests.RequestException:
                with lock:
                    state["reserved"] -= PRICE
                time.sleep(1 + attempt)
                continue
            with lock:
                state["reserved"] -= PRICE
                if r.status_code == 200:
                    cost = Decimal(str(r.headers.get("x-ratelimit-cost-usd", PRICE)))
                    state["spent"] += cost
            if r.status_code in (429, 500, 502, 503, 504):
                time.sleep(max(1 + attempt, int(r.headers.get("retry-after", "2"))))
                continue
            if r.status_code != 200:
                raise RuntimeError(f"OpenAlex HTTP {r.status_code}")
            data = r.json()
            if (
                len(data["results"]) != data["meta"]["count"]
                or data["meta"]["count"] > 100
            ):
                raise ValueError("Incomplete work-ID lookup")
            blob = zlib.compress(r.content, 4)
            with sqlite3.connect(cache, timeout=90) as db:
                db.execute("pragma synchronous=full")
                db.execute(
                    "insert into page values(?,?,?,?,?)",
                    (batch, now(), str(cost), hashlib.sha256(blob).hexdigest(), blob),
                )
            return
        raise RuntimeError("OpenAlex requests did not succeed after retries")

    with ThreadPoolExecutor(max_workers=workers) as pool:
        for cnt, _ in enumerate(pool.map(fetch, todo), 1):
            if cnt % 400 == 0:
                print(
                    "Committed pages", cnt + len(done), "of", len(batches), flush=True
                )
    with sqlite3.connect(cache) as db:
        completed = db.execute("select count(*) from page").fetchone()[0]
        charges = sum(Decimal(c) for c, in db.execute("select cost from page"))
        if completed != len(batches) or charges > CAP:
            raise RuntimeError("Reconciliation failed")
        summary = dict(
            records=len(seeds), pages=completed, usd=str(charges), remaining=rate(auth)
        )
        db.execute(
            "insert into audit values(?,?,?)", (now(), "complete", json.dumps(summary))
        )
    print("Complete", summary, flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("private_root", type=Path)
    p.add_argument("--workers", type=int, default=14)
    args = p.parse_args()
    os.umask(0o077)
    run(
        args.private_root,
        os.environ.get("OPENALEX_API_KEY") or getpass.getpass("OpenAlex credential: "),
        args.workers,
    )
