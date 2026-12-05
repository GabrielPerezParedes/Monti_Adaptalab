# Continuar con Speckit — guía operativa

**Actualizado**: 2026-12-05  
**Estado**: Oleada B **cerrada en código** (`001`/`005`/`006`/`007`). **Siguiente:** `nueva-rama` / PR de `007`, luego Oleada C (corpus RAG) solo cuando toque. Residual: Postgres/HTTPS reales.

## Mapa rápido (canónico → carpeta en este repo)

| Ítem en `secuencia-features-speckit.md` | Carpeta Speckit | Estado |
|---|---|---|
| Slice local + IdP + Postgres de `004-supabase-auth-…` | `specs/001` + `005` + `006` | **Hecho** |
| `001-alcance-mvp-…` | `specs/002-…` + [`alcance-mvp.md`](./alcance-mvp.md) | **Hecho** |
| `002-cierre-integracion…` | `specs/003-…` | **Hecho** |
| `003-validacion-docente…` | `specs/004-…` | **Hecho** |
| `005-modelo-datos-academico-y-auditoria` | `specs/007-modelo-datos-academico-auditoria/` | **Implementado** → nueva-rama / PR |
| Corpus RAG (Oleada C) | `specs/008-…` (cuando toque) | Pendiente |

## Cierre de Oleada B

```text
✅ 006 Postgres + aislamiento (+ PR)
✅ 007 Modelo académico + auditoría (implement)
→ nueva-rama / PR → Oleada B cerrada formalmente
→ Oleada C = corpus RAG (solo después)
```

## Ahora

**Siguiente comando:** `/nueva-rama` (o PR) para publicar `007`  
Retención: [`politica-retencion-piloto.md`](./politica-retencion-piloto.md) · validación: [`validacion-modelo-datos-007.md`](./validacion-modelo-datos-007.md)

## Qué no abrir todavía

- Corpus RAG / tutor LLM / voz generativa  
- Importar contraseñas del colegio  
- Carga formal ~30  
