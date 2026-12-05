# Runbook — Corpus RACSO + índice recuperable (`008`)

## Qué es

Fragmentos curados del cap. 8 (teoría / problemas 8.7·8.9·8.11 / resoluciones) con metadatos de obra y páginas. Recuperación léxica en demos; embeddings `text-embedding-3-small` opcionales en classroom.

## PDF

- El PDF completo **no** va a git (`*.pdf` en `.gitignore`).
- Opcional local: `MONTI_CORPUS_PDF_PATH=/ruta/local/...` solo para curación humana.
- El seed usa `apps/api/monti/corpus_data/*.json`.

## Seed

```bash
cd apps/api
source .venv/bin/activate
# Admin HTTP:
# POST /api/admin/corpus/seed  {"replace_active": false}
# o CLI:
export MONTI_DATABASE_URL='sqlite:///./monti.sqlite3'
python -m monti.corpus
```

`replace_active` no borra versiones anteriores; solo actualiza el puntero `current_version_id`.

## Cuándo `rag: true`

Health `rag` pasa a true cuando hay fragmentos activos con versión vigente.  
Forzar off: `MONTI_RAG_READY=false`.  
`generative_tutor` y `generative_voice` siguen en false.

## Consulta

`POST /api/corpus/query` `{ "q": "...", "limit": 5 }`  
- Student: sin cuerpos `resolution`  
- Teacher/admin: incluyen resoluciones con atribución  

## Postgres / pgvector

Migración `d4e5f6a7b8c9` crea tablas; en PostgreSQL intenta `CREATE EXTENSION vector` (vectores JSON siguen válidos si pgvector no está).
