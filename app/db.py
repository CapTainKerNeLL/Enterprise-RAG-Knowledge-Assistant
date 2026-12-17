"""PostgreSQL + pgvector: schema and connection pool."""
import psycopg
from pgvector.psycopg import register_vector
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id            SERIAL PRIMARY KEY,
    username      TEXT UNIQUE NOT NULL,
    password_hash TEXT NOT NULL,
    role          TEXT NOT NULL CHECK (role IN ('admin', 'employee')),
    departments   TEXT[] NOT NULL DEFAULT '{{}}'
);

CREATE TABLE IF NOT EXISTS documents (
    id            SERIAL PRIMARY KEY,
    filename      TEXT NOT NULL,
    content_hash  TEXT UNIQUE NOT NULL,
    departments   TEXT[] NOT NULL,              -- 'general' means every employee
    allowed_users TEXT[] NOT NULL DEFAULT '{{}}', -- extra per-document grants
    uploaded_by   TEXT NOT NULL,
    uploaded_at   TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS chunks (
    id          SERIAL PRIMARY KEY,
    document_id INTEGER NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
    chunk_index INTEGER NOT NULL,
    page        INTEGER,
    content     TEXT NOT NULL,
    embedding   vector({dim}) NOT NULL
);

CREATE INDEX IF NOT EXISTS chunks_embedding_idx
    ON chunks USING hnsw (embedding vector_cosine_ops);
CREATE INDEX IF NOT EXISTS chunks_document_idx ON chunks (document_id);

CREATE TABLE IF NOT EXISTS query_log (
    id         SERIAL PRIMARY KEY,
    username   TEXT NOT NULL,
    question   TEXT NOT NULL,
    answered   BOOLEAN NOT NULL,
    source_ids INTEGER[] NOT NULL DEFAULT '{{}}',
    latency_ms INTEGER NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
"""


def init_db(database_url: str, embedding_dim: int) -> None:
    with psycopg.connect(database_url, autocommit=True) as conn:
        conn.execute("CREATE EXTENSION IF NOT EXISTS vector")
        conn.execute(SCHEMA.format(dim=int(embedding_dim)))
        row = conn.execute(
            "SELECT atttypmod FROM pg_attribute "
            "WHERE attrelid = 'chunks'::regclass AND attname = 'embedding'"
        ).fetchone()
        if row and row[0] != embedding_dim:
            raise RuntimeError(
                f"Database holds {row[0]}-dimension vectors but EMBEDDING_DIM is "
                f"{embedding_dim}. Re-create the database and re-ingest."
            )


def make_pool(database_url: str) -> ConnectionPool:
    def configure(conn):
        register_vector(conn)

    return ConnectionPool(
        database_url,
        min_size=1,
        max_size=10,
        kwargs={"row_factory": dict_row},
        configure=configure,
        open=True,
    )
