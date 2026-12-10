"""
sql_engine.py
-------------
LangChain LCEL Text-to-SQL pipeline.

Public API:
  - run_query(question: str) -> QueryResult
"""

import re
import sqlite3
import logging
from dataclasses import dataclass, field
from datetime import datetime

import pandas as pd
from langchain_groq import ChatGroq
from langchain_core.output_parsers import StrOutputParser

from db_setup import get_connection, get_schema_context, download_database, DB_PATH
from prompt_templates import SQL_GENERATION_PROMPT, ERROR_CLARIFICATION_PROMPT
from safety import validate_sql, SafetyError, strip_sql_fences

# Logging
logging.basicConfig(
    filename="query_log.txt",
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger(__name__)


# Result dataclass
@dataclass
class QueryResult:
    question: str
    sql: str = ""
    explanation: str = ""
    dataframe: pd.DataFrame = field(default_factory=pd.DataFrame)
    error: str = ""
    status: str = "ok"          # "ok" | "safety_blocked" | "db_error" | "cannot_answer" | "llm_error"
    timestamp: str = field(default_factory=lambda: datetime.now().isoformat(timespec="seconds"))


# Output parser helpers
_SQL_RE = re.compile(r"SQL:\s*(.*?)(?=EXPLANATION:|$)", re.DOTALL | re.IGNORECASE)
_EXP_RE = re.compile(r"EXPLANATION:\s*(.*)", re.DOTALL | re.IGNORECASE)


def _parse_llm_output(raw: str) -> tuple[str, str]:
    """
    Extract (sql, explanation) from the raw LLM response.
    Falls back gracefully if the format is unexpected.
    """
    raw = raw.strip()

    sql_match = _SQL_RE.search(raw)
    exp_match = _EXP_RE.search(raw)

    sql = sql_match.group(1).strip() if sql_match else ""
    explanation = exp_match.group(1).strip() if exp_match else ""

    # If parsing failed, the entire response might just be SQL
    if not sql:
        sql = strip_sql_fences(raw)

    return sql, explanation


# LLM chain factory
def _build_chain(model: str = "llama-3.3-70b-versatile", temperature: float = 0.0):
    """Build and return the LCEL chain: prompt | llm | output_parser."""
    llm = ChatGroq(model=model, temperature=temperature)
    chain = SQL_GENERATION_PROMPT | llm | StrOutputParser()
    return chain


def _build_clarification_chain(model: str = "llama-3.3-70b-versatile"):
    llm = ChatGroq(model=model, temperature=0.5)
    return ERROR_CLARIFICATION_PROMPT | llm | StrOutputParser()


# Query executor
def _execute_sql(sql: str, db_path: str = DB_PATH) -> pd.DataFrame:
    """Run a validated SELECT query and return results as a DataFrame."""
    conn = get_connection(db_path)
    try:
        df = pd.read_sql_query(sql, conn)
    finally:
        conn.close()
    return df


# Main public function
def run_query(
    question: str,
    model: str = "llama-3.3-70b-versatile",
    db_path: str = DB_PATH,
) -> QueryResult:
    """
    Full pipeline:
      question → schema context → LLM → parse → safety check → execute → result

    Always logs the question, generated SQL, and status.
    """
    result = QueryResult(question=question)

    # ── 0. Ensure DB exists ───────────────────────────────────────────────────
    try:
        download_database(db_path)
        schema = get_schema_context(db_path)
    except (sqlite3.Error, OSError) as exc:
        result.status = "db_error"
        result.error = f"Database setup error: {exc}"
        logger.error("DB_SETUP_ERROR | question=%s | error=%s", question, exc)
        return result

    # ── 2. Call LLM chain ─────────────────────────────────────────────────────
    try:
        chain = _build_chain(model=model)
        raw_output = chain.invoke({"schema": schema, "question": question})
    except Exception as exc:
        result.status = "llm_error"
        result.error = f"LLM error: {exc}"
        logger.error("LLM error | question=%s | error=%s", question, exc)
        return result

    # ── 3. Parse LLM output ───────────────────────────────────────────────────
    sql_raw, explanation = _parse_llm_output(raw_output)
    result.explanation = explanation

    # ── 4. Handle CANNOT_ANSWER ───────────────────────────────────────────────
    if "CANNOT_ANSWER" in sql_raw.upper():
        result.status = "cannot_answer"
        try:
            clarification_chain = _build_clarification_chain(model=model)
            result.explanation = clarification_chain.invoke({"question": question})
        except Exception:
            result.explanation = (
                "This question cannot be answered with the Chinook database. "
                "Try asking about artists, albums, tracks, customers, invoices, or sales."
            )
        result.error = result.explanation
        logger.info("CANNOT_ANSWER | question=%s", question)
        return result

    # ── 5. Safety validation ──────────────────────────────────────────────────
    try:
        clean_sql = validate_sql(sql_raw)
    except SafetyError as exc:
        result.status = "safety_blocked"
        result.sql = sql_raw
        result.error = str(exc)
        logger.warning("SAFETY_BLOCKED | question=%s | sql=%s | reason=%s", question, sql_raw, exc)
        return result

    result.sql = clean_sql

    # ── 6. Execute query ──────────────────────────────────────────────────────
    try:
        df = _execute_sql(clean_sql, db_path)
        result.dataframe = df
        result.status = "ok"
        logger.info("OK | question=%s | sql=%s | rows=%d", question, clean_sql, len(df))
    except (sqlite3.Error, pd.errors.DatabaseError, OSError) as exc:
        result.status = "db_error"
        result.error = f"Database error: {exc}"
        logger.error("DB_ERROR | question=%s | sql=%s | error=%s", question, clean_sql, exc)

    return result


if __name__ == "__main__":
    # Quick smoke test
    questions = [
        "How many artists are in the database?",
        "Which 10 artists have generated the most total revenue?",
        "List all customers from Brazil.",
    ]
    for q in questions:
        print(f"\nQ: {q}")
        r = run_query(q)
        print(f"Status : {r.status}")
        print(f"SQL    : {r.sql}")
        print(f"Explain: {r.explanation}")
        if not r.dataframe.empty:
            print(r.dataframe.to_string(index=False))
        if r.error:
            print(f"Error  : {r.error}")
