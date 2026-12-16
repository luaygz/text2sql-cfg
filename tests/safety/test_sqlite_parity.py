"""The SQLite validator and scoping layer give exactly the outputs of the base commit (WS-3)."""

from __future__ import annotations

import json
from pathlib import Path

from sqlite_parity import EXPECTED, outputs

from text2sql.data.saas.generate import generate_database


def test_sqlite_verdicts_and_scoped_sql_match_the_base_commit(tmp_path: Path) -> None:
    db = tmp_path / "crm.sqlite"
    generate_database(db)
    expected = json.loads(EXPECTED.read_text())
    actual = outputs(db)
    assert actual.keys() == expected.keys()
    for corpus, digests in expected.items():
        changed = [
            i for i, (a, b) in enumerate(zip(actual[corpus], digests, strict=True)) if a != b
        ]
        assert not changed, f"{corpus}: outputs {changed[:10]} differ from the base commit"
