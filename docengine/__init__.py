"""Zymtaxis DocEngine — internal document-generation & business-control engine.

Layered (Clean / DDD) package:
    docengine.domain         -> entities, rules, validation, money, correlatives
    docengine.application    -> use cases + services (orchestration)
    docengine.infrastructure -> ORM, repos, migrations, PDF adapter, storage
    docengine.presentation   -> FastAPI web app + HTML/A4 views
"""

__version__ = "1.0.0"
