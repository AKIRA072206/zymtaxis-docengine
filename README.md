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

La interfaz no depende de un frontend SPA: las vistas son servidores renderizados, fáciles de auditar para un equipo pequeño y desplegables con un solo proceso Uvicorn.

## 2. Árbol de archivos

```text
zymtaxis-docengine/
├── alembic.ini
├── alembic/
│   ├── env.py
│   └── versions/0001_initial.py       # schema inicial + índices + FK + uniques
├── docengine/
│   ├── config.py                     # configuración 12-factor / .env
│   ├── domain/                       # reglas puras, sin framework
│   │   ├── entities.py               # invariantes de entidades
│   │   ├── enums.py                  # tipos, estados, prefijos
│   │   ├── money.py                  # formato VE, USD↔VES, importes en palabras
│   │   ├── correlative.py            # PREFIJO-AÑO-0001
│   │   ├── clock.py                  # fecha local configurable (America/Caracas)
│   │   └── validators.py             # RIF (formato), email y teléfono
│   ├── application/
│   │   ├── schemas.py                # schemas Pydantic de entrada
│   │   ├── use_cases.py              # crear negocio, draft, emitir, pago, anular
│   │   ├── snapshot.py               # snapshot congelado + SHA-256
│   │   ├── financials.py             # cobrado/pendiente/vencido/mensualidades
│   │   └── ports.py                  # puerto del adaptador PDF
│   ├── infrastructure/
│   │   ├── models.py                 # SQLAlchemy 2.0
│   │   ├── database.py               # engine + sesiones
│   │   ├── repositories.py           # consultas centralizadas
│   │   ├── templates.py              # DSL JSON de las 5 plantillas v1
│   │   ├── html_renderer.py          # Jinja2 A4
│   │   ├── html_templates/document.html
│   │   ├── pdf_adapters.py           # WeasyPrint / ReportLab / auto
│   │   └── seed.py                   # datos realistas + PDFs + snapshots
│   └── presentation/
│       ├── app.py                    # rutas FastAPI + API JSON pequeña
│       ├── forms.py                  # formularios → Pydantic
│       ├── templates/                # cartera, detalle, generador, historial, egresos
│       └── static/                   # CSS, JS y logo SVG
├── tests/                            # 11 pruebas unitarias/integración
├── data/                             # DB local y PDFs (ignorado por Git)
├── requirements.txt
├── pyproject.toml
├── .env.example
├── Dockerfile
└── docker-compose.yml                # PostgreSQL + aplicación opcional
```

## 3. Ejecutar el MVP local

Requiere Python 3.11+ (probado con Python 3.13).

```bash
cd zymtaxis-docengine
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env

# Arranque rápido: create_all + seed si la base está vacía.
uvicorn docengine.presentation.app:app --host 0.0.0.0 --port 8000
```

Abrir `http://localhost:8000/businesses`. La base local queda en `data/docengine.db` y los PDF en `data/pdfs/`.

Para usar explicitly las migraciones en lugar de `create_all`:

```bash
alembic upgrade head
# o configurar RUN_MIGRATIONS=true en .env
```

Seed manual (útil para demos; `--reset` borra los datos de la base local):

```bash
python -m docengine.infrastructure.seed
python -m docengine.infrastructure.seed --reset
```

### Pruebas

```bash
python -m pytest
```

La suite cubre formato/conversión de moneda, importes en palabras, correlativos, hash y tampering de snapshots, inmutabilidad al cambiar la versión de plantilla, pagos y separación de egresos.

## 4. Flujos disponibles

1. **Cartera / CRM**: tabla con negocio, RIF, sistemas, modalidad, estado de pago, último documento y acciones rápidas. Filtros por texto, estado y pago.
2. **Ficha de negocio**: contacto, despliegues, cobrado vs. pendiente, mensualidades, documentos y pagos.
3. **Generador**: emisor, negocio, despliegue, tipo y versión de plantilla; líneas dinámicas; total y conversión USD↔VES; correlativo sugerido; vista previa A4.
4. **Emitir**: crea el borrador, genera el PDF, congela el snapshot, registra hash y auditoría. Reemitir un documento ya emitido es idempotente.
5. **Pagos**: registro inbound vinculado a un documento/negocio; marca el documento como pagado.
6. **Egresos**: tipo `payout`, sin negocio cliente, con dirección `outbound` y vista independiente en `/egresos`.
7. **Historial**: documentos, movimientos y `audit_logs` con diff JSON.

Estado de pago derivado (no se duplica en la base): `al_dia` si no hay documentos abiertos; `pendiente` si existen documentos abiertos recientes; `vencido` si algún documento abierto tiene más de 30 días. Las fechas operativas usan `APP_TIMEZONE` (por defecto `America/Caracas`) para evitar cambios de día por el rollover UTC.

## 5. Modelo y correlativos

Las tablas son `issuer_profiles`, `businesses`, `deployments`, `document_templates`, `documents`, `payments` y `audit_logs`. La migración inicial incluye FK, índices y:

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

Los snapshots viven en `documents.rendered_snapshot_json`; los PDF se guardan en `PDF_DIR` y la ruta queda en `documents.pdf_path`. Para producción conviene montar `PDF_DIR` en almacenamiento persistente.

## 8. PostgreSQL / Docker (opcional)

```bash
cp .env.example .env
docker compose up --build
```

`docker-compose.yml` levanta PostgreSQL 16 y la aplicación. La app ejecuta `alembic upgrade head` al arrancar porque `RUN_MIGRATIONS=true`. Para una base externa:

```bash
DATABASE_URL=postgresql+psycopg://usuario:password@host:5432/docengine \
RUN_MIGRATIONS=true CREATE_TABLES=false \
uvicorn docengine.presentation.app:app --host 0.0.0.0 --port 8000
```

## 9. Subir a GitHub

```bash
git init
git add .
git commit -m "feat: Zymtaxis DocEngine MVP"
git branch -M main
git remote add origin https://github.com/<usuario>/zymtaxis-docengine.git
git push -u origin main
```

`.env`, bases SQLite y PDFs están ignorados por `.gitignore`; el seed puede regenerarlos en cada entorno.

## 10. Límites deliberados del MVP

- No hay autenticación ni roles todavía: al ser una herramienta interna de 4 personas, se recomienda ponerla detrás de SSO/VPN antes de exponerla a internet.
- No hay facturación fiscal electrónica; todas las leyendas son no fiscales.
- Los pagos son registros operativos, no una pasarela bancaria.
- El correlativo tiene protección unique en DB; para alta concurrencia se recomienda una tabla de secuencias con `SELECT … FOR UPDATE` o una secuencia PostgreSQL por tipo/año.
