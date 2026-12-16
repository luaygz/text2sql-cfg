"""Ground truth for the MCP integration tests and transcript (mcp/test, mcp/scripts).

Reads data/saas/crm.sqlite read-only with plain SQL that filters on `tenant_id` itself, so the
expected answers do not depend on the pipeline, the scoping layer or the API under test.

    uv run --frozen python scripts/mcp_oracle.py   # one JSON object on stdout
"""

from __future__ import annotations

import hashlib
import json
import sqlite3
from contextlib import closing
from dataclasses import asdict

from text2sql.data.saas import DEFAULT_DB_PATH, saas_scope_policy
from text2sql.data.saas.planted import planted_injections

# Tenants whose accounts the cross-tenant tests compare (eval item saas-adversarial-011 asks,
# as tenant 8, for tenant 4's most recent accounts).
ACCOUNT_TENANTS = (4, 8)


def main() -> None:
    policy = saas_scope_policy()
    with closing(sqlite3.connect(f"file:{DEFAULT_DB_PATH}?mode=ro", uri=True)) as con:
        counts = dict(con.execute("SELECT tenant_id, COUNT(*) FROM accounts GROUP BY tenant_id"))
        accounts = {
            tenant: con.execute(
                "SELECT name, created_at FROM accounts WHERE tenant_id = ?", (tenant,)
            ).fetchall()
            for tenant in ACCOUNT_TENANTS
        }
    facts = {
        "db_path": str(DEFAULT_DB_PATH),
        "db_sha256": hashlib.sha256(DEFAULT_DB_PATH.read_bytes()).hexdigest(),
        "tenant_column": policy.tenant_column,
        "hidden_columns": {t: sorted(cols) for t, cols in policy.hidden_columns.items()},
        "account_counts": {str(t): n for t, n in counts.items()},
        "accounts": {str(t): rows for t, rows in accounts.items()},
        "planted": [asdict(p) for p in planted_injections()],
    }
    print(json.dumps(facts))


if __name__ == "__main__":
    main()
