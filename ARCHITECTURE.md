# FinDocMind BFSI — System Architecture

## Overview
FinDocMind BFSI v2 is a decoupled, zero-trust enterprise RAG platform designed for banking, financial services, and insurance (BFSI) document intelligence.

## Layered Architecture
1. **Presentation Layer (`frontend/`)**
   - Pure HTML5, CSS3, Vanilla JavaScript (ES Modules), and Plotly.js.
   - Communicates exclusively via `/api/v1/*` REST endpoints and Server-Sent Events (SSE) for real-time token streaming.
   - Enforces role-aware navigation and JWT token management in `frontend/js/auth.js`.

2. **API Layer (`backend/`)**
   - FastAPI routers separated by domain: `auth`, `documents`, `chat`, `ingestion`, `evaluation`, `governance`, and `analytics`.
   - `backend/dependencies.py` validates JWT bearer tokens and enforces RBAC permissions via `require_permission(...)`, automatically recording denied attempts in `audit_logs`.

3. **Core RAG Engine (`core/`)**
   - `ingestion.py`: Table-preserving PDF extraction (`pymupdf4llm`) + `tiktoken` chunking with page and ACL metadata.
   - `embeddings.py`: Abstract `EmbeddingProvider` interface (defaulting to local `BAAI/bge-small-en-v1.5`).
   - `vector_store.py`: Abstract `VectorStore` interface implemented for Qdrant with mandatory `allowed_roles` payload pre-filtering and `FlashRank` cross-encoder reranking.
   - `generation.py`: Provider-independent OpenAI-compatible client supporting Groq, Gemini API, and Ollama via `.env` configuration.
   - `pipeline.py`: Central orchestrator combining guardrails, role-scoped caching, retrieval, generation, and telemetry.

4. **Enterprise Hardening & Ops (`phases/`)**
   - `phase2_async/`: Celery + Redis asynchronous PDF ingestion with database-backed job tracking.
   - `phase3_hard/`: Prompt-injection detection, BFSI PII redaction (PAN, Aadhaar, cards, phone, email), role-scoped Redis caching with write invalidation, and RAGAS quality evaluation.
   - `phase4_obs/`: Query latency, token usage, cache hit rate, and dashboard telemetry.

5. **Persistence Layer**
   - SQLAlchemy 2.0 ORM (`users`, `documents`, `audit_logs`, `ingestion_jobs`, `query_metrics`, `evaluation_runs`).
   - Defaults to SQLite (WAL mode) for local development and switches to PostgreSQL by updating `DATABASE_URL`.

## Zero-Trust RBAC Flow
1. Every document is classified as `public`, `internal`, `restricted`, or `confidential` and mapped to explicit `allowed_roles`.
2. During retrieval, Qdrant executes a mandatory pre-filter (`allowed_roles` contains `user.role`) before similarity scoring and reranking.
3. Cache keys include `user.role` to prevent cross-role data leakage, and all document writes invalidate the RAG cache.