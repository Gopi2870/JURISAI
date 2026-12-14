# JURISAI System Architecture

## Overview

JURISAI is organized as a modular Flask application factory (`app.py`) serving REST & SSE endpoints under `/api/*` (aliased to `/api/v1/*` via `_ApiVersionPrefixMiddleware`) alongside modular vanilla ES6 frontend assets (`templates/index.html`, `static/js/`).

```
Client / Nginx (deploy/nginx.conf)
  └── WSGI (wsgi.py / gunicorn.conf.py)
        ├── Middleware: Rate Limiter, Security Headers, Gzip/ETag HTTP Cache, Prometheus Metrics
        ├── Blueprints (routes/):
        │     auth, dashboard, cases, documents, reports, assistant,
        │     knowledge, research, resources, templates, tools, lawyer, admin, docs, health
        ├── Services (services/):
        │     ai_provider, agent_pipeline, hybrid_retriever, citation_verifier, pii_redactor,
        │     case_workflow, doc_diff, doc_exporter, binder_service, limitation_calculator,
        │     cache_service, query_optimizer, task_queue, streaming, rate_limiter, safety_guard
        ├── Multi-Agent Core (orchestrator.py + agents/):
        │     intake_agent, rag_agent, advice_agent, compliance_agent, contract_review_agent,
        │     playbook_agent, triage_agent, document_agent, document_parser_agent,
        │     legal_assistant_agent, report_generator
        └── Persistence (models.py + migrations/):
              SQLAlchemy ORM + Flask-Migrate (Alembic)
```

## Key Architectural Patterns

- **Pluggable AI Execution:** `services/ai_provider.py` and `watsonx_client.py` support live IBM WatsonX (`watsonx`), deterministic testing (`mock`), and automatic circuit-broken `fallback`.
- **Hybrid RAG:** `services/hybrid_retriever.py` splits `KnowledgeDoc` articles into overlapping passage chunks scored with BM25 + TF-IDF cosine similarity and domain/jurisdiction boosts.
- **Query & HTTP Optimization:** `services/query_optimizer.py` eliminates N+1 counts on `/api/cases` and `/api/lawyer/cases` using `GROUP BY` aggregates; `services/cache_service.py` caches KB/template reads with mutation invalidation; `services/http_cache.py` handles gzip (>= 1KB) and ETag `304` responses.
- **Explainability Trace:** `orchestrator.py` records per-agent duration, confidence, and summaries in `Case.agent_trace`.
