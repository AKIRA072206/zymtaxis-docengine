# Zymtaxis DocEngine

MVP interno para **Zymtaxis Tech Solutions** (equipo de 4 personas): generación documental, cartera operativa de negocios, despliegues, cobros y egresos a colaboradores. El motor está separado del cliente (`Business`) y del emisor (`IssuerProfile`) para poder reutilizarse con otros negocios sin refactorizar el núcleo.

> Todos los documentos del MVP son **no fiscales / control interno**. Los PDF se guardan junto con un snapshot inmutable y un hash SHA-256.

## 1. Stack elegido: Opción B (Python)

Se eligió **Python end-to-end** porque el dominio tiene muchas reglas de dinero, correlativos y snapshots y Pydantic permite validarlas en un solo idioma:

- **FastAPI + Jinja2**: aplicación web SSR, formularios y vistas A4.
- **SQLAlchemy 2.0 + Alembic**: ORM, relaciones, índices y migraciones portables a SQLite/PostgreSQL.
- **Pydantic 2**: schemas de entrada y validaciones en los límites de la aplicación.
- **WeasyPrint**: adaptador preferido HTML/CSS → PDF A4 cuando el host tiene cairo/pango.
- **ReportLab**: adaptador de respaldo pure-Python para containers mínimos y CI. El adaptador `auto` intenta WeasyPrint y cae a ReportLab sin cambiar casos de uso ni modelos.
- **SQLite local / PostgreSQL producción** mediante `DATABASE_URL`.
- **Autenticación propia mínima**: usuarios en DB con PBKDF2-HMAC-SHA256, cookie de sesión HMAC HttpOnly y protección CSRF en formularios.

La interfaz no depende de un frontend SPA: las vistas son servidores renderizados, fáciles de auditar para un equipo pequeño y desplegables con un solo proceso Uvicorn.

## 2. Árbol de archivos

```text
zymtaxis-docengine/
├── alembic.ini
├── alembic/
│   ├── env.py                         # inyecta DATABASE_URL desde la configuración
│   └── versions/
│       ├── 0001_initial.py            # schema inicial + índices + FK + uniques
│       ├── 0002_deployment_telemetry.py # claves, heartbeats y eventos
│       └── 0003_users.py              # usuarios internos
├── docengine/
│   ├── config.py                      # configuración 12-factor / .env + guardas de producción
│   ├── cli.py                         # crear usuarios y cambiar contraseñas
│   ├── domain/                        # reglas puras, sin framework
│   │   ├── entities.py                # invariantes de entidades
│   │   ├── enums.py                   # tipos, estados, prefijos
│   │   ├── money.py                   # formato VE, USD↔VES, importes en palabras
│   │   ├── correlative.py             # PREFIJO-AÑO-0001
│   │   ├── clock.py                   # fecha local configurable (America/Caracas)
│   │   └── validators.py              # RIF (formato), email y teléfono
│   ├── application/
│   │   ├── auth.py                    # hash de contraseñas, login y bootstrap admin
│   │   ├── schemas.py                 # schemas Pydantic de entrada
│   │   ├── use_cases.py               # crear negocio, draft, emitir, pago, anular
│   │   ├── snapshot.py                # snapshot congelado + SHA-256
│   │   ├── financials.py              # cobrado/pendiente/vencido/mensualidades
│   │   ├── telemetry.py               # rotación segura y telemetría de despliegues
│   │   └── ports.py                   # puerto del adaptador PDF
│   ├── infrastructure/
│   │   ├── models.py                  # SQLAlchemy 2.0
│   │   ├── database.py                # engine + sesiones
│   │   ├── repositories.py            # consultas centralizadas
│   │   ├── templates.py               # DSL JSON de las 5 plantillas v1
│   │   ├── branding.py                # marca obsidiana/oró sin duplicados
│   │   ├── html_renderer.py           # Jinja2 A4
│   │   ├── html_templates/
│   │   │   ├── document.html          # recibo, cotización, constancia y egreso
│   │   │   └── methodology.html       # cinco fases y cinco cláusulas
│   │   ├── pdf_adapters.py            # WeasyPrint / ReportLab / auto
│   │   └── seed.py                    # datos realistas + telemetría demo + PDFs
│   └── presentation/
│       ├── app.py                     # rutas FastAPI + API JSON pequeña + lifespan
│       ├── forms.py                   # formularios → Pydantic
│       ├── security.py                # middleware de sesión, CSRF y cookies
│       ├── templates/                 # login, cartera, detalle, generador, historial, egresos y monitoreo
│       └── static/                    # CSS, JS, polling de 5 s y logo SVG
├── tests/                             # pruebas unitarias/integración
├── data/                              # DB local y PDFs (ignorado por Git)
├── requirements.txt
├── pyproject.toml
├── LICENSE                            # MIT
├── .env.example
├── Dockerfile
└── docker-compose.yml                 # PostgreSQL + migración one-shot + aplicación
```

