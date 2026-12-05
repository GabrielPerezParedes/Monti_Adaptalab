# Runbook — PostgreSQL de aula + HTTPS (`006`)

**Feature**: `specs/006-postgresql-rls-aula/`  
**Principio**: Google autentica (`005`); roster autoriza; **Postgres persiste** labs/intentos. SQLite queda para demos en un solo equipo.

## Resultado esperado

Checklist “listo para 1 docente + 1–2 estudiantes” con base compartida y app alcanzable por HTTPS (túnel o PaaS).

## 1. Connection string

1. En el proyecto Postgres (p. ej. Supabase → Database → URI) copia la URL.
2. En `apps/api/.env` (nunca en git):

```bash
MONTI_DATABASE_URL=postgresql+psycopg://USER:PASSWORD@HOST:5432/postgres
MONTI_FEATURE_SCHOOL_AUTH=true
# Aula: Google on según runbook-google-workspace.md
# NO uses MONTI_DEV_TEACHER_KEY como login de estudiantes
```

3. `GET /api/health` debe mostrar `storage: postgresql` y `deployment_mode: classroom` (con school auth).

## 2. Migraciones

```bash
cd PG_AdaptaLab-2D/apps/api
source .venv/bin/activate
export MONTI_DATABASE_URL='postgresql+psycopg://…'
alembic upgrade head
```

Incluye revisión opcional RLS defensiva (`b2c3d4e5f6a7`); el aislamiento observable lo garantiza la API + pytest.

## 3. Seed / roster

```bash
export MONTI_ADMIN_LOGIN=…
export MONTI_ADMIN_PASSWORD=…   # ≥10 chars
python -m monti.auth.seed
```

Alta de roster (emails institucionales, **sin** columnas password) vía Admin o API `/api/admin/roster`.

## 4. CORS y OAuth

- `MONTI_CORS_ORIGINS` / `MONTI_PUBLIC_WEB_URL` = origen HTTPS real (no solo localhost en demo colegio).
- Actualizar redirect URIs de Google / Firebase / Supabase Auth al mismo origen.

## 5. HTTPS

Opciones documentadas (elige una):

| Opción | Notas |
|--------|--------|
| Túnel (Cloudflare Tunnel / ngrok) | Rápido para demo; apunta a API+web locales |
| PaaS (Fly, Railway, etc.) | URL estable; configurar secrets en el panel |

Checklist:

- [ ] App abre por `https://…`
- [ ] Health OK con Postgres
- [ ] Login Google (si on) completa y emite Bearer MONTI
- [ ] 1 teacher + 1–2 students en roster activos
- [ ] Lab publicado e intento visibles tras reinicio de API
- [ ] Ningún secreto en el repositorio público

## 6. Honestidad

- Esto **no** valida carga ~30 concurrentes.
- `MONTI_DEV_TEACHER_KEY` no es el camino de aula.

## Evidencia

Registrar en [`validacion-postgres-006.md`](./validacion-postgres-006.md).
