"""
safety.py
---------
Validates that a generated SQL string is a pure, read-only SELECT statement.

Rules enforced:
  1. Must be a single statement.
  2. The statement type must be SELECT.
  3. Must not contain any forbidden keywords (as an extra defence-in-depth layer).
"""

import re
import sqlparse
from sqlparse.sql import Statement
from sqlparse.tokens import Keyword, DDL, DML


# Forbidden keyword deny-list (defence-in-depth)
_FORBIDDEN_KEYWORDS: set[str] = {
    "INSERT", "UPDATE", "DELETE", "DROP", "ALTER",
    "CREATE", "TRUNCATE", "REPLACE", "ATTACH", "DETACH",
    "PRAGMA", "VACUUM", "REINDEX", "GRANT", "REVOKE",
}

# Regex to strip markdown SQL fences the LLM might add
_FENCE_RE = re.compile(r"```(?:sql)?\s*(.*?)```", re.DOTALL | re.IGNORECASE)
_TRAILING_SEMI = re.compile(r";+\s*$")


# Public API
class SafetyError(ValueError):
    """Raised when a SQL string fails safety validation."""


def strip_sql_fences(text: str) -> str:
    """Remove ```sql … ``` or ``` … ``` wrappers the LLM may add."""
    match = _FENCE_RE.search(text)
    if match:
        return match.group(1).strip()
    return text.strip()


def validate_sql(sql: str) -> str:
    """
    Parse and validate *sql*.

    Returns the cleaned SQL string on success.
    Raises SafetyError with a user-friendly message on failure.
    """
    sql = strip_sql_fences(sql)
    sql = _TRAILING_SEMI.sub("", sql).strip()

    if not sql:
        raise SafetyError("No SQL query was generated. Please rephrase your question.")

    # ── 1. Parse ──────────────────────────────────────────────────────────────
    statements: list[Statement] = [
        s for s in sqlparse.parse(sql) if s.get_type() is not None
    ]

    # Filter out empty/whitespace-only parsed fragments
    non_empty = [s for s in sqlparse.parse(sql) if str(s).strip()]

    if len(non_empty) > 1:
        raise SafetyError(
            "Multiple SQL statements detected. Only a single SELECT query is allowed."
        )

    if not non_empty:
        raise SafetyError("Could not parse the generated SQL. Please rephrase your question.")

    stmt: Statement = non_empty[0]

    # ── 2. Statement type must be SELECT ──────────────────────────────────────
    stmt_type = stmt.get_type()
    if stmt_type != "SELECT":
        raise SafetyError(
            f"Only SELECT queries are allowed. The generated query was a "
            f"'{stmt_type or 'UNKNOWN'}' statement — this has been blocked for safety."
        )

    # ── 3. Deny-list keyword scan ─────────────────────────────────────────────
    upper_sql = sql.upper()
    for keyword in _FORBIDDEN_KEYWORDS:
        # Use word-boundary check to avoid false positives (e.g. "CREATED_AT")
        pattern = rf"\b{keyword}\b"
        if re.search(pattern, upper_sql):
            raise SafetyError(
                f"Forbidden keyword '{keyword}' detected in the generated SQL. "
                f"This query has been blocked for safety."
            )

    return sql


def is_safe(sql: str) -> tuple[bool, str]:
    """
    Convenience wrapper.

    Returns (True, cleaned_sql) on success or (False, error_message) on failure.
    """
    try:
        clean = validate_sql(sql)
        return True, clean
    except SafetyError as exc:
        return False, str(exc)


if __name__ == "__main__":
    tests = [
        ("SELECT * FROM Artist LIMIT 5;", True),
        ("SELECT Name FROM Track WHERE UnitPrice > 1.0", True),
        ("DROP TABLE Artist;", False),
        ("INSERT INTO Artist VALUES (999, 'Hacker');", False),
        ("SELECT * FROM Artist; DROP TABLE Artist;", False),
        ("```sql\nSELECT COUNT(*) FROM Customer;\n```", True),
        ("UPDATE Artist SET Name='X' WHERE ArtistId=1", False),
    ]
    for sql, expected_ok in tests:
        ok, result = is_safe(sql)
        status = "✓" if ok == expected_ok else "✗ UNEXPECTED"
        print(f"{status}  ok={ok}  | {result[:80]}")
