# Política de retención — piloto MONTI

**Ámbito**: datos del laboratorio virtual en el piloto escolar (SQLite demo o PostgreSQL de aula).  
**Fecha**: 2026-12-05 · Feature `007-modelo-datos-academico-auditoria`

## Qué se retiene

| Recurso | Contenido | Uso |
|---------|-----------|-----|
| Labs | Spec pública + testigo **solo servidor** | Actividad publicada |
| Attempts | Fase, alias, vínculo alumno/matrícula | Sesión de aula |
| Runs / Events | Condiciones y telemetría idempotente | Evidencia de acciones |
| ExplanationTurn | Textos confirmados (1…4000) | Diálogo / comprensión |
| ScoreSnapshot | Criterios + total + versiones + `source` | Historial de emisión MONTI |
| ReviewRecord | Motivo obligatorio + scores opcionales | Auditoría docente |

No se almacena audio en bruto ni grabaciones de voz generativa (health: `generative_voice=false`).

## Qué no se retiene / no se exporta al cliente

- Solución testigo (`private.witness`)
- Contraseñas institucionales (no se importan)
- Secretos OAuth / claves en git

## Exportación (piloto)

- Alumno: `GET /api/attempts/{id}/report` y `report.txt` con su token.
- Docente de alcance: resultados / reportes de lab (`006` aislamiento).
- Admin: catálogo + borrado de intentos de prueba (abajo).

## Borrado de datos de prueba

1. Identificar el `attempt_id` de prueba.
2. Admin autenticado: `DELETE /api/admin/attempts/{attempt_id}` → **204**.
3. Cascade: turns, snapshots, reviews, events, runs del intento. **El lab no se borra.**
4. Lecturas posteriores del intento → **403/404**.

Procedimiento documentado para cumplimiento del piloto; no sustituye políticas institucionales de archivo a largo plazo.

## Revisión

Revisar esta política al cerrar el piloto o al abrir corpus RAG (Oleada C); no mezclar retención pedagógica con embeddings hasta entonces.
