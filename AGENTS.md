# URL Shortener

Guía para agentes de código que trabajen en este repositorio. Leerla completa antes de modificar código. Si el código y este archivo difieren, actualizar el que esté desactualizado; no ignorar la diferencia.

## Qué es

Servicio HTTP que acorta URLs largas, redirige del código corto a la URL original y cuenta clics. Proyecto de práctica: el foco es desarrollar el sistema y empaquetarlo con Docker.

## Alcance v1

- Crear enlace corto (`POST /api/links`) con expiración opcional.
- Redirigir (`GET /{code}`) con 302 y contar el clic.
- Consultar metadatos de un enlace (`GET /api/links/{code}`).
- Healthcheck (`GET /healthz`) que verifica la DB.
- Dockerizar: `Dockerfile` para la app + `compose.yml` con app y PostgreSQL.

Fuera de alcance (no implementar sin pedirlo): autenticación/usuarios, alias personalizados, panel web, analytics por clic (referrer/UA), rate limiting, edición/borrado, caché.

## Stack

- Python 3.12, FastAPI, Uvicorn
- SQLAlchemy 2 + Alembic
- PostgreSQL 16
- pytest
- Docker + Docker Compose

## Estructura objetivo

```
app/
  main.py      # app FastAPI, rutas, /healthz
  config.py    # settings desde variables de entorno
  db.py        # engine y sesión
  models.py    # modelo Link
  schemas.py   # Pydantic request/response
  service.py   # lógica: validar URL, generar código, crear, resolver
  routes.py    # handlers HTTP
migrations/    # Alembic
tests/
Dockerfile
.dockerignore
compose.yml
.env.example
requirements.txt
```

## Arquitectura

- `routes.py` solo orquesta HTTP; no contiene reglas de negocio.
- `service.py` no conoce HTTP ni FastAPI; recibe y devuelve datos.
- Toda validación de entrada vive en `schemas.py` (Pydantic).
- Configuración solo por variables de entorno (`app/config.py`). Nunca hardcodear URLs ni credenciales.

## Modelo de datos

Tabla `links`:

| Columna | Tipo | Notas |
|---|---|---|
| `code` | `TEXT` PK | 7 caracteres base62, único |
| `target_url` | `TEXT` NOT NULL | URL original validada |
| `created_at` | `TIMESTAMPTZ` NOT NULL | default `now()` |
| `expires_at` | `TIMESTAMPTZ` NULL | opcional |
| `click_count` | `BIGINT` NOT NULL | default 0 |

## Reglas de negocio

- URL válida: esquema `http` o `https` únicamente, host no vacío, sin espacios ni caracteres de control, largo máximo 2048. Nunca hacer `fetch` a la URL destino.
- Código: 7 chars `[a-zA-Z0-9]` generados con `secrets.choice`. La unicidad la garantiza `UNIQUE` en DB; reintentar hasta 3 veces ante colisión.
- Redirección: `302 Found` (no 301: evita caché del navegador).
- Resolver + expirar + contar en una sola sentencia atómica:
  `UPDATE ... SET click_count = click_count + 1 WHERE code = $1 AND (expires_at IS NULL OR expires_at > now()) RETURNING target_url`
- Código inexistente → `404`; código expirado → `410 Gone`.
- `/healthz` ejecuta `SELECT 1`; devuelve 503 si la DB no responde.

## API

| Método | Ruta | Respuesta |
|---|---|---|
| POST | `/api/links` | 201 `{code, short_url, target_url, created_at, expires_at}`; 422 URL inválida |
| GET | `/{code}` | 302 `Location: target_url`; 404; 410 |
| GET | `/api/links/{code}` | 200 `{code, target_url, click_count, created_at, expires_at}`; 404 |
| GET | `/healthz` | 200 `{"status":"ok"}`; 503 |

`short_url = BASE_URL + "/" + code`.

## Variables de entorno

| Variable | Ejemplo | Uso |
|---|---|---|
| `DATABASE_URL` | `postgresql+psycopg://app:app@db:5432/app` | conexión a PostgreSQL |
| `BASE_URL` | `http://localhost:8080` | base de la URL corta |

`.env.example` se versiona; `.env` no.

## Comandos

```bash
# Dependencias
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

# Tests
pytest

# DB de desarrollo mientras se programa (antes de compose)
docker run -d --name shortener-db -p 5432:5432 \
  -e POSTGRES_USER=app -e POSTGRES_PASSWORD=app -e POSTGRES_DB=app \
  -v shortener_pgdata:/var/lib/postgresql/data postgres:16

# App en local
uvicorn app.main:app --reload --port 8000

# Imagen
docker build -t url-shortener .

# Stack completo
docker compose up -d --build
docker compose logs -f app
docker compose restart
docker compose down
```

## Reglas de Docker

- `Dockerfile`: base `python:3.12-slim`; copiar `requirements.txt` e instalar dependencias antes de copiar el código (aprovechar caché de capas).
- Correr como usuario no root.
- `.dockerignore`: `.venv`, `.git`, `__pycache__`, `.pytest_cache`, `.env`.
- Sin secretos ni `.env` dentro de la imagen.
- `compose.yml`: servicios `app` y `db`; volumen para datos de Postgres; `healthcheck` con `pg_isready`; `app` espera `condition: service_healthy`; puerto host `8080` → contenedor `8000`.
- `uvicorn --host 0.0.0.0` dentro del contenedor.

## Criterios de aceptación

- [ ] `POST /api/links` con URL válida devuelve 201 y `short_url` usable.
- [ ] URL inválida (`ftp://`, `javascript:`, texto) devuelve 422.
- [ ] `GET /{code}` redirige 302 a la URL original.
- [ ] Código desconocido → 404; expirado → 410.
- [ ] Cada redirección incrementa `click_count`.
- [ ] `GET /api/links/{code}` devuelve el contador actualizado.
- [ ] `GET /healthz` responde 200 con DB arriba y 503 con DB caída.
- [ ] `docker compose up -d --build` levanta todo desde cero.
- [ ] `docker compose restart` conserva enlaces y contadores.
- [ ] La imagen corre como usuario no root y no contiene `.env`.

## Reglas para agentes

- No agregar features fuera de alcance sin pedirlo.
- Cambios pequeños y enfocados; seguir la estructura y convenciones existentes.
- Correr `pytest` antes de dar una tarea por terminada.
- Si un cambio toca el contrato de la API o el esquema, actualizar este archivo.
- No commitear `.env`, credenciales ni artefactos (`.venv`, `__pycache__`).
- Antes de escribir código, leer los archivos que el cambio toca y sus llamadores.

## Estado

v1 implementada y verificada (tests + Docker Compose). La imagen aplica `alembic upgrade head` al arrancar. Los tests usan la base `app_test` en PostgreSQL local (`TEST_DATABASE_URL`, por defecto `postgresql+psycopg://app:app@localhost:5432/app_test`; el comando de DB de desarrollo de arriba expone 5432) y aplican la migración Alembic sobre ella.
