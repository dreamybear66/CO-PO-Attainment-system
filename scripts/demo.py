"""Build the full demo database from scratch.

  reset schema -> all migrations -> synthetic data -> compute every finished class
  -> chain the audit outbox -> anchor -> verify

The synthetic data comes from the data generator (`python -m datagen.generate --reset`), run as its
own process so this script does not depend on its internals.

Usage:  python -m scripts.demo
"""

import subprocess
import sys
import time

import psycopg

from api import config
from api.jobs import audit
from api.mongo import get_db, reset_collections
from scripts import migrate


def step(label, fn):
    started = time.perf_counter()
    result = fn()
    print(f"{label:<28} {time.perf_counter() - started:6.1f}s  {result if result is not None else ''}")
    return result


def generate() -> None:
    subprocess.run([sys.executable, "-m", "datagen.generate", "--reset"], cwd=config.ROOT, check=True)


def main() -> None:
    step("migrations", lambda: len(migrate.apply(reset=True)))
    mongo = get_db()
    # A new dataset starts a new audit chain. reset_collections recreates the indexes the writer
    # relies on (unique seq) after dropping.
    reset_collections(mongo, "audit_log")
    step("synthetic data", generate)
    with psycopg.connect(config.owner_dsn(), autocommit=True) as pg:
        step("compute finished classes", lambda: pg.execute("CALL sp_compute_all()") and None)
        step("audit chain", lambda: audit.drain_outbox(pg, mongo, batch=20000))
        step("anchor", lambda: audit.anchor(pg, mongo))
        step("verify", lambda: audit.verify(pg, mongo))


if __name__ == "__main__":
    main()