## 3. Ejecutar el MVP local

Requiere Python 3.11+ (probado con Python 3.13).

```bash
cd zymtaxis-docengine
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env

# Arranque rápido: create_all + seed demo + admin inicial si la base está vacía.
uvicorn docengine.presentation.app:app --host 127.0.0.1 --port 8000
```

Abrir `http://127.0.0.1:8000` e iniciar sesión. Con `.env.example`, el usuario inicial es `admin` y la contraseña `change-this-admin-password`; cámbiala antes de salir de local. La base local queda en `data/docengine.db` y los PDF en `data/pdfs/`.

El admin inicial se crea solo cuando la tabla `users` está vacía y existen `ADMIN_USERNAME`/`ADMIN_PASSWORD`. Si no hay usuarios ni credenciales, el arranque falla con un mensaje explícito para evitar dejar la app inaccesible. Para crear más usuarios o rotar contraseñas:

```bash
python -m docengine.cli create-user ana
python -m docengine.cli reset-password ana
# También acepta --password, pero es preferible la entrada interactiva.
```

Para usar explícitamente las migraciones en lugar de `create_all`:

```bash
alembic upgrade head
# o configurar RUN_MIGRATIONS=true en .env
```

`alembic.ini` no contiene URL de base de datos: `alembic/env.py` inyecta `DATABASE_URL` desde la configuración. Para producción se exige `CREATE_TABLES=false`, `SEED_ON_START=false`, `SECRET_KEY` de 32+ caracteres y contraseña de base de datos de 12+ caracteres (ver `Settings` en `docengine/config.py`).

Seed manual (útil para demos; `--reset` borra los datos de la base local):

```bash
python -m docengine.infrastructure.seed
python -m docengine.infrastructure.seed --reset
```

### Pruebas

```bash
python -m pytest
```

La suite cubre formato/conversión de moneda, importes en palabras, correlativos, hash y tampering de snapshots, inmutabilidad al cambiar la versión de plantilla, pagos, separación de egresos, validaciones de fecha/RIF, login/sesión/CSRF, bootstrap de admin, guardas de producción y autenticación/heartbeats/logs/estado de telemetría.

## 4. Flujos disponibles

