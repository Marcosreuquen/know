# widget-catalog-ms
> Versión: (ms) | Última actualización: 01-01-2026

Microservicio de **catálogo de widgets** de ejemplo. Expone el listado de widgets
disponibles por canal, usado por el buscador del showcase.

---

## Trazabilidad del documento
- **Generado con**: `fixture-generator` · **Skill version**: `0.0.0` · **LLM**: `n/a`

---

## Posición en el sistema
- **Me llaman**: showcase-frontend (HTTP `v1/widgets`)
- **Llamo a**: widget-inventory-ms

---

## Stack
- Node.js + NestJS · MongoDB · Puerto 3001

---

## HTTP API
| Método | Endpoint | Descripción |
|--------|----------|-------------|
| `GET` | `/v1/widgets` | Lista widgets disponibles |

---

## Setup local
```bash
npm install && npm run start:dev
```

---

## Notas especiales
- Servicio de ejemplo para fixtures de test, no forma parte de ningún corpus real.
