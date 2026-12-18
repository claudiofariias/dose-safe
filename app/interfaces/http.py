"""Interface HTTP/JSON: expõe os mesmos endpoints da versão 1.9.0.

A classe recebe conexão, modo de execução e limitador de login por injeção no
entrypoint, sem determinar onde os dados são armazenados.
"""
from __future__ import annotations
import json
import mimetypes
import re
import secrets
import sqlite3
import time
import traceback
from datetime import datetime, timezone
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler
from pathlib import Path
from urllib.parse import parse_qs, urlparse
from analysis import analyze_prescription, calculate_specific_reference, patient_to_dict
from common import age_from_birth, audit, fold, jdump, jload, now_iso
from config import APP_VERSION, FRONTEND, RULE_VERSION, SCHEMA_VERSION, SESSION_TTL_SECONDS
from errors import ApiError
from security import hash_password, verify_password_or_dummy
from validators import (next_patient_code, parse_int_id, validate_adherence,
                        validate_interaction_rule, validate_patient_fields,
                        validate_registration)
from app.application.prescriptions import screen_prescription, analyze_draft, save_prescription
from app.infrastructure.prescription_repository import ensure_patient_access

def med_to_dict(row):
    return {
        "id": row["id"], "generic_name": row["generic_name"], "brand_name": row["brand_name"],
        "form": row["form"], "concentration_mg_ml": row["concentration_mg_ml"], "route": row["route"],
        "drug_class": row["drug_class"], "source": row["source"], "source_version": row["source_version"]
    }


