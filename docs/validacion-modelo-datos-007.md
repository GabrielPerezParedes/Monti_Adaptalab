# Validación — Modelo de datos académico y auditoría (`007`)

**Fecha**: 2026-12-05  
**Feature**: `specs/007-modelo-datos-academico-auditoria/`  
**Entorno**: SQLite de prueba (`pytest`); sin secretos.

## Quickstart A–E

| Escenario | Resultado | Evidencia |
|-----------|-----------|-----------|
| A Recarga de estado | PASS | `tests/test_attempt_reload.py` |
| B Scores / reviews + motivo | PASS | `tests/test_score_review_audit.py` (422 sin reason; history intacto; pending tras nueva evidencia) |
| C Diálogos / turns | PASS | `tests/test_explanation_turns.py` (orden seq; docente ve; peer 403) |
| D Retención + DELETE admin | PASS | `docs/politica-retencion-piloto.md` + `tests/test_attempt_delete.py` |
| E Regresión aislamiento + health | PASS | **36 passed, 1 skipped**; health `rag`/`generative_tutor`/`generative_voice` = false |

## Residuales

- Postgres/HTTPS reales del autor (runbooks `005`/`006`); no bloquean cierre de modelo en código.
- Dual-read JSON legacy permanece hasta que todos los entornos apliquen migración `c3d4e5f6a7b8`.

## Comando

```bash
cd PG_AdaptaLab-2D/apps/api
source .venv/bin/activate
export MONTI_DATABASE_URL='sqlite:///./monti.sqlite3'
pytest -q
```
