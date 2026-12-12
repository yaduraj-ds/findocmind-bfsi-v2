# FinDocMind BFSI v2

Enterprise Retrieval-Augmented Generation (RAG) platform for financial, banking, and regulatory documents, built with **FastAPI**, **Vanilla HTML5/CSS3/JS + Plotly.js**, **Qdrant**, **Redis + Celery**, and **SQLAlchemy**.

## Key Capabilities
- **Grounded BFSI RAG:** Table-aware PDF parsing (`pymupdf4llm`), local `BAAI/bge-small-en-v1.5` embeddings, Qdrant vector search, `FlashRank` reranking, and inline `[DocName, Page X]` citations.
- **Provider-Independent LLM Layer:** Switch between Groq, Gemini API, or local Ollama via `.env` with zero code changes.
- **Zero-Trust RBAC & Governance:** `bcrypt` + JWT auth, 4 BFSI roles, document-level ACL pre-filtering, prompt-injection guardrails, BFSI PII redaction, and immutable audit logs.
- **Operations & Observability:** Async Celery + Redis ingestion, role-scoped Redis cache, RAGAS evaluation benchmarks, and Plotly.js latency/usage dashboards.

## Quick Start (Local Development on Windows `cmd`)

1. **Create virtual environment and install dependencies:**
   ```cmd
   python -m venv .venv
   .venv\Scripts\activate.bat
   copy .env.example .env
   pip install -e ".[dev]"