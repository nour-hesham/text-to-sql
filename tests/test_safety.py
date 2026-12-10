"""Offline regression checks. No hosted model is called."""

import ast
from dataclasses import dataclass, field
from datetime import datetime
import hashlib
import importlib.util
import logging
from pathlib import Path
import re
import sqlite3
import sys
import tempfile
import types
import unittest
from unittest.mock import patch

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import db_setup
HAS_SQLPARSE = importlib.util.find_spec("sqlparse") is not None
if HAS_SQLPARSE:
    from safety import SafetyError, is_safe, strip_sql_fences, validate_sql


def isolated_engine():
    """Load engine logic without provider imports or logging setup side effects."""
    names = {"QueryResult", "_parse_llm_output", "_execute_sql", "run_query"}
    tree = ast.parse((ROOT / "sql_engine.py").read_text(encoding="utf-8"))
    nodes = [node for node in tree.body if isinstance(node, (ast.ClassDef, ast.FunctionDef)) and node.name in names]
    namespace = dict(
        pd=pd, re=re, sqlite3=sqlite3, dataclass=dataclass, field=field,
        datetime=datetime, DB_PATH=db_setup.DB_PATH,
        get_connection=db_setup.get_connection,
        get_schema_context=db_setup.get_schema_context,
        download_database=db_setup.download_database,
        validate_sql=validate_sql, SafetyError=SafetyError,
        strip_sql_fences=strip_sql_fences,
        logger=logging.getLogger("offline_engine_test"),
        _SQL_RE=re.compile(r"SQL:\s*(.*?)(?=EXPLANATION:|$)", re.DOTALL | re.I),
        _EXP_RE=re.compile(r"EXPLANATION:\s*(.*)", re.DOTALL | re.I),
    )
    exec(compile(ast.Module(body=nodes, type_ignores=[]), "sql_engine.py", "exec"), namespace)
    return namespace


@unittest.skipUnless(HAS_SQLPARSE, "sqlparse is required for SQL validation checks")
class SqlValidationTests(unittest.TestCase):
    def test_select_and_fences(self):
        self.assertEqual(validate_sql("```sql\nSELECT COUNT(*) FROM Artist;\n```"), "SELECT COUNT(*) FROM Artist")

    def test_rejects_unsafe_or_empty_input(self):
        for sql in ["", "DROP TABLE Artist", "UPDATE Artist SET Name='x'", "SELECT 1; DELETE FROM Artist", "PRAGMA user_version", "ATTACH DATABASE 'x' AS x"]:
            with self.subTest(sql=sql):
                self.assertFalse(is_safe(sql)[0])

    def test_conservative_keyword_filter(self):
        self.assertFalse(is_safe("SELECT 'DROP' AS label")[0])


class DatabaseTests(unittest.TestCase):
    def test_module_relative_path(self):
        self.assertEqual(Path(db_setup.DB_PATH), ROOT / "data/chinook.sqlite")

    def test_database_rejects_writes_and_preserves_bytes(self):
        path = Path(db_setup.DB_PATH)
        before = hashlib.sha256(path.read_bytes()).hexdigest()
        conn = db_setup.get_connection()
        try:
            with self.assertRaises(sqlite3.OperationalError):
                conn.execute("CREATE TABLE must_not_exist (id INTEGER)")
        finally:
            conn.close()
        self.assertEqual(before, hashlib.sha256(path.read_bytes()).hexdigest())

    def test_schema_cache_distinguishes_databases_and_space_paths(self):
        with tempfile.TemporaryDirectory(prefix="sql schema ") as directory:
            for name, table in [("one.sqlite", "only_first"), ("two.sqlite", "only_second")]:
                path = Path(directory) / name
                conn = sqlite3.connect(path)
                conn.execute(f"CREATE TABLE {table} (id INTEGER PRIMARY KEY)")
                conn.close()
            first = db_setup.get_schema_context(str(Path(directory) / "one.sqlite"))
            second = db_setup.get_schema_context(str(Path(directory) / "two.sqlite"))
            self.assertIn("Table: only_first", first)
            self.assertNotIn("Table: only_first", second)
            self.assertIn("Table: only_second", second)


@unittest.skipUnless(HAS_SQLPARSE, "sqlparse is required for isolated engine checks")
class IsolatedEngineTests(unittest.TestCase):
    def setUp(self):
        self.engine = isolated_engine()

    def generate(self, response):
        self.engine["_build_chain"] = lambda **kwargs: types.SimpleNamespace(invoke=lambda inputs: response)
        return self.engine["run_query"]("offline test")

    def test_response_parsing(self):
        self.assertEqual(self.engine["_parse_llm_output"]("SQL: SELECT 1\nEXPLANATION: One row."), ("SELECT 1", "One row."))
        self.assertEqual(self.engine["_parse_llm_output"]("```sql\nSELECT 1\n```"), ("SELECT 1", ""))

    def test_fixed_response_executes_locally(self):
        result = self.generate("SQL: SELECT COUNT(*) AS n FROM Artist\nEXPLANATION: Count artists.")
        self.assertEqual(result.status, "ok")
        self.assertEqual(result.dataframe.iloc[0, 0], 275)

    def test_sqlite_failure_from_pandas_is_reported(self):
        self.assertEqual(self.generate("SQL: SELECT * FROM missing_table").status, "db_error")

    def test_invalid_response_is_blocked(self):
        self.assertEqual(self.generate("SQL: DROP TABLE Artist").status, "safety_blocked")

    def test_provider_failure_is_reported(self):
        def fail(**kwargs):
            raise RuntimeError("offline simulated provider failure")
        self.engine["_build_chain"] = fail
        self.assertEqual(self.engine["run_query"]("question").status, "llm_error")

    def test_unanswerable_fallback(self):
        self.engine["_build_clarification_chain"] = lambda **kwargs: (_ for _ in ()).throw(RuntimeError("offline"))
        self.assertEqual(self.generate("CANNOT_ANSWER").status, "cannot_answer")

    def test_setup_failure_is_reported(self):
        self.engine["download_database"] = lambda *args: (_ for _ in ()).throw(OSError("offline simulated file failure"))
        self.assertEqual(self.engine["run_query"]("question").status, "db_error")


class DisplayTests(unittest.TestCase):
    def test_status_message_escapes_html(self):
        tree = ast.parse((ROOT / "app.py").read_text(encoding="utf-8"))
        node = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "_status_html")
        from html import escape
        namespace = {"escape": escape}
        exec(compile(ast.Module(body=[node], type_ignores=[]), "app.py", "exec"), namespace)
        output = namespace["_status_html"]("<script>alert('x')</script>", "error")
        self.assertNotIn("<script>", output)
        self.assertIn("&lt;script&gt;", output)


if __name__ == "__main__":
    unittest.main()