0. **Acceso**: login con usuario/contraseña, cookie de sesión firmada (HMAC-SHA256, HttpOnly, SameSite=Lax, expiración configurable) y logout. Todas las rutas HTML y la API JSON privada exigen sesión; los formularios `POST` exigen token CSRF. `/health` es público y `/api/telemetry/*` usa `X-Deployment-Key`.
1. **Cartera / CRM**: tabla con negocio, RIF, sistemas, modalidad, estado de pago, último documento y acciones rápidas. Filtros por texto, estado y pago.
2. **Ficha de negocio**: contacto, despliegues, cobrado vs. pendiente, mensualidades, documentos y pagos.
3. **Generador**: emisor, negocio, despliegue, tipo y versión de plantilla; líneas dinámicas; total y conversión USD↔VES; correlativo sugerido; vista previa A4.
4. **Emitir**: crea el borrador, genera el PDF, congela el snapshot, registra hash y auditoría. Reemitir un documento ya emitido es idempotente.
5. **Pagos**: registro inbound vinculado a un documento/negocio; marca el documento como pagado.
6. **Egresos**: tipo `payout`, sin negocio cliente, con dirección `outbound` y vista independiente en `/egresos`.
7. **Historial**: documentos, movimientos y `audit_logs` con diff JSON.
8. **Monitoreo** (`/monitoreo`): tarjetas de sistemas, heartbeat, versión, modalidad y feed filtrable por nivel/despliegue. El navegador pide `DEPLOYMENT_KEY` una vez y la envía en `X-Deployment-Key`; no la guarda en la URL ni en el HTML. El panel consulta `/api/telemetry/state` cada 5 segundos, sin WebSockets ni Redis.

### Probar telemetría con curl

Con el servidor en `http://localhost:8000` y una clave generada desde **Rotar clave** en la ficha del negocio:

```bash
BASE=http://localhost:8000
KEY='pega_aqui_la_clave_mostrada_una_sola_vez'

curl "$BASE/api/telemetry/state"                         # 401 sin clave
curl -H "X-Deployment-Key: $KEY" "$BASE/api/telemetry/state"
curl -X POST "$BASE/api/telemetry/heartbeat" \
  -H "X-Deployment-Key: $KEY" -H 'Content-Type: application/json' \
  -d '{"app_version":"1.4.2","status":"online","metadata":{"source":"manual"}}'
curl -X POST "$BASE/api/telemetry/logs" \
  -H "X-Deployment-Key: $KEY" -H 'Content-Type: application/json' \
  -d '{"level":"info","event_type":"manual_check","message":"Verificación manual"}'
```

El seed demo usa `demo-zymtaxis-key` únicamente para la base desechable; rotarlo antes de uso real y nunca habilitar el seed en producción (la configuración de producción lo rechaza). La clave plaintext se muestra una sola vez junto con `DOCENGINE_URL` y `DEPLOYMENT_KEY`; la base solo conserva SHA-256.

Estado de pago derivado (no se duplica en la base): `al_dia` si no hay documentos abiertos; `pendiente` si existen documentos abiertos recientes; `vencido` si algún documento abierto tiene más de 30 días. Las fechas operativas usan `APP_TIMEZONE` (por defecto `America/Caracas`) para evitar cambios de día por el rollover UTC.

## 5. Modelo y correlativos

Las tablas son `issuer_profiles`, `businesses`, `deployments`, `deployment_events`, `document_templates`, `documents`, `payments`, `users` y `audit_logs`. Las migraciones incluyen FK, índices y:

- `uq_business_issuer_tax`: un RIF por emisor.
- `uq_template_code_version`: una versión única por código.
- `uq_document_type_year_sequence`: correlativo único por tipo/año/secuencia.
- `correlative` unique como protección adicional.

Formato: `REC-2026-0001`, `QUO-2026-0001`, `PAY-2026-0001`, etc. El año se toma de la fecha de emisión elegida en el formulario.

## 6. Plantillas versionadas e inmutabilidad

Cada fila de `document_templates` contiene `code`, `version` y `schema_json` (fields, sections y, para metodología, fases/cláusulas por defecto). Al crear un borrador se selecciona la versión activa; al emitir:

```text
document.payload_json
  + issuer + business + deployment
  + template.code/version/schema_json
  + computed money + issuer logo SVG
  → rendered_snapshot_json + SHA-256
  → PDF A4
```

El snapshot guarda también el logo inline como SVG para no depender de un archivo externo que pueda cambiar. Cambiar textos, clauses o una plantilla activa **no modifica** documentos históricos. `IssueDocumentUseCase` verifica el hash antes de regenerar un PDF faltante.

## 7. PDF y almacenamiento

