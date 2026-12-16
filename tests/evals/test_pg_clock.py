"""No PostgreSQL gold query and no recorded PostgreSQL candidate reads the clock (ADR-023).

Benchmark and BIRD scoring pin the clock (`safety.clock.pin_clock`), so their SQL must read none
after pinning. SaaS runs are tenant mode, which is not pinned: their SQL must read none at all.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from text2sql.config import REPO_ROOT, Engine
from text2sql.data.bird import bird_dir
from text2sql.data.postgres.labels import load_arcwise_pg, load_minidev_pg, load_saas_gold_pg
from text2sql.evals.registry import load_registry
from text2sql.safety.clock import pin_clock, reads_clock
from text2sql.sqlite_clock import BENCHMARK_NOW

PG = Engine.POSTGRES
REPORT_DIRS = (REPO_ROOT / "reports", REPO_ROOT / "reports" / "smoke")


def clock_free(sql: str, *, pinned: bool) -> bool:
    return not reads_clock(pin_clock(sql, BENCHMARK_NOW, PG) if pinned else sql, PG)


def test_committed_postgres_gold_does_not_read_the_clock() -> None:
    assert all(clock_free(item.gold_sql, pinned=True) for item in load_arcwise_pg().values())
    assert all(clock_free(sql, pinned=False) for sql in load_saas_gold_pg().values())


@pytest.mark.bird
@pytest.mark.skipif(
    not (bird_dir() / "mini_dev_postgresql.json").is_file(), reason="needs make data-pg"
)
def test_official_postgres_gold_does_not_read_the_clock_once_pinned() -> None:
    assert all(clock_free(label.gold_sql, pinned=True) for label in load_minidev_pg().values())


def test_recorded_postgres_candidates_do_not_read_the_clock() -> None:
    checked = 0
    for directory in REPORT_DIRS:
        for entry in load_registry(directory):
            if not entry.run.dataset.endswith("_pg"):
                continue
            pinned = entry.run.dataset != "saas_pg"
            for question in entry.questions:
                for candidate in question.candidates:
                    if candidate.sql is not None:
                        assert clock_free(candidate.sql, pinned=pinned), (
                            f"{Path(entry.directory).name} {question.question_id}: {candidate.sql}"
                        )
                        checked += 1
    assert checked > 0