class Handler(BaseHTTPRequestHandler):
    # Provedores injetados pelo entrypoint para isolar HTTP da configuração do banco.
    db_provider = None
    production_provider = None
    login_throttle = None

    def open_db(self):
        return self.db_provider()

    def is_production(self):
        return self.production_provider()

    server_version = "DoseSafe/1.0"
    timeout = 30  # evita conexões ociosas presas indefinidamente (slowloris)
    CSP = ("default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; "
           "script-src 'self'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'")

    def security_headers(self):
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "same-origin")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Content-Security-Policy", self.CSP)
        if self.is_production():
            self.send_header("Strict-Transport-Security", "max-age=31536000; includeSubDomains")

    def log_message(self, fmt, *args):
        print(f"[{now_iso()}] {self.address_string()} {fmt % args}")

    def send_json(self, status, payload, headers=None):
        raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Cache-Control", "no-store")
        self.security_headers()
        for k, v in (headers or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(raw)

    def read_json(self):
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if length < 0:
                raise ApiError(400, "Content-Length inválido")
            if length > 2_000_000:
                raise ApiError(413, "Payload muito grande")
            body = self.rfile.read(length) if length else b"{}"
            data = json.loads(body.decode("utf-8"))
        except ApiError:
            raise
        except Exception:
            raise ApiError(400, "JSON inválido")
        if not isinstance(data, dict):
            raise ApiError(400, "O corpo da requisição deve ser um objeto JSON")
        return data

    def session_user(self, required=True):
        cookie = SimpleCookie(self.headers.get("Cookie"))
        morsel = cookie.get("dose_safe_session")
        if not morsel:
            if required:
                raise ApiError(401, "Sessão não autenticada")
            return None
        token = morsel.value
        conn = self.open_db()
        row = conn.execute(
            """SELECT u.* FROM sessions s JOIN users u ON u.id=s.user_id
               WHERE s.token=? AND s.expires_at>?""", (token, int(time.time()))
        ).fetchone()
        conn.close()
        if not row and required:
            raise ApiError(401, "Sessão expirada")
        return dict(row) if row else None

    def require_admin(self):
        user = self.session_user()
        if user["role"] != "admin":
            raise ApiError(403, "Acesso restrito ao administrador")
        return user

    def do_OPTIONS(self):
        self.send_response(204)
        self.send_header("Allow", "GET,POST,PUT,OPTIONS")
        self.end_headers()

    def do_GET(self):
        try:
            self.handle_get()
        except ApiError as e:
            self.send_json(e.status, {"error": e.message})
        except Exception:
            traceback.print_exc()
            self.send_json(500, {"error": "Erro interno", "technical_id": secrets.token_hex(4)})

    def do_POST(self):
        try:
            self.handle_post()
        except ApiError as e:
            self.send_json(e.status, {"error": e.message})
        except Exception:
            traceback.print_exc()
            self.send_json(500, {"error": "Erro interno", "technical_id": secrets.token_hex(4)})

    def do_PUT(self):
        try:
            self.handle_put()
        except ApiError as e:
            self.send_json(e.status, {"error": e.message})
        except Exception:
            traceback.print_exc()
            self.send_json(500, {"error": "Erro interno", "technical_id": secrets.token_hex(4)})

    def handle_get(self):
        p = urlparse(self.path)
        path, qs = p.path, parse_qs(p.query)
        if path == "/api/health":
            return self.send_json(200, {"ok": True, "app_version": APP_VERSION, "schema_version": SCHEMA_VERSION, "rule_version": RULE_VERSION, "demo_mode": not self.is_production()})
        if path == "/api/auth/me":
            user = self.session_user(False)
            return self.send_json(200, {"user": self.public_user(user) if user else None})
        if path.startswith("/api/prescriptions/") and path.endswith("/pdf"):
            user = self.session_user()
            parts = path.strip("/").split("/")
            if len(parts) != 4 or parts[:2] != ["api", "prescriptions"] or not parts[2].isdigit():
                raise ApiError(404, "Prescrição não encontrada")
            prescription_id = int(parts[2])
            conn = self.open_db()
            try:
                where_user = "" if user["role"] == "admin" else " AND p.user_id=?"
                args = (prescription_id,) if user["role"] == "admin" else (prescription_id, user["id"])
                row = conn.execute("""SELECT p.*, pa.name patient_name, pa.code patient_code,
                    pa.birth_date patient_birth_date, u.name prescriber_name,
                    u.crm prescriber_crm, u.specialty prescriber_specialty
                    FROM prescriptions p JOIN patients pa ON pa.id=p.patient_id
                    JOIN users u ON u.id=p.user_id
                    WHERE p.id=?""" + where_user, args).fetchone()
                if not row:
                    raise ApiError(404, "Prescrição não encontrada")
                from receipt_pdf import build_receipt_pdf
                items = jload(row["items_json"], [])
                medication_ids = [int(x.get("medication_id") or 0) for x in items]
                medicines = {}
                if medication_ids:
                    marks = ",".join("?" for _ in medication_ids)
                    medicines = {r["id"]: dict(r) for r in conn.execute(
                        f"SELECT * FROM medications WHERE id IN ({marks})", medication_ids)}
                snapshot = jload(row["patient_snapshot_json"], {})
                if snapshot:
                    pdf_patient = {**snapshot, "historical_snapshot": True}
                else:
                    # Em prescrições antigas, não presumir que o peso atual foi
                    # o peso utilizado na análise originalmente registrada.
                    pdf_patient = {"name": row["patient_name"], "code": row["patient_code"],
                                   "birth_date": row["patient_birth_date"], "historical_snapshot": False}
                receipt = build_receipt_pdf(
                    {"id": row["id"], "version": row["version"], "items": items,
                     "alerts": jload(row["alerts_json"], []),
                     "dosage_evaluations": jload(row["dosage_evaluations_json"], []),
                     "justification": row["justification"],
                     "created_at": row["created_at"], "rule_version": row["rule_version"]},
                    pdf_patient,
                    {"name": row["prescriber_name"], "crm": row["prescriber_crm"],
                     "specialty": row["prescriber_specialty"]}, medicines)
                self.send_response(200)
                self.send_header("Content-Type", "application/pdf")
                self.send_header("Content-Disposition", f'attachment; filename="dose-safe-prescricao-{prescription_id}.pdf"')
                self.send_header("Content-Length", str(len(receipt)))
                self.send_header("Cache-Control", "private, no-store")
                self.security_headers()
                self.end_headers()
                self.wfile.write(receipt)
                return
            finally:
                conn.close()
        if path.startswith("/api/"):
            user = self.session_user()
            conn = self.open_db()
            try:
                if path == "/api/dashboard":
                    owner_clause, args = self.owner_scope(user)
                    patients = conn.execute(f"SELECT * FROM patients WHERE active=1 {owner_clause} ORDER BY updated_at DESC LIMIT 3", args).fetchall()
                    today = datetime.now(timezone.utc).date().isoformat()
                    count = conn.execute("SELECT COUNT(*) c FROM prescriptions WHERE user_id=? AND substr(created_at,1,10)=?", (user["id"], today)).fetchone()["c"]
                    alerts = conn.execute("SELECT alerts_json FROM prescriptions WHERE user_id=? ORDER BY created_at DESC LIMIT 20", (user["id"],)).fetchall()
                    alert_count = sum(len(jload(r["alerts_json"], [])) for r in alerts)
                    return self.send_json(200, {"recent_patients": [patient_to_dict(x) for x in patients], "prescriptions_today": count, "recent_alert_count": alert_count})
                if path == "/api/patients":
                    owner_clause, args = self.owner_scope(user)
                    rows = conn.execute(f"SELECT * FROM patients WHERE active=1 {owner_clause} ORDER BY updated_at DESC", args).fetchall()
                    return self.send_json(200, {"patients": [patient_to_dict(r) for r in rows]})
                if path.startswith("/api/patients/"):
                    pid = parse_int_id(path.rsplit("/", 1)[1], "Paciente")
                    row = conn.execute("SELECT * FROM patients WHERE id=?", (pid,)).fetchone()
                    if not row or (user["role"] != "admin" and row["owner_user_id"] != user["id"]):
                        raise ApiError(404, "Paciente não encontrado")
                    return self.send_json(200, {"patient": patient_to_dict(row)})
                if path == "/api/clinical/coverage":
                    from clinical_rules import load_documented_rules
                    review_queue_path = ROOT / "anvisa" / "fila_prioritaria.json"
                    clinical_catalog_path = ROOT / "anvisa" / "saidas" / "catalogo_anvisa_revisao.json"
                    queue = jload(review_queue_path.read_text(encoding="utf-8"), {}) if review_queue_path.exists() else {}
                    catalog_data = jload(clinical_catalog_path.read_text(encoding="utf-8"), {}) if clinical_catalog_path.exists() else {}
                    listed = catalog_data.get("medicamentos", [])
                    documented = load_documented_rules()
                    return self.send_json(200, {
                        "medicamentos_catalogo": len(json.loads((ROOT / "catalog_100.json").read_text(encoding="utf-8"))),
                        "medicamentos_com_candidatos": sum(1 for x in listed if x.get("registros_candidatos_csv")),
                        "total_prioritarios": len(queue.get("medicamentos", [])),
                        "referencias_dose_cadastradas": len(documented),
                        "medicamentos_com_referencias_dose": len(set(r['generic_name'] for r in documented)),
                        "nota": "Registros Anvisa não validam doses. Só referências documentadas por produto, apresentação e indicação são comparadas; uso acadêmico."})
                if path == "/api/medications":
                    q = (qs.get("q", [""])[0] or "").strip()
                    if q:
                        needle = fold(q)[:100]
                        rows = conn.execute("SELECT * FROM medications WHERE active=1 AND (instr(fold(generic_name), ?) > 0 OR instr(fold(brand_name), ?) > 0) ORDER BY generic_name LIMIT 30", (needle, needle)).fetchall()
                    else:
                        rows = conn.execute("SELECT * FROM medications WHERE active=1 ORDER BY generic_name").fetchall()
                    return self.send_json(200, {"medications": [med_to_dict(r) for r in rows], "rule_version": RULE_VERSION})
                if path == "/api/prescriptions":
                    owner_clause = "" if user["role"] == "admin" else "WHERE p.user_id=?"
                    args = () if user["role"] == "admin" else (user["id"],)
                    rows = conn.execute(f"""SELECT p.*, pa.name patient_name, pa.code patient_code FROM prescriptions p
                        JOIN patients pa ON pa.id=p.patient_id {owner_clause} ORDER BY p.created_at DESC LIMIT 100""", args).fetchall()
                    out = []
                    for r in rows:
                        out.append({"id": r["id"], "patient_id": r["patient_id"], "patient_name": r["patient_name"], "patient_code": r["patient_code"], "version": r["version"], "status": r["status"], "items": jload(r["items_json"], []), "alerts": jload(r["alerts_json"], []), "justification": r["justification"], "rule_version": r["rule_version"], "created_at": r["created_at"]})
                    return self.send_json(200, {"prescriptions": out})
                if path == "/api/adherence":
                    patient_id = parse_int_id(qs.get("patient_id", [0])[0] or 0, "Paciente")
                    self.assert_patient_access(conn, user, patient_id)
                    rows = conn.execute("SELECT * FROM adherence_events WHERE patient_id=? ORDER BY scheduled_at DESC", (patient_id,)).fetchall()
                    return self.send_json(200, {"events": [dict(r) for r in rows]})
                if path == "/api/admin/audit":
                    self.require_admin()
                    rows = conn.execute("SELECT * FROM audit ORDER BY id DESC LIMIT 200").fetchall()
                    return self.send_json(200, {"events": [{**dict(r), "details": jload(r["details"], {})} for r in rows]})
            finally:
                conn.close()
            raise ApiError(404, "Endpoint não encontrado")
        return self.serve_static(path)

    def handle_post(self):
        path = urlparse(self.path).path
        if path == "/api/auth/login":
            data = self.read_json()
            email = str(data.get("email", "")).strip().lower()[:254]
            password = str(data.get("password", ""))[:200]
            throttle_key = f"{email}|{self.client_address[0]}"
            wait = self.login_throttle.retry_after(throttle_key)
            if wait:
                raise ApiError(429, f"Muitas tentativas de login. Tente novamente em {max(1, wait // 60)} minuto(s).")
            conn = self.open_db()
            user = conn.execute("SELECT * FROM users WHERE email=?", (email,)).fetchone()
            if not verify_password_or_dummy(password, user["password_hash"] if user else None):
                conn.close()
                self.login_throttle.register_failure(throttle_key)
                raise ApiError(401, "E-mail ou senha inválidos")
            self.login_throttle.reset(throttle_key)
            token = secrets.token_urlsafe(32)
            conn.execute("DELETE FROM sessions WHERE expires_at<=?", (int(time.time()),))
            conn.execute("INSERT INTO sessions(token,user_id,expires_at) VALUES(?,?,?)", (token, user["id"], int(time.time()) + SESSION_TTL_SECONDS))
            audit(conn, user["id"], "login", "session", None, {})
            conn.commit(); conn.close()
            secure = "; Secure" if self.is_production() else ""
            headers = {"Set-Cookie": f"dose_safe_session={token}; Path=/; HttpOnly; SameSite=Lax; Max-Age={SESSION_TTL_SECONDS}{secure}"}
            return self.send_json(200, {"user": self.public_user(dict(user))}, headers)
        if path == "/api/auth/register":
            data = self.read_json()
            account = validate_registration(data)
            conn = self.open_db()
            try:
                cur = conn.execute("INSERT INTO users(name,email,password_hash,role,specialty,crm,created_at) VALUES(?,?,?,?,?,?,?)", (
                    account["name"], account["email"], hash_password(account["password"]), account["role"],
                    account["specialty"], account["crm"], now_iso()))
                audit(conn, cur.lastrowid, "create", "user", cur.lastrowid, {"role": account["role"]})
                conn.commit()
            except sqlite3.IntegrityError:
                raise ApiError(409, "E-mail já cadastrado")
            finally:
                conn.close()
            return self.send_json(201, {"ok": True})
        user = self.session_user()
        data = self.read_json()
        conn = self.open_db()
        try:
            if path == "/api/auth/logout":
                cookie = SimpleCookie(self.headers.get("Cookie")); morsel = cookie.get("dose_safe_session")
                if morsel: conn.execute("DELETE FROM sessions WHERE token=?", (morsel.value,))
                audit(conn, user["id"], "logout", "session", None, {})
                conn.commit()
                return self.send_json(200, {"ok": True}, {"Set-Cookie": "dose_safe_session=; Path=/; HttpOnly; SameSite=Lax; Max-Age=0"})
            if path == "/api/patients":
                fields = validate_patient_fields(conn, data)
                # Bloqueia escritas simultâneas ao selecionar o próximo código.
                conn.execute("BEGIN IMMEDIATE")
                code = str(data.get("code") or next_patient_code(conn)).strip()
                if not re.fullmatch(r'L-\d+', code):
                    raise ApiError(400, 'Identificador do paciente inválido')
                if conn.execute("SELECT 1 FROM patients WHERE code=?", (code,)).fetchone():
                    raise ApiError(409, 'Identificador do paciente já existe')
                cur = conn.execute("""INSERT INTO patients(owner_user_id,code,name,birth_date,sex,weight_kg,height_cm,weight_date,allergies,conditions,active_medications,created_at,updated_at,allergy_status)
                    VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)""", (user["id"], code, fields["name"], fields["birth_date"], fields["sex"], fields["weight_kg"], fields["height_cm"], fields["weight_date"], jdump(fields["allergies"]), jdump(fields["conditions"]), jdump(fields["active_medications"]), now_iso(), now_iso(), fields["allergy_status"]))
                audit(conn, user["id"], "create", "patient", cur.lastrowid, {})
                conn.commit()
                row = conn.execute("SELECT * FROM patients WHERE id=?", (cur.lastrowid,)).fetchone()
                return self.send_json(201, {"patient": patient_to_dict(row)})
            if path == "/api/prescriptions/screen":
                return self.send_json(200, screen_prescription(conn, user, data))
            if path == "/api/prescriptions/analyze":
                return self.send_json(200, analyze_draft(conn, user, data))
            if path == "/api/prescriptions":
                return self.send_json(201, save_prescription(conn, user, data))
            if path == "/api/dose/calculate":
                raise ApiError(410, "Calculadora genérica desativada: use referência específica por medicamento na prescrição")
            if path == "/api/dose/reference":
                try:
                    patient_id = int(data.get("patient_id") or 0)
                    medication_id = int(data.get("medication_id") or 0)
                except (TypeError, ValueError):
                    raise ApiError(400, "IDs inválidos")
                self.assert_patient_access(conn, user, patient_id)
                result = calculate_specific_reference(conn, patient_id, medication_id, data.get("indication"), data.get("egfr"))
                audit(conn, user["id"], "calculate_reference", "medication", medication_id, {"patient_id": patient_id, "rule": "LOSARTAN-PED-HTN-01"})
                conn.commit()
                return self.send_json(200, result)
            if path == "/api/adherence":
                patient_id = parse_int_id(data.get("patient_id") or 0, "Paciente")
                self.assert_patient_access(conn, user, patient_id)
                event = validate_adherence(conn, data, patient_id)
                cur = conn.execute("INSERT INTO adherence_events(patient_id,prescription_id,scheduled_at,recorded_at,status,note,created_by,created_at) VALUES(?,?,?,?,?,?,?,?)", (patient_id, event["prescription_id"], event["scheduled_at"] or now_iso(), event["recorded_at"] or now_iso(), data["status"], event["note"], user["id"], now_iso()))
                audit(conn, user["id"], "create", "adherence_event", cur.lastrowid, {"status": data["status"]})
                conn.commit()
                return self.send_json(201, {"id": cur.lastrowid})
            if path == "/api/admin/medications":
                self.require_admin()
                for key in ("generic_name", "form", "route", "source"):
                    if not str(data.get(key) or "").strip():
                        raise ApiError(400, "Campos obrigatórios ausentes")
                if any(len(str(data.get(k) or "")) > 200 for k in ("generic_name", "brand_name", "form", "route", "drug_class", "source", "source_version")):
                    raise ApiError(400, "Campo com tamanho acima do permitido")
                concentration = data.get("concentration_mg_ml")
                if concentration in ("", None):
                    concentration = None
                else:
                    try:
                        concentration = float(concentration)
                    except (TypeError, ValueError):
                        raise ApiError(400, "Concentração inválida")
                    if not (0 < concentration <= 100000):
                        raise ApiError(400, "Concentração inválida")
                name = str(data["generic_name"]).strip()
                if conn.execute("SELECT 1 FROM medications WHERE lower(generic_name)=lower(?)", (name,)).fetchone():
                    raise ApiError(409, "Medicamento já cadastrado")
                cur = conn.execute("INSERT INTO medications(generic_name,brand_name,form,concentration_mg_ml,route,drug_class,source,source_version) VALUES(?,?,?,?,?,?,?,?)", (
                    name, data.get("brand_name"), str(data["form"]).strip(), concentration, str(data["route"]).strip(),
                    data.get("drug_class"), str(data["source"]).strip(), str(data.get("source_version") or RULE_VERSION)))
                audit(conn, user["id"], "create", "medication", cur.lastrowid, {})
                conn.commit(); return self.send_json(201, {"id": cur.lastrowid})
            if path == "/api/admin/interactions":
                self.require_admin()
                rule = validate_interaction_rule(data)
                pair = tuple(sorted((fold(rule["med_a_generic"]), fold(rule["med_b_generic"]))))
                for existing in conn.execute("SELECT med_a_generic,med_b_generic FROM interactions WHERE active=1"):
                    if tuple(sorted((fold(existing[0]), fold(existing[1])))) == pair:
                        raise ApiError(409, "Já existe uma interação ativa para este par de medicamentos")
                cur = conn.execute("INSERT INTO interactions(med_a_generic,med_b_generic,severity,effect,recommendation,source,review_date,rule_version) VALUES(?,?,?,?,?,?,?,?)", (rule["med_a_generic"],rule["med_b_generic"],rule["severity"],rule["effect"],rule["recommendation"],rule["source"],rule["review_date"],RULE_VERSION))
                audit(conn,user["id"],"create","interaction",cur.lastrowid,{})
                conn.commit(); return self.send_json(201,{"id":cur.lastrowid})
            raise ApiError(404, "Endpoint não encontrado")
        finally:
            conn.close()

    def handle_put(self):
        path = urlparse(self.path).path
        user = self.session_user(); data = self.read_json(); conn = self.open_db()
        try:
            if path.startswith("/api/patients/"):
                pid = parse_int_id(path.rsplit("/", 1)[1], "Paciente")
                row = conn.execute("SELECT * FROM patients WHERE id=?", (pid,)).fetchone()
                if not row or (user["role"] != "admin" and row["owner_user_id"] != user["id"]): raise ApiError(404, "Paciente não encontrado")
                new = validate_patient_fields(conn, data, partial=True, existing_status=row["allergy_status"])
                merged = {f: new.get(f, row[f]) for f in ("name","birth_date","sex","weight_kg","height_cm","weight_date","allergy_status")}
                allergies = new.get("allergies", jload(row["allergies"], []))
                conditions = new.get("conditions", jload(row["conditions"], []))
                meds = new.get("active_medications", jload(row["active_medications"], []))
                conn.execute("UPDATE patients SET name=?,birth_date=?,sex=?,weight_kg=?,height_cm=?,weight_date=?,allergies=?,conditions=?,active_medications=?,allergy_status=?,updated_at=? WHERE id=?", (merged["name"],merged["birth_date"],merged["sex"],merged["weight_kg"],merged["height_cm"],merged["weight_date"],jdump(allergies),jdump(conditions),jdump(meds),merged["allergy_status"],now_iso(),pid))
                audit(conn,user["id"],"update","patient",pid,{})
                conn.commit(); return self.send_json(200,{"ok":True})
            raise ApiError(404,"Endpoint não encontrado")
        finally:
            conn.close()

    def assert_patient_access(self, conn, user, patient_id):
        return ensure_patient_access(conn, user, patient_id)

    def owner_scope(self, user):
        if user["role"] == "admin": return "", ()
        return "AND owner_user_id=?", (user["id"],)

    def public_user(self, u):
        if not u: return None
        return {"id":u["id"],"name":u["name"],"email":u["email"],"role":u["role"],"specialty":u.get("specialty") if isinstance(u,dict) else u["specialty"],"crm":u.get("crm") if isinstance(u,dict) else u["crm"]}

    def serve_static(self, path):
        if path.startswith("/api/"):
            raise ApiError(404, "Endpoint não encontrado")
        if path in ("", "/"): path = "/index.html"
        candidate = (FRONTEND / path.lstrip("/")).resolve()
        if FRONTEND not in candidate.parents and candidate != FRONTEND:
            raise ApiError(403, "Acesso inválido")
        if not candidate.exists() or not candidate.is_file():
            # Rotas do SPA (sem extensão) voltam ao index; arquivo inexistente é 404 de verdade.
            if Path(path).suffix:
                raise ApiError(404, "Arquivo não encontrado")
            candidate = FRONTEND / "index.html"
        content = candidate.read_bytes()
        ctype = mimetypes.guess_type(candidate.name)[0] or "application/octet-stream"
        if candidate.suffix == ".js":
            ctype = "application/javascript"
        self.send_response(200)
        self.send_header("Content-Type", ctype + ("; charset=utf-8" if ctype.startswith("text/") or ctype in ("application/javascript","application/json") else ""))
        self.send_header("Content-Length", str(len(content)))
        if candidate.suffix in (".png", ".svg", ".jpg", ".jpeg", ".webp", ".ico") or "vendor" in candidate.parts:
            # Imagens e bibliotecas de terceiros mudam raramente: permite cache curto.
            self.send_header("Cache-Control", "public, max-age=86400")
        else:
            # HTML/JS/CSS do app: sempre revalidar para não servir interface antiga.
            self.send_header("Cache-Control", "no-cache")
        self.security_headers()
        self.end_headers(); self.wfile.write(content)