- `PDF_BACKEND=weasyprint`: requiere bibliotecas del sistema (el Dockerfile las instala).
- `PDF_BACKEND=reportlab`: fallback sin dependencias nativas.
- `PDF_BACKEND=auto`: preferencia WeasyPrint y fallback automático.

Los snapshots viven en `documents.rendered_snapshot_json`; los PDF se guardan en `PDF_DIR` y la ruta queda en `documents.pdf_path`. En Compose se monta el volumen `pdfdata` en `/app/data/pdfs`.

## 8. PostgreSQL / Docker (opcional)

Antes de levantar Compose, en `.env`:

- `POSTGRES_PASSWORD`: obligatoria para `docker compose` (use un valor URL-safe: letras, dígitos, `-`, `_`; no deje la línea vacía).
- `SECRET_KEY`: 32+ caracteres (`python -c "import secrets; print(secrets.token_urlsafe(32))"`).
- `ADMIN_PASSWORD`: 12+ caracteres si la base aún no tiene usuarios; el placeholder de `.env.example` se rechaza en producción.

```bash
cp .env.example .env
# editar .env con los secretos anteriores
docker compose up --build
```

`docker-compose.yml` levanta PostgreSQL 16, un servicio `migrate` one-shot que ejecuta `alembic upgrade head`, y la aplicación. La app espera a que `migrate` termine (`service_completed_successfully`), corre con `APP_ENV=production`, `CREATE_TABLES=false`, `RUN_MIGRATIONS=false` y `SEED_ON_START=false`. Las credenciales no están hardcodeadas: se inyectan desde `.env` y Compose falla si faltan. La configuración de producción también rechaza `SEED_ON_START=true`, `CREATE_TABLES=true`, `SECRET_KEY` débil o contraseña de base débil.

Para cargar datos demo en el contenedor solo si es una base desechable:

```bash
docker compose exec app python -m docengine.infrastructure.seed
```

Para una base externa o varias réplicas, ejecute la migración una vez como paso de release (`alembic upgrade head`) y arranque la app con `RUN_MIGRATIONS=false`:

```bash
DATABASE_URL=postgresql+psycopg://usuario:password@host:5432/docengine \
APP_ENV=production CREATE_TABLES=false SEED_ON_START=false \
alembic upgrade head
```

Sirva la app detrás de HTTPS (proxy reverso) y ponga `SESSION_COOKIE_SECURE=true`.

## 9. Subir a GitHub

```bash
git init
git add .
git commit -m "feat: Zymtaxis DocEngine MVP"
git branch -M main
git remote add origin https://github.com/<usuario>/zymtaxis-docengine.git
git push -u origin main
```

`.env`, bases SQLite y PDFs están ignorados por `.gitignore`; el seed puede regenerarlos en cada entorno. **Mantenga el repositorio privado** mientras el seed o la base contengan nombres, RIF, teléfonos u otros datos reales.

## 10. Límites deliberados y notas de seguridad

- La autenticación es mínima para un equipo interno: todo usuario autenticado tiene los mismos privilegios (sin roles ni permisos finos), no hay recuperación por email ni bloqueo por intentos fallidos. Para exponer a internet se recomienda además SSO/VPN y proxy reverso.
- Las sesiones son cookies firmadas sin estado en servidor: rotar `SECRET_KEY` invalida todas las sesiones; el logout borra la cookie del navegador. Use `SESSION_COOKIE_SECURE=true` bajo HTTPS.
- `/api/telemetry/state` exige una clave de despliegue válida, pero devuelve el estado agregado de todos los despliegues. Si se entregan claves a clientes externos, separe un rol/clave de operador o filtre por despliegue.
- No hay facturación fiscal electrónica; todas las leyendas son no fiscales.
- Los pagos son registros operativos, no una pasarela bancaria.
- El correlativo tiene protección unique en DB; para alta concurrencia se recomienda una tabla de secuencias con `SELECT … FOR UPDATE` o una secuencia PostgreSQL por tipo/año.
