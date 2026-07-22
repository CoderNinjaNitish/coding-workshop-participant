"""PostgreSQL helpers for the project service."""

import os
from datetime import date, datetime

from psycopg import connect
from psycopg.rows import dict_row

# Module-level PostgreSQL connection for connection pooling across Lambda invocations.
PG_CONN = None


def build_postgres_config() -> str:
    """Build a PostgreSQL connection string from environment variables."""
    return (
        f"host={os.getenv('POSTGRES_HOST', '127.0.0.1')} "
        f"port={os.getenv('POSTGRES_PORT', '5432')} "
        f"user={os.getenv('POSTGRES_USER', 'postgres')} "
        f"password={os.getenv('POSTGRES_PASS', 'postgres123')} "
        f"dbname={os.getenv('POSTGRES_NAME', 'postgres')} "
        f"connect_timeout=15"
    )


def get_postgres_connection(config: str):
    """Return a pooled PostgreSQL connection."""
    global PG_CONN
    try:
        if PG_CONN is None or PG_CONN.closed:
            PG_CONN = connect(config)
        return PG_CONN
    except Exception as exc:
        PG_CONN = None
        raise exc


def get_postgres_version(config: str) -> str:
    """Retrieve the PostgreSQL version string."""
    conn = get_postgres_connection(config)
    with conn.cursor() as cur:
        cur.execute("SELECT version();")
        result = cur.fetchone()
        return result[0] if result else "unknown"


def ensure_projects_table(config: str) -> None:
    """Create the projects table if it does not already exist."""
    conn = get_postgres_connection(config)
    with conn.cursor() as cur:
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS projects (
                id SERIAL PRIMARY KEY,
                name VARCHAR(255) NOT NULL,
                description TEXT,
                status VARCHAR(50) NOT NULL,
                start_date DATE,
                end_date DATE,
                budget NUMERIC(12, 2) NOT NULL DEFAULT 0,
                created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
            );
            """
        )
    conn.commit()


def _serialize_project(row: dict | None) -> dict | None:
    """Convert a database row into a JSON-friendly dictionary."""
    if row is None:
        return None

    serialized = dict(row)
    for field_name in ("start_date", "end_date"):
        value = serialized.get(field_name)
        if isinstance(value, date):
            serialized[field_name] = value.isoformat()
    if isinstance(serialized.get("created_at"), datetime):
        serialized["created_at"] = serialized["created_at"].isoformat()
    if serialized.get("budget") is not None:
        serialized["budget"] = float(serialized["budget"])
    return serialized


def create_project(config: str, project_data: dict) -> dict:
    """Create a new project record."""
    conn = get_postgres_connection(config)
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            INSERT INTO projects (name, description, status, start_date, end_date, budget)
            VALUES (%s, %s, %s, %s, %s, %s)
            RETURNING id, name, description, status, start_date, end_date, budget, created_at;
            """,
            (
                project_data.get("name"),
                project_data.get("description"),
                project_data.get("status"),
                project_data.get("start_date"),
                project_data.get("end_date"),
                project_data.get("budget"),
            ),
        )
        row = cur.fetchone()
    conn.commit()
    return _serialize_project(row)


def get_projects(config: str) -> list[dict]:
    """Return all projects."""
    conn = get_postgres_connection(config)
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            SELECT id, name, description, status, start_date, end_date, budget, created_at
            FROM projects
            ORDER BY created_at DESC;
            """
        )
        rows = cur.fetchall()
    return [_serialize_project(row) for row in rows]


def get_project_by_id(config: str, project_id: int) -> dict | None:
    """Return a single project by id."""
    conn = get_postgres_connection(config)
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            SELECT id, name, description, status, start_date, end_date, budget, created_at
            FROM projects
            WHERE id = %s;
            """,
            (project_id,),
        )
        row = cur.fetchone()
    return _serialize_project(row)


def update_project(config: str, project_id: int, updates: dict) -> dict | None:
    """Update an existing project and return the updated record."""
    conn = get_postgres_connection(config)
    if not updates:
        return get_project_by_id(config, project_id)

    fields = []
    values = []
    for field_name in ("name", "description", "status", "start_date", "end_date", "budget"):
        if field_name in updates:
            fields.append(f"{field_name} = %s")
            values.append(updates[field_name])

    if not fields:
        return get_project_by_id(config, project_id)

    values.append(project_id)
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            f"""
            UPDATE projects
            SET {', '.join(fields)}
            WHERE id = %s
            RETURNING id, name, description, status, start_date, end_date, budget, created_at;
            """,
            values,
        )
        row = cur.fetchone()
    conn.commit()
    return _serialize_project(row)


def delete_project(config: str, project_id: int) -> bool:
    """Delete a project by id."""
    conn = get_postgres_connection(config)
    with conn.cursor() as cur:
        cur.execute("DELETE FROM projects WHERE id = %s;", (project_id,))
        deleted = cur.rowcount > 0
    conn.commit()
    return deleted
