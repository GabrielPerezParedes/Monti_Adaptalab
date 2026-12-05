# Validación — Corpus RACSO + índice (`008`)

**Fecha**: 2026-12-05  
**Feature**: `specs/008-corpus-racso-cap8-rag/`  
**Entorno**: SQLite pytest; sin secretos ni PDF. Suite completa: **43 passed, 1 skipped**.

## Quickstart A–E

| Escenario | Resultado | Evidencia |
|-----------|-----------|-----------|
| A Atribución + OCR 8.8 | PASS | `test_corpus_retrieval.py` |
| B Versiones / 422 / ACL admin | PASS | `test_corpus_versions.py` |
| C Resoluciones diferenciadas | PASS | `test_corpus_access.py` |
| D Health honesty + lab paramétrico | PASS | `test_corpus_health.py` |
| E Banco ≥80 % | PASS | `test_eval_bank_hit_rate` |

## Residuales

- Embeddings reales / pgvector en Supabase: opcional classroom (runbook).
- Merge GitHub PRs #4/#5 si aún abiertos.
- Textos del corpus son notas pedagógicas curadas con metadatos de página (PDF maestro fuera de git).

## Comando

```bash
cd PG_AdaptaLab-2D/apps/api
pytest -q tests/test_corpus_*.py
```
