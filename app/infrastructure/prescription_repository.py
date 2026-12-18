"""Repositório SQLite para escrita atômica de prescrições simuladas."""
from __future__ import annotations
from datetime import datetime
from common import audit, jdump, now_iso
from config import RULE_VERSION
from errors import ApiError


def ensure_patient_access(conn, user, patient_id):
    """O isolamento por proprietário é validado antes das operações protegidas."""
    row = conn.execute("SELECT owner_user_id FROM patients WHERE id=?", (patient_id,)).fetchone()
    if not row or (user["role"] != "admin" and row["owner_user_id"] != user["id"]):
        raise ApiError(404, "Paciente não encontrado")


def store_prescription(conn, user, patient_id, items, result, justification):
    """Armazena itens, alertas e dados do paciente da data do registro."""
    # Evita duas versões iguais em gravações simultâneas do mesmo paciente.
    conn.execute("BEGIN IMMEDIATE")
    latest = conn.execute("SELECT COALESCE(MAX(version),0) v FROM prescriptions WHERE patient_id=?", (patient_id,)).fetchone()["v"]
    # Preserva o nome usado na data do registro, caso o catálogo seja alterado.
    meds_at_registration = {r["id"]: r["generic_name"] for r in conn.execute(
        f"SELECT id,generic_name FROM medications WHERE id IN ({','.join('?' for _ in items)})",
        [int(x['medication_id']) for x in items])}
    for item in items:
        item['medication_name_at_registration'] = meds_at_registration[int(item['medication_id'])]
    patient_row = conn.execute("SELECT name,code,birth_date,weight_kg,weight_date FROM patients WHERE id=?", (patient_id,)).fetchone()
    created_at = now_iso()
    birth = patient_row["birth_date"]
    registration_day = datetime.fromisoformat(created_at).date()
    try:
        born = datetime.strptime(birth, "%Y-%m-%d").date()
        age_at_registration = (registration_day.year - born.year -
                               ((registration_day.month, registration_day.day) < (born.month, born.day))) if born <= registration_day else None
    except (ValueError, TypeError):
        age_at_registration = None
    patient_snapshot = {"name": patient_row["name"], "code": patient_row["code"],
                        "birth_date": birth, "weight_kg": patient_row["weight_kg"],
                        "weight_date": patient_row["weight_date"],
                        "age_at_registration": age_at_registration}
    cur = conn.execute("""INSERT INTO prescriptions(
        patient_id,user_id,version,status,items_json,alerts_json,
        dosage_evaluations_json,patient_snapshot_json,justification,rule_version,created_at)
        VALUES(?,?,?,?,?,?,?,?,?,?,?)""", (
        patient_id, user["id"], latest+1, "saved", jdump(items), jdump(result["alerts"]),
        jdump(result["dosage_evaluations"]), jdump(patient_snapshot),
        justification or None, RULE_VERSION, created_at))
    audit(conn, user["id"], "save", "prescription", cur.lastrowid, {"version": latest+1, "rule_version": RULE_VERSION})
    conn.commit()
    return {"id": cur.lastrowid, "version": latest+1}
