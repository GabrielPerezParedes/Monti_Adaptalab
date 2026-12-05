# Continuar con Speckit — guía operativa

**Actualizado**: 2026-11-24  
**Estado**: Oleada A + IdP Google (`005`) + **Postgres/aislamiento (`006`)** hechos (código + tests + runbook). Residual: Postgres/HTTPS reales en entorno del autor. Siguiente Oleada B: modelo académico (`007-…`).

## Mapa rápido (canónico → carpeta en este repo)

| Ítem en `secuencia-features-speckit.md` | Carpeta Speckit | Estado |
|---|---|---|
| (slice local de) `004-supabase-auth-…` | `specs/001-school-auth-roles/` | Hecho (SQLite) |
| `001-alcance-mvp-y-reconciliacion-perfil` | `specs/002-alcance-mvp-y-reconciliacion-perfil/` + [`docs/alcance-mvp.md`](./alcance-mvp.md) | **Hecho** |
| `002-cierre-integracion-tecnica-visual` | `specs/003-cierre-integracion-tecnica-visual/` | **Hecho** |
| `003-validacion-docente-rubrica-y-politica` | `specs/004-validacion-docente-rubrica-y-politica/` | **Hecho** |
| IdP Google Workspace (parte de canónico `004`) | `specs/005-google-workspace-login/` | **Hecho** |
| Resto Postgres/RLS/HTTPS de canónico `004` | `specs/006-postgresql-rls-aula/` | **Hecho** — `docs/runbook-postgres-aula.md` + `validacion-postgres-006.md` |
| Modelo académico + auditoría (canónico `005`) | `specs/007-…` (siguiente Oleada B) | **Siguiente specify** |

## Para qué es PostgreSQL (una frase)

**Guardar y compartir** los datos del aula (usuarios, roster, labs, intentos, eventos) entre reinicios y máquinas. Google autentica; el roster autoriza; Postgres **persiste**. SQLite sigue solo para demos en un equipo.

## Cierre de Oleada B (cómo seguimos)

```text
1. 006 Postgres + aislamiento + runbook HTTPS
   /speckit-tasks → /speckit-implement → nueva-rama
2. 007 Modelo académico + auditoría (canónico 005-modelo-datos…)
   specify → plan → tasks → implement → nueva-rama
3. (Operativo) OAuth real 1–2 cuentas si aún falta
→ Oleada B cerrada → recién entonces Oleada C (corpus RAG)
```

## Flujo por feature

1. `/speckit-specify` → 2. `/speckit-clarify` (si hace falta) → 3. `/speckit-plan`  
4. `/speckit-tasks` → 5. `/speckit-implement` → 6. skill `nueva-rama`

### Ahora

**Siguiente:** skill `nueva-rama` para PR de `006`, o `/speckit-specify` del modelo académico (`007-…`).  
Runbook Postgres: [`docs/runbook-postgres-aula.md`](./runbook-postgres-aula.md).

## Qué no abrir todavía

- Importar contraseñas del colegio  
- Corpus RAG / tutor LLM / voz generativa  
- Concurrencia 30 / piloto formal completo  
