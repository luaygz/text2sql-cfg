"""SQLite grammars, tool descriptions and gold normalization are byte-identical to commit
0218347, the commit before the PostgreSQL dialect: recorded SQLite runs replay only if they are.

The digests were computed on that commit from the committed coverage fixture (table and column
names of the 11 Mini-Dev databases) and from the SaaS DDL, so the test needs no download.
"""

from __future__ import annotations

import hashlib
import sqlite3
from pathlib import Path

import pytest

from text2sql.catalog.schema import DatabaseSchema, introspect_sqlite
from text2sql.config import QueryMode
from text2sql.data.saas import saas_scope_policy
from text2sql.data.saas.dictionary import SAAS_DB_ID, TABLES, create_table_sql
from text2sql.grammar import GrammarOptions, NormalizationError, build_grammar, normalize_sql
from text2sql.grammar.coverage import CoverageFixture

FIXTURE = Path(__file__).parent / "fixtures" / "bird_dev_gold.json"
BENCHMARK = GrammarOptions(QueryMode.BENCHMARK, 1000, False)
PRODUCTION = GrammarOptions(QueryMode.PRODUCTION, 200, True)
TENANT = GrammarOptions(QueryMode.TENANT, 200, True)

BENCHMARK_FINGERPRINTS = {
    "california_schools": "d4491eba9eedffa84167125c837fb6fd217d04a3a3ac95a49bd5b99645f1d78b",
    "card_games": "2f811e9fae690af4947444bf47fae99f3f68582dcdc507d73fce723a92e4287f",
    "codebase_community": "d6784146e7736d1de07eb238b6ed38eb3c11b943a64fefcddc5414245fed5d04",
    "debit_card_specializing": "b20a2b4b4f6577aa634b1fab126a0e9b98eefde0ae43d3b9d344e74f087db0f7",
    "european_football_2": "cfd0972d41646d0744849346774270b190aad70bf69bf1b2b251147823b1cdeb",
    "financial": "d455823861086a69b5f262d940041898debd3f821b17b2c80f9faf1b63294506",
    "formula_1": "453bf1dc5781a32bf817db52517dcc2aea7970eacacfe5d4c988efa07933796a",
    "student_club": "84df6ab9eb6706bb93a8e9e887cf0b4ea89e1569618185a9ff9b3aea0eaa95a8",
    "superhero": "43c9255115a891e5d1e8d199f8c15e15df9f90706fe32d44042fb98422ce718e",
    "thrombosis_prediction": "15cb35fe3c3d431811167ce0e6012d97b1ab9ad55d160daea70b755f170fa6eb",
    "toxicology": "2f51b2055dfa5a4116bf0c42f4ab8c99744592bf8b3708b37f1dfd91ac4666e8",
}
PRODUCTION_FINGERPRINTS = {
    "california_schools": "5706a62f5c7cdc7235232f2bc6f039e15f67db16b044d90792ead2e57d1b7a78",
    "card_games": "905513832ca1f73e3dfdb5576a02c8388146a50c77193694961e4e71d5c3998e",
    "codebase_community": "2be70b49ef72991417a102cbded5fc8a1a6bbb892824d86f25dbcc2711864728",
    "debit_card_specializing": "86819541c914e4095209f0c9df281b8733ee5ebcd56278c22fa808872c77e153",
    "european_football_2": "3f8005d3867c3471eb4b2e477fe56f6f936a16722fed525c586914851866553e",
    "financial": "acea724a54dbd17b2ea64d6401b5c608a49dbd6ca8140ada827c1a73a7b8437f",
    "formula_1": "3f22be364de483019a8e803d0cccf8b008a4848dc0e41053762f248e9f92611e",
    "student_club": "64500433216c7f8fdea0f3fca0aed08abf575d4169a7d95a3e18914075200c89",
    "superhero": "01536b20ce27ec7cb4194150e1e894f9f56ba1221e5a59ec4dbe96d433ebe259",
    "thrombosis_prediction": "07e22b7c5a1bafe4bd0cc0107c9fa0d8fbe966fdfbf36395502f2eff42cb9944",
    "toxicology": "c9ab6129df030df9d685f3fd83c88d4e5c8bb4c9877b19c8aa9bfc6539942d2b",
}
SAAS_TENANT_FINGERPRINT = "95187579e26c7b60bf5452cd4784260afd2ed702deb014a20928554dfec5e623"
DESCRIPTIONS = {  # (mode, allow_abstain) -> digest of the tool description at max_rows 200
    ("benchmark", False): "aa539513ad8426f3ada02a1efe004449c94945d5bc6909d4952eab0eb9c9d4a9",
    ("benchmark", True): "55d1d8cfad82b71610a7dc196a58eb0388af090fa797f97e3cf5766e0ffaeaf1",
    ("production", False): "f18de2f7c19ad1b611d5712d4730d394aa5d8533647d5920654ada84569c9bb2",
    ("production", True): "3f5ab76aeb5b897118def0ddb8567b23626cadda97c093a608b11b40ec8b434e",
    ("tenant", False): "9e51eadac54ad3beef976b1efa9fabfea48b5086fcf1adf45df4046d45757761",
    ("tenant", True): "4d039fa6c021ce3b97214a9b054f398a35d7f45abe3a0a70bcb71a06b2b32b9e",
}
NORMALIZED_GOLD = "0c087a0eeb71f91352eb9cad23559e18a59e6c6f34f1dc4b6f3cfe34b7856686"


@pytest.fixture(scope="module")
def fixture() -> CoverageFixture:
    return CoverageFixture.model_validate_json(FIXTURE.read_text())


@pytest.fixture(scope="module")
def saas_visible(tmp_path_factory: pytest.TempPathFactory) -> DatabaseSchema:
    path = tmp_path_factory.mktemp("saas_ddl") / "crm.sqlite"
    conn = sqlite3.connect(path)
    for spec in TABLES:
        conn.execute(create_table_sql(spec))
    conn.commit()
    conn.close()
    return saas_scope_policy().visible_schema(introspect_sqlite(path, SAAS_DB_ID))


@pytest.mark.parametrize(
    ("options", "expected"),
    [(BENCHMARK, BENCHMARK_FINGERPRINTS), (PRODUCTION, PRODUCTION_FINGERPRINTS)],
)
def test_minidev_grammars_are_unchanged(
    fixture: CoverageFixture, options: GrammarOptions, expected: dict[str, str]
) -> None:
    found = {
        db_id: build_grammar(fixture.database_schema(db_id), options).fingerprint
        for db_id in fixture.databases
    }
    assert found == expected


def test_saas_tenant_grammar_is_unchanged(saas_visible: DatabaseSchema) -> None:
    assert build_grammar(saas_visible, TENANT).fingerprint == SAAS_TENANT_FINGERPRINT


def test_tool_descriptions_are_unchanged(saas_visible: DatabaseSchema) -> None:
    found = {
        (mode, abstain): hashlib.sha256(
            build_grammar(
                saas_visible, GrammarOptions(QueryMode(mode), 200, abstain)
            ).description.encode()
        ).hexdigest()
        for mode, abstain in DESCRIPTIONS
    }
    assert found == DESCRIPTIONS


def test_gold_normalization_is_unchanged(fixture: CoverageFixture) -> None:
    outputs = []
    for query in fixture.queries:
        for schema in (fixture.database_schema(query.db_id), None):
            try:
                outputs.append(normalize_sql(query.sql, schema))
            except NormalizationError as exc:
                outputs.append(f"ERR {exc}")
    assert hashlib.sha256("\n".join(outputs).encode()).hexdigest() == NORMALIZED_GOLD
