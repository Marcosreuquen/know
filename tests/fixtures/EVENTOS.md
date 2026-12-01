# Catálogo de eventos de ejemplo

> Fixture sintético — no es el catálogo real de ningún sistema.

## Top eventos por alcance (fan-out)

| Evento / Exchange | # Consumidores | # Publicadores |
|---|---|---|
| `widget-created` | 2 | 1 |

## Catálogo completo

### `widget-created`

- **Publica**: `widget-catalog-ms`
- **Consume**: `widget-inventory-ms`, `widget-search-indexer`

### `widget-deleted`  ·  _catálogo_

- **Publica**: `widget-catalog-ms`
- **Consume**: `widget-search-indexer`
