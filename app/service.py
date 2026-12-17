"""Core logic: ingestion, permission-filtered retrieval and grounded answering."""
import hashlib
import time

from pgvector import Vector

from .ingestion import chunk_document

NOT_FOUND = "I couldn't find this in the documents you have access to."

# Applied inside the SQL query, so restricted text never reaches the LLM.
ACCESS_FILTER = """(
    %(is_admin)s
    OR 'general' = ANY(d.departments)
    OR d.departments && %(departments)s::text[]
    OR %(username)s = ANY(d.allowed_users)
)"""


def access_params(user: dict) -> dict:
    return {
        "is_admin": user["role"] == "admin",
        "departments": list(user["departments"]),
        "username": user["username"],
    }


class DuplicateDocument(ValueError):
    pass


class KnowledgeService:
    def __init__(self, pool, provider, settings):
        self.pool, self.provider, self.settings = pool, provider, settings

    def ingest(self, filename, data, departments, uploaded_by, allowed_users=()):
        departments = sorted({d.strip().lower() for d in departments if d.strip()})
        if not departments:
            raise ValueError("At least one department is required")
        digest = hashlib.sha256(data).hexdigest()
        chunks = chunk_document(
            filename, data, self.settings.chunk_size, self.settings.chunk_overlap
        )
        with self.pool.connection() as conn:
            if conn.execute(
                "SELECT 1 FROM documents WHERE content_hash = %s", (digest,)
            ).fetchone():
                raise DuplicateDocument("This exact file is already indexed")

        # Embed before opening the write transaction: it is the slow step.
        vectors = self.provider.embed_documents([c.content for c in chunks])

        with self.pool.connection() as conn:  # commits on success, else rolls back
            row = conn.execute(
                "INSERT INTO documents (filename, content_hash, departments,"
                " allowed_users, uploaded_by) VALUES (%s, %s, %s, %s, %s)"
                " ON CONFLICT (content_hash) DO NOTHING RETURNING id",
                (filename, digest, departments, list(allowed_users), uploaded_by),
            ).fetchone()
            if not row:
                raise DuplicateDocument("This exact file is already indexed")
            with conn.cursor() as cur:
                cur.executemany(
                    "INSERT INTO chunks (document_id, chunk_index, page, content,"
                    " embedding) VALUES (%s, %s, %s, %s, %s)",
                    [(row["id"], c.index, c.page, c.content, Vector(v))
                     for c, v in zip(chunks, vectors, strict=True)],
                )
        return {"id": row["id"], "filename": filename, "chunks": len(chunks)}

    def list_documents(self, user):
        with self.pool.connection() as conn:
            return conn.execute(
                "SELECT d.id, d.filename, d.departments, d.allowed_users, d.uploaded_at"
                f" FROM documents d WHERE {ACCESS_FILTER} ORDER BY d.filename",
                access_params(user),
            ).fetchall()

    def delete_document(self, document_id: int) -> bool:
        with self.pool.connection() as conn:
            return conn.execute(
                "DELETE FROM documents WHERE id = %s", (document_id,)
            ).rowcount > 0

    def retrieve(self, question: str, user: dict, top_k: int | None = None) -> list[dict]:
        params = access_params(user) | {
            "query": Vector(self.provider.embed_query(question)),
            "k": top_k or self.settings.top_k,
        }
        with self.pool.connection() as conn:
            # Keep scanning the HNSW index until enough permitted rows are found.
            conn.execute("SET LOCAL hnsw.iterative_scan = strict_order")
            rows = conn.execute(
                "SELECT c.id AS chunk_id, d.id AS document_id, d.filename, c.page,"
                " c.content, 1 - (c.embedding <=> %(query)s) AS score"
                " FROM chunks c JOIN documents d ON d.id = c.document_id"
                f" WHERE {ACCESS_FILTER}"
                " ORDER BY c.embedding <=> %(query)s LIMIT %(k)s",
                params,
            ).fetchall()
        return [r for r in rows if r["score"] >= self.settings.min_similarity]

    def ask(self, question: str, user: dict) -> dict:
        start = time.perf_counter()
        passages = self.retrieve(question, user)
        answered, text, sources = False, NOT_FOUND, []
        if passages:  # nothing relevant -> refuse without calling the LLM
            result = self.provider.answer(question, passages)
            cited = sorted({n for n in result.cited_sources if 1 <= n <= len(passages)})
            # An answer without a valid citation is not trusted.
            if result.answerable and cited:
                answered, text = True, result.answer
                sources = [
                    {
                        "ref": n,
                        "document_id": passages[n - 1]["document_id"],
                        "filename": passages[n - 1]["filename"],
                        "page": passages[n - 1]["page"],
                        "snippet": passages[n - 1]["content"][:600],
                        "score": round(passages[n - 1]["score"], 3),
                    }
                    for n in cited
                ]
        latency = int((time.perf_counter() - start) * 1000)
        with self.pool.connection() as conn:
            conn.execute(
                "INSERT INTO query_log (username, question, answered, source_ids,"
                " latency_ms) VALUES (%s, %s, %s, %s, %s)",
                (user["username"], question, answered,
                 [s["document_id"] for s in sources], latency),
            )
        return {"answer": text, "answered": answered, "sources": sources,
                "latency_ms": latency}
