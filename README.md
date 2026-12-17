# Enterprise RAG Knowledge Assistant

Ask questions about company documents and get answers with citations, limited to what you are allowed to see.

## Architecture

```
Streamlit UI ──HTTP──> FastAPI ──> KnowledgeService
                                     ├─ ingestion: PDF/DOCX/TXT → clean → chunk → embed
                                     ├─ retrieval: pgvector cosine search + permission filter (SQL)
                                     └─ answer:    LLM with numbered sources → citation check
                                   PostgreSQL + pgvector (users, documents, chunks, query_log)
```

## Quick start (Docker)

1. `cp .env.example .env`, then set `OPENAI_API_KEY`, `JWT_SECRET` and `POSTGRES_PASSWORD`.
2. `docker compose up --build -d`
3. Load the demo data: `docker compose exec api python -m app.cli seed-demo` (you choose the password)
4. UI: http://localhost:8501 · API docs: http://localhost:8000/docs

| Demo user | Sees |
|---|---|
| admin | everything, can upload/delete and manage users |
| asha (hr) | general documents |
| ravi (engineering) | general + IT security SOP |
| meera (finance) | general + finance report |

Try "What was the total revenue in FY2026?" as `meera`, then as `asha`.

No API key yet? Set `PROVIDER=fake` to run offline. It matches words rather than meaning and quotes the top passage, so use it only to check the plumbing. Start with a fresh database (`docker compose down -v`) when switching providers, because the stored vectors are not compatible.

## Run without Docker

Needs Python 3.11+ and PostgreSQL with pgvector 0.8 or newer. You can start just the database with `docker compose up -d db`.

```bash
python -m venv .venv && source .venv/bin/activate    # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt
python -m app.cli seed-demo
uvicorn app.main:app --reload
streamlit run ui/streamlit_app.py                    # in a second terminal
```

## Tests

Tests use the offline provider and a separate database whose name ends in `_test` (it gets wiped):

```bash
docker compose exec db createdb -U rag rag_test
TEST_DATABASE_URL=postgresql://rag:<password>@localhost:5432/rag_test pytest
```

## Evaluation

`python -m eval.evaluate` (or `docker compose exec api python -m eval.evaluate`) reports retrieval hit rate, MRR, citation accuracy, correct refusals, access leaks, LLM-judged faithfulness and relevance, and p50/p95 latency. Edit `eval/questions.jsonl` to match your own documents. The sample set has 10 questions, so treat it as a smoke test; use 50 or more for a report. The judge is the same model that answers, so spot-check its scores by hand.

## Design decisions

- **Permissions are enforced in the SQL query**, so restricted text is never retrieved or sent to the LLM.
- **Two refusal layers:** nothing above `MIN_SIMILARITY` means no LLM call; an answer without a valid citation is discarded. These reduce hallucination but do not prove every sentence is supported, which is why faithfulness is evaluated.
- **Plain SQL for retrieval** (not LangChain's vector store) keeps the access filter explicit. LangChain handles splitting and the OpenAI calls.
- **Tuning:** adjust `MIN_SIMILARITY`, `TOP_K`, `chunk_size` using the evaluation results.

## Before real production use

Add HTTPS, single sign-on, login rate limiting, user update/disable endpoints, schema migrations, background ingestion for large files, OCR for scanned PDFs, and check your data policy before sending document text to OpenAI.
