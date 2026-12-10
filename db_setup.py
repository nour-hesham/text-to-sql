"""
db_setup.py
-----------
Handles:
  - Downloading the Chinook SQLite database (if not already present)
  - Verifying the database loads correctly
  - Extracting a compact schema context string for LLM prompts
"""

import os
from pathlib import Path
import sqlite3
import urllib.request

# Constants
DB_URL = (
    "https://github.com/lerocha/chinook-database/raw/master/"
    "ChinookDatabase/DataSources/Chinook_Sqlite.sqlite"
)
DB_PATH = str(Path(__file__).resolve().parent / "data" / "chinook.sqlite")

# Download
def download_database(path: str = DB_PATH, url: str = DB_URL) -> str:
    """Download Chinook SQLite file if it doesn't exist. Returns local path."""
    if not os.path.exists(path):
        print(f"[db_setup] Downloading Chinook database from {url} …")
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        urllib.request.urlretrieve(url, path)
        print(f"[db_setup] Saved to {path}")
    else:
        print(f"[db_setup] Database already exists at {path}")
    return path


# Connection
def get_connection(path: str = DB_PATH) -> sqlite3.Connection:
    """Return a read-only SQLite connection."""
    if not os.path.exists(path):
        download_database(path)
    conn = sqlite3.connect(Path(path).resolve().as_uri() + "?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    return conn


# Schema Extraction
_SCHEMA_CACHE: dict[str, str] = {}


def get_schema_context(path: str = DB_PATH) -> str:
    """
    Return a compact, human-readable schema string describing all 11 Chinook
    tables. Cached after first call so we don't hit the DB on every request.
    """
    cache_key = str(Path(path).resolve())
    if cache_key in _SCHEMA_CACHE:
        return _SCHEMA_CACHE[cache_key]

    conn = get_connection(path)
    cursor = conn.cursor()

    # Get all table names
    cursor.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name;")
    tables = [row[0] for row in cursor.fetchall()]

    lines: list[str] = ["### Chinook Database Schema\n"]

    for table in tables:
        cursor.execute(f"PRAGMA table_info({table});")
        columns = cursor.fetchall()

        col_defs = []
        for col in columns:
            pk_marker = " [PK]" if col["pk"] else ""
            not_null  = " NOT NULL" if col["notnull"] else ""
            col_defs.append(f"  {col['name']} {col['type']}{pk_marker}{not_null}")

        lines.append(f"Table: {table}")
        lines.append("\n".join(col_defs))
        lines.append("")

    # Append key relationships as a note block
    lines.append(
        "### Key Relationships\n"
        "- Artist(ArtistId) → Album(ArtistId)\n"
        "- Album(AlbumId) → Track(AlbumId)\n"
        "- Track(GenreId) → Genre(GenreId)\n"
        "- Track(MediaTypeId) → MediaType(MediaTypeId)\n"
        "- PlaylistTrack(PlaylistId) → Playlist(PlaylistId)\n"
        "- PlaylistTrack(TrackId) → Track(TrackId)\n"
        "- Invoice(CustomerId) → Customer(CustomerId)\n"
        "- InvoiceLine(InvoiceId) → Invoice(InvoiceId)\n"
        "- InvoiceLine(TrackId) → Track(TrackId)\n"
        "- Customer(SupportRepId) → Employee(EmployeeId)\n"
        "- Employee(ReportsTo) → Employee(EmployeeId)  [self-referencing org chart]\n"
    )

    conn.close()
    _SCHEMA_CACHE[cache_key] = "\n".join(lines)
    return _SCHEMA_CACHE[cache_key]


# Quick sanity check
def verify_database(path: str = DB_PATH) -> dict:
    """Return row counts for key tables to confirm the DB loaded correctly."""
    conn = get_connection(path)
    cursor = conn.cursor()
    counts = {}
    for table in ["Artist", "Album", "Track", "Customer", "Invoice", "InvoiceLine"]:
        cursor.execute(f"SELECT COUNT(*) FROM {table};")
        counts[table] = cursor.fetchone()[0]
    conn.close()
    return counts


if __name__ == "__main__":
    download_database()
    print(verify_database())
    print(get_schema_context())
