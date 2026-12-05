# Validación — PostgreSQL de aula (`006`)

**Fecha**: 2026-11-24  
**Feature**: `specs/006-postgresql-rls-aula/`  
**Entorno**: API local SQLite + pytest; Postgres real = residual operativo (runbook)

## Escenarios quickstart

| Escenario | Resultado | Notas |
|-----------|----------|-------|
| A. Modo local SQLite | **Pass** | `test_postgres_persistence` + suite; health `storage=sqlite` |
| B. Postgres compartido | **Dry-run / gated** | skip sin `MONTI_TEST_DATABASE_URL`; runbook `alembic upgrade` |
| C. Aislamiento student/teacher | **Pass** | `test_isolation_student.py`, `test_isolation_teacher.py` |
| D. HTTPS | **Dry-run** | Runbook con túnel/PaaS; sin túnel en CI |
| E. Honestidad | **Pass** | Sin afirmar carga 30; teacher key no es camino aula |

## Residuales

- Ejecutar B/D con proyecto Postgres + HTTPS cuando el autor configure secretos.
- Políticas RLS finas por `app.user_id` (hoy: RLS enabled + policy servicio; filtros API son la fuente de verdad).

## Conclusión

Implementación `006` **cerrada a nivel código + tests SQLite + runbook**. Persistencia Postgres end-to-end y HTTPS real = operación del autor.
