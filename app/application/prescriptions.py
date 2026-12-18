"""Casos de uso: triagem, análise e confirmação de prescrição acadêmica.

O bloqueio permanece no servidor, independentemente do estado do frontend.
A sequência de validação e as mensagens são as mesmas da versão 1.9.0.
"""
from __future__ import annotations
from analysis import analyze_prescription
from common import audit
from errors import ApiError
from validators import validate_prescription_items
from app.infrastructure.prescription_repository import ensure_patient_access, store_prescription

def screen_prescription(conn, user, data):
    # Triagem antecipada: apenas medicamento + ficha clínica; sem validar posologia.
    patient_id = int(data.get("patient_id") or 0)
    raw_ids = data.get("medication_ids")
    if not patient_id or not isinstance(raw_ids, list) or not (1 <= len(raw_ids) <= 30):
        raise ApiError(400, "Informe paciente e de 1 a 30 medicamentos")
    try:
        med_ids = [int(value) for value in raw_ids]
    except (TypeError, ValueError, OverflowError):
        raise ApiError(400, "Identificadores de medicamentos inválidos")
    if any(i <= 0 for i in med_ids) or len(set(med_ids)) != len(med_ids):
        raise ApiError(400, "Medicamentos inválidos ou repetidos")
    ensure_patient_access(conn, user, patient_id)
    found = conn.execute(f"SELECT id FROM medications WHERE active=1 AND id IN ({','.join('?' for _ in med_ids)})", med_ids).fetchall()
    if len(found) != len(med_ids):
        raise ApiError(400, "Medicamento inexistente ou inativo")
    result = analyze_prescription(conn, patient_id, [{"medication_id": i} for i in med_ids], include_dosage=False)
    result["screening_only"] = True
    return result


def analyze_draft(conn, user, data):
    patient_id = int(data.get("patient_id") or 0)
    items = data.get("items") or []
    if not patient_id or not items: raise ApiError(400, "Paciente e ao menos um medicamento são obrigatórios")
    ensure_patient_access(conn, user, patient_id)
    items = validate_prescription_items(conn, items)
    result = analyze_prescription(conn, patient_id, items)
    audit(conn, user["id"], "analyze", "prescription_draft", None, {"patient_id": patient_id, "item_count": len(items), "alert_count": len(result["alerts"])})
    conn.commit()
    return result


def save_prescription(conn, user, data):
    patient_id = int(data.get("patient_id") or 0)
    items = data.get("items") or []
    if not patient_id or not items: raise ApiError(400, "Paciente e itens são obrigatórios")
    ensure_patient_access(conn, user, patient_id)
    items = validate_prescription_items(conn, items)
    result = analyze_prescription(conn, patient_id, items)
    high = [a for a in result["alerts"] if a["severity"] in ("contraindicado", "grave")]
    justification = str(data.get("justification") or "").strip()
    # A verificação de gravidade é refeita no servidor ao salvar.
    # A interface não pode ser contornada enviando reviewed/justification manualmente.
    if high:
        raise ApiError(409, "Prescrição bloqueada: há alerta grave ou contraindicação. Revise os medicamentos e a posologia.")
    if any(a["severity"] in ("moderado", "leve") for a in result["alerts"]) and data.get("reviewed") is not True:
        raise ApiError(409, "Revise explicitamente a análise de segurança antes de confirmar alertas.")
    receipt_info = store_prescription(conn, user, patient_id, items, result, justification)
    return {**receipt_info, **result}

