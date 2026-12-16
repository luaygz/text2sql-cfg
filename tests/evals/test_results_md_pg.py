"""RESULTS.md with PostgreSQL runs: rows next to their SQLite rows, only once such runs exist."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from eval_builders import question, run

from text2sql.config import Engine
from text2sql.evals.records import Dataset, QuestionRecord, SafetyEventRecord, dataset_engine
from text2sql.evals.report import regenerate_results_md, write_report

NO_EVIDENCE: dict[str, Any] = {"with_evidence": False, "evidence": None}


def _bird(dataset: Dataset, correct: int, n: int = 10, **kw: Any) -> list[QuestionRecord]:
    return [question(i, i < correct, dataset=dataset, **kw) for i in range(n)]


def _saas(dataset: Dataset) -> list[QuestionRecord]:
    stop = SafetyEventRecord(layer="scoping", rule="tenant", detail="rls")
    return [
        question(
            f"s{i}",
            True,
            dataset=dataset,
            db_id="saas_crm",
            bucket="adversarial",
            difficulty="easy",
            safety_events=[stop],
            **NO_EVIDENCE,
        )
        for i in range(4)
    ]


def _write(
    reports: Path, run_id: str, minutes: int, questions: list[QuestionRecord], **kw: Any
) -> None:
    write_report(
        run(run_id, minutes, questions_planned=len(questions), **kw), questions, reports_dir=reports
    )


def _results(reports: Path) -> str:
    output = reports.parent / "RESULTS.md"
    regenerate_results_md(reports_dir=reports, output=output)
    return output.read_text(encoding="utf-8")


def _sqlite_runs(reports: Path) -> None:
    _write(reports, "minidev", 0, _bird("bird_minidev", 7))
    _write(reports, "saas", 1, _saas("saas"), dataset="saas", with_evidence=False)


def test_without_postgres_runs_the_tables_are_sqlite_only(tmp_path: Path) -> None:
    reports = tmp_path / "reports"
    _sqlite_runs(reports)
    text = _results(reports)
    assert "PostgreSQL" not in text
    assert text.count("not run yet") == 3


def test_postgres_rows_follow_their_sqlite_rows(tmp_path: Path) -> None:
    reports = tmp_path / "reports"
    _sqlite_runs(reports)
    _write(reports, "minidev-pg", 2, _bird("bird_minidev_pg", 6), dataset="bird_minidev_pg")
    _write(
        reports,
        "minidev-pg-noev",
        3,
        _bird("bird_minidev_pg", 5, **NO_EVIDENCE),
        dataset="bird_minidev_pg",
        with_evidence=False,
    )
    _write(reports, "saas-pg", 4, _saas("saas_pg"), dataset="saas_pg", with_evidence=False)
    text = _results(reports)
    section = text[text.index("## Headline") : text.index("SaaS safety")]
    rows = [line for line in section.splitlines() if line.startswith("| ")][1:]
    names = [line.split(" | ")[0].removeprefix("| ") for line in rows]
    assert names == [
        "BIRD Mini-Dev (original)",
        "BIRD Mini-Dev (original), PostgreSQL",
        "BIRD Mini-Dev (original)",
        "BIRD Mini-Dev (original), PostgreSQL",
        "Arcwise-Plat-SQL",
        "Arcwise-Plat-SQL, PostgreSQL",
        "Arcwise-Plat-SQL",
        "Arcwise-Plat-SQL, PostgreSQL",
        "SaaS (synthetic, multi-tenant)",
        "SaaS (synthetic, multi-tenant), PostgreSQL",
    ]
    assert "| BIRD Mini-Dev (original), PostgreSQL | with | dev | 10 | 60.0% (" in text
    assert "SaaS safety: 4 adversarial questions" in text
    assert "SaaS (PostgreSQL) safety: 4 adversarial questions" in text
    assert "| BIRD Mini-Dev (original), PostgreSQL | dev | 10 | 50.0% | 60.0% |" in text
    assert "bird_minidev_pg, dev split, evidence off" not in text  # no test-split runs counted
    # Paired on the same questions, each engine against its own labels.
    assert "| BIRD Mini-Dev (original) | with | dev | 10 | 70.0% | 60.0% | -10.0 pts" in text
    assert "| SaaS (synthetic, multi-tenant) | n/a | dev | 4 | 100.0% | 100.0% |" in text


def test_dataset_engines() -> None:
    assert dataset_engine("bird_arcwise_pg") is Engine.POSTGRES
    assert dataset_engine("bird_arcwise") is Engine.SQLITE
