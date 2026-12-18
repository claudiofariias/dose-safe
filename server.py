"""DoseSafe 1.9.0 — ponto de entrada e fachada de compatibilidade.

Arquitetura em camadas (monólito modular):
- app.interfaces.http: protocolo HTTP, sessão, recursos estáticos;
- app.application.prescriptions: casos de uso de prescrição;
- analysis / clinical_rules / dose_reference_screening / validators: domínio;
- app.infrastructure.sqlite_store / prescription_repository: SQLite;
- receipt_pdf: documento acadêmico.

Os imports históricos (server.db, server.init_db, server.Handler, server.DB_PATH)
continuam válidos para testes, scripts e execução local no Ubuntu/Render.
"""
from __future__ import annotations
import os
from pathlib import Path
from http.server import ThreadingHTTPServer

from analysis import analyze_prescription, calculate_specific_reference, dosage_alerts, patient_to_dict, severity_rank  # noqa: F401
from clinical_rules import dosage_evaluations  # noqa: F401
from common import age_from_birth, audit, fold, jdump, jload, now_iso  # noqa: F401
from config import APP_VERSION, FRONTEND, ROOT, RULE_VERSION, SCHEMA_VERSION, SESSION_TTL_SECONDS  # noqa: F401
from errors import ApiError  # noqa: F401
from security import LoginThrottle, hash_password, verify_password, verify_password_or_dummy  # noqa: F401
from validators import (expected_dispense_quantity, next_patient_code, parse_int_id,
                        validate_adherence, validate_interaction_rule, validate_patient_fields,
                        validate_prescription_items, validate_registration)  # noqa: F401
from app.infrastructure.sqlite_store import db as _sqlite_db, init_db as _sqlite_init_db
from app.interfaces.http import Handler

DB_PATH = Path(os.environ.get("DOSE_SAFE_DB_PATH", str(ROOT / "dose_safe.db")))
IS_PRODUCTION = lambda: os.environ.get("DOSE_SAFE_PRODUCTION") == "1"
LOGIN_THROTTLE = LoginThrottle()


def db():
    """Conecta ao caminho atual; permite testes legados alterarem server.DB_PATH."""
    return _sqlite_db(DB_PATH)


def init_db():
    """Executa migração idempotente mantendo o banco e os dados existentes."""
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    return _sqlite_init_db(DB_PATH, production=IS_PRODUCTION())


# Inversão da dependência: a camada HTTP não importa o ponto de entrada.
Handler.db_provider = staticmethod(db)
Handler.production_provider = staticmethod(IS_PRODUCTION)
Handler.login_throttle = LOGIN_THROTTLE


if __name__ == "__main__":
    init_db()
    host = os.environ.get("DOSE_SAFE_HOST", "0.0.0.0" if IS_PRODUCTION() else "127.0.0.1")
    port = int(os.environ.get("PORT", os.environ.get("DOSE_SAFE_PORT", "8000")))
    print(f"Dose Safe {APP_VERSION} em http://{host}:{port}")
    if not IS_PRODUCTION():
        print("Login demo: claudio@dosesafe.local / DoseSafe123!")
        if host not in ("127.0.0.1", "localhost", "::1"):
            print("AVISO: modo demonstração (credenciais públicas) exposto fora do localhost. "
                  "Defina DOSE_SAFE_PRODUCTION=1 e as credenciais de administrador.")
    ThreadingHTTPServer((host, port), Handler).serve_forever()
