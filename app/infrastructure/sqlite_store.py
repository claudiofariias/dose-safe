"""Adaptador SQLite: conexão, DDL, migrações idempotentes e carga inicial.

Não contém lógica HTTP. O caminho e o modo de execução são injetados pelo ponto
 de entrada ``server.py`` para manter compatibilidade com bases e testes antigos.
"""
from __future__ import annotations
import json
import os
import sqlite3
from pathlib import Path
from common import fold, jdump, now_iso
from config import ROOT, RULE_VERSION
from security import hash_password

def db(database_path):
    conn = sqlite3.connect(database_path, timeout=10)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.create_function("fold", 1, fold, deterministic=True)
    return conn


def init_db(database_path, production=False):
    """Cria/migra o banco sem apagar dados e popula o catálogo de demonstração."""
    conn = db(database_path)
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS users (
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          name TEXT NOT NULL,
          email TEXT NOT NULL UNIQUE,
          password_hash TEXT NOT NULL,
          role TEXT NOT NULL CHECK(role IN ('student','professional','admin')),
          specialty TEXT,
          crm TEXT,
          created_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS sessions (
          token TEXT PRIMARY KEY,
          user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
          expires_at INTEGER NOT NULL
        );
        CREATE TABLE IF NOT EXISTS patients (
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          owner_user_id INTEGER NOT NULL REFERENCES users(id),
          code TEXT NOT NULL UNIQUE,
          name TEXT NOT NULL,
          birth_date TEXT,
          sex TEXT,
          weight_kg REAL,
          height_cm REAL,
          weight_date TEXT,
          allergies TEXT NOT NULL DEFAULT '[]',
          conditions TEXT NOT NULL DEFAULT '[]',
          active_medications TEXT NOT NULL DEFAULT '[]',
          active INTEGER NOT NULL DEFAULT 1,
          created_at TEXT NOT NULL,
          updated_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS medications (
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          generic_name TEXT NOT NULL,
          brand_name TEXT,
          form TEXT NOT NULL,
          concentration_mg_ml REAL,
          route TEXT NOT NULL,
          drug_class TEXT,
          source TEXT NOT NULL,
          source_version TEXT NOT NULL,
          active INTEGER NOT NULL DEFAULT 1
        );
        CREATE TABLE IF NOT EXISTS interactions (
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          med_a_generic TEXT NOT NULL,
          med_b_generic TEXT NOT NULL,
          severity TEXT NOT NULL,
          effect TEXT NOT NULL,
          recommendation TEXT NOT NULL,
          source TEXT NOT NULL,
          review_date TEXT NOT NULL,
          rule_version TEXT NOT NULL,
          active INTEGER NOT NULL DEFAULT 1
        );
        CREATE TABLE IF NOT EXISTS prescriptions (
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          patient_id INTEGER NOT NULL REFERENCES patients(id),
          user_id INTEGER NOT NULL REFERENCES users(id),
          version INTEGER NOT NULL,
          status TEXT NOT NULL,
          items_json TEXT NOT NULL,
          alerts_json TEXT NOT NULL,
          dosage_evaluations_json TEXT NOT NULL DEFAULT '[]',
          patient_snapshot_json TEXT NOT NULL DEFAULT '{}',
          justification TEXT,
          rule_version TEXT NOT NULL,
          created_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS adherence_events (
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          patient_id INTEGER NOT NULL REFERENCES patients(id),
          prescription_id INTEGER REFERENCES prescriptions(id),
          scheduled_at TEXT NOT NULL,
          recorded_at TEXT,
          status TEXT NOT NULL CHECK(status IN ('taken','late','missed','planned')),
          note TEXT,
          created_by INTEGER NOT NULL REFERENCES users(id),
          created_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS audit (
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          user_id INTEGER REFERENCES users(id),
          action TEXT NOT NULL,
          target_type TEXT NOT NULL,
          target_id INTEGER,
          created_at TEXT NOT NULL,
          details TEXT NOT NULL
        );
        """
    )

    # Migração não destrutiva para distinguir alergia não investigada da ausência relatada.
    patient_columns = {row["name"] for row in conn.execute("PRAGMA table_info(patients)")}
    if "allergy_status" not in patient_columns:
        conn.execute("ALTER TABLE patients ADD COLUMN allergy_status TEXT NOT NULL DEFAULT 'nao_informada'")
        conn.execute("UPDATE patients SET allergy_status='informada' WHERE allergies != '[]'")

    # Migração não destrutiva: preserve os dados clínicos usados na análise
    # e o resultado posológico para que o PDF nunca reavalie regras futuras.
    prescription_columns = {row["name"] for row in conn.execute("PRAGMA table_info(prescriptions)")}
    if "dosage_evaluations_json" not in prescription_columns:
        conn.execute("ALTER TABLE prescriptions ADD COLUMN dosage_evaluations_json TEXT NOT NULL DEFAULT '[]'")
    if "patient_snapshot_json" not in prescription_columns:
        conn.execute("ALTER TABLE prescriptions ADD COLUMN patient_snapshot_json TEXT NOT NULL DEFAULT '{}'")

    if conn.execute("SELECT COUNT(*) c FROM users").fetchone()["c"] == 0:
        if production:
            email = os.environ.get("DOSE_SAFE_ADMIN_EMAIL", "").strip().lower()
            password = os.environ.get("DOSE_SAFE_ADMIN_PASSWORD", "")
            if not email or len(password) < 12:
                raise RuntimeError("Configure DOSE_SAFE_ADMIN_EMAIL e DOSE_SAFE_ADMIN_PASSWORD (12+ caracteres) nas variáveis de ambiente do servidor.")
            conn.execute(
                "INSERT INTO users(name,email,password_hash,role,specialty,crm,created_at) VALUES(?,?,?,?,?,?,?)",
                ("Administrador Dose Safe", email, hash_password(password), "admin", "Administração", None, now_iso()),
            )
        else:
            conn.execute(
                "INSERT INTO users(name,email,password_hash,role,specialty,crm,created_at) VALUES(?,?,?,?,?,?,?)",
                ("Claudio Farias", "claudio@dosesafe.local", hash_password("DoseSafe123!"), "professional", "Infectologia Clínica", "CRM 123456-SP", now_iso()),
            )
            conn.execute(
                "INSERT INTO users(name,email,password_hash,role,specialty,crm,created_at) VALUES(?,?,?,?,?,?,?)",
                ("Administrador Dose Safe", "admin@dosesafe.local", hash_password("Admin123!"), "admin", "Administração", None, now_iso()),
            )

    if conn.execute("SELECT COUNT(*) c FROM medications").fetchone()["c"] == 0:
        meds = [
            ("Dipirona", "Novalgina", "Comprimido", None, "oral", "analgésico", "Base acadêmica Dose Safe / referência de demonstração", RULE_VERSION),
            ("Ibuprofeno", "Advil", "Comprimido", None, "oral", "AINE", "Base acadêmica Dose Safe / referência de demonstração", RULE_VERSION),
            ("Sertralina", "Zoloft", "Comprimido", None, "oral", "ISRS", "Base acadêmica Dose Safe / referência de demonstração", RULE_VERSION),
            ("Varfarina", "Marevan", "Comprimido", None, "oral", "anticoagulante", "Base acadêmica Dose Safe / referência de demonstração", RULE_VERSION),
            ("Fluconazol", "Zoltec", "Cápsula", None, "oral", "antifúngico azólico", "Base acadêmica Dose Safe / referência de demonstração", RULE_VERSION),
            ("Sinvastatina", "Zocor", "Comprimido", None, "oral", "estatina", "Base acadêmica Dose Safe / referência de demonstração", RULE_VERSION),
            ("Anlodipino", "Norvasc", "Comprimido", None, "oral", "bloqueador de canal de cálcio", "Base acadêmica Dose Safe / referência de demonstração", RULE_VERSION),
            ("Amoxicilina", "Amoxil", "Suspensão", 50.0, "oral", "penicilina", "Base acadêmica Dose Safe / referência de demonstração", RULE_VERSION),
            ("Paracetamol", "Tylenol", "Solução", 32.0, "oral", "analgésico", "Base acadêmica Dose Safe / referência de demonstração", RULE_VERSION),
            ("Losartana", "Cozaar", "Comprimido", None, "oral", "BRA", "Base acadêmica Dose Safe / referência de demonstração", RULE_VERSION),
            ("Metformina", "Glifage", "Comprimido", None, "oral", "biguanida", "Base acadêmica Dose Safe / referência de demonstração", RULE_VERSION),
        ]
        conn.executemany(
            "INSERT INTO medications(generic_name,brand_name,form,concentration_mg_ml,route,drug_class,source,source_version) VALUES(?,?,?,?,?,?,?,?)",
            meds,
        )

    if conn.execute("SELECT COUNT(*) c FROM interactions").fetchone()["c"] == 0:
        rules = [
            ("Varfarina", "Fluconazol", "grave", "Pode elevar o efeito anticoagulante e aumentar o risco de sangramento.", "Revisar a combinação e a necessidade de monitorização conforme a fonte clínica aplicável.", "Regra acadêmica demonstrativa; validar em fonte clínica oficial/licenciada", "2026-07-31", RULE_VERSION),
            ("Sertralina", "Ibuprofeno", "moderado", "Pode aumentar o risco de sangramento gastrointestinal.", "Revisar risco individual e monitorização conforme a fonte clínica aplicável.", "Regra acadêmica demonstrativa; validar em fonte clínica oficial/licenciada", "2026-07-31", RULE_VERSION),
            ("Sinvastatina", "Anlodipino", "moderado", "Pode elevar exposição à sinvastatina e risco de miopatia.", "Revisar dose e conduta conforme a fonte clínica aplicável.", "Regra acadêmica demonstrativa; validar em fonte clínica oficial/licenciada", "2026-07-31", RULE_VERSION),
        ]
        conn.executemany(
            "INSERT INTO interactions(med_a_generic,med_b_generic,severity,effect,recommendation,source,review_date,rule_version) VALUES(?,?,?,?,?,?,?,?)",
            rules,
        )

    # Expansão idempotente: preserva os IDs e dados já cadastrados.
    catalog = json.loads((ROOT / "catalog_100.json").read_text(encoding="utf-8"))
    known = {r[0].casefold() for r in conn.execute("SELECT generic_name FROM medications")}
    for med in catalog:
        if med["generic_name"].casefold() not in known:
            conn.execute("""INSERT INTO medications(generic_name,brand_name,form,concentration_mg_ml,route,drug_class,source,source_version)
                VALUES(?,?,?,?,?,?,?,?)""", tuple(med[k] for k in ("generic_name","brand_name","form","concentration_mg_ml","route","drug_class","source","source_version")))
    # As regras são EXEMPLOS não validados, para demonstração e testes.
    known_pairs = {tuple(sorted((r[0].casefold(), r[1].casefold()))) for r in conn.execute("SELECT med_a_generic,med_b_generic FROM interactions")}
    for rule in json.loads((ROOT / "interaction_examples.json").read_text(encoding="utf-8")):
        key = tuple(sorted((rule["med_a_generic"].casefold(), rule["med_b_generic"].casefold())))
        if key not in known_pairs:
            conn.execute("""INSERT INTO interactions(med_a_generic,med_b_generic,severity,effect,recommendation,source,review_date,rule_version)
                VALUES(?,?,?,?,?,?,?,?)""", tuple(rule[k] for k in ("med_a_generic","med_b_generic","severity","effect","recommendation","source","review_date","rule_version")))
            known_pairs.add(key)

    # Pacientes fictícios apenas fora de produção: nunca semear dados demonstrativos em produção.
    if not production and conn.execute("SELECT COUNT(*) c FROM patients").fetchone()["c"] == 0:
        owner = conn.execute("SELECT id FROM users ORDER BY id LIMIT 1").fetchone()["id"]
        med_ids = {r["generic_name"]: r["id"] for r in conn.execute("SELECT id,generic_name FROM medications")}
        patients = [
            (owner, "L-402", "Maria Socorro Silva", "1962-03-12", "Feminino", 53.0, 158.0, "2026-06-10", ["Dipirona"], ["Diabetes"], [med_ids["Metformina"]]),
            (owner, "L-405", "Ana Rocha", "1978-08-04", "Feminino", 68.0, 166.0, "2026-06-10", [], ["Hipertensão"], [med_ids["Losartana"]]),
            (owner, "L-410", "João Pereira", "1973-01-17", "Masculino", 81.0, 174.0, "2026-06-10", [], [], [med_ids["Ibuprofeno"], med_ids["Sertralina"]]),
        ]
        for p in patients:
            conn.execute(
                """INSERT INTO patients(owner_user_id,code,name,birth_date,sex,weight_kg,height_cm,weight_date,allergies,conditions,active_medications,created_at,updated_at)
                   VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (*p[:8], jdump(p[8]), jdump(p[9]), jdump(p[10]), now_iso(), now_iso()),
            )
    # Índices de apoio (idempotentes). O índice único impede duas versões iguais
    # da mesma prescrição em gravações simultâneas; se houver legado duplicado, é ignorado.
    for statement in (
        "CREATE INDEX IF NOT EXISTS idx_patients_owner ON patients(owner_user_id)",
        "CREATE INDEX IF NOT EXISTS idx_prescriptions_patient ON prescriptions(patient_id)",
        "CREATE INDEX IF NOT EXISTS idx_prescriptions_user_created ON prescriptions(user_id, created_at)",
        "CREATE INDEX IF NOT EXISTS idx_adherence_patient ON adherence_events(patient_id, scheduled_at)",
        "CREATE INDEX IF NOT EXISTS idx_sessions_expires ON sessions(expires_at)",
        "CREATE UNIQUE INDEX IF NOT EXISTS uq_prescriptions_patient_version ON prescriptions(patient_id, version)",
    ):
        try:
            conn.execute(statement)
        except sqlite3.DatabaseError as exc:
            print(f"Aviso: índice não criado ({exc}); execução segue sem ele.")
    conn.commit()
    conn.close()


