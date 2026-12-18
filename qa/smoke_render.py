"""Verificação local do comando de inicialização e HTTP em modo produção.
Não cria recursos Render e não testa HTTPS externo. Banco descartável.
Executar da raiz: python qa/smoke_render.py
"""
import http.client
import json
import os
import secrets
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

def call(port, method, path, payload=None, cookie=None):
    headers = {'Content-Type': 'application/json'}
    if cookie: headers['Cookie'] = cookie
    with_socket = http.client.HTTPConnection('127.0.0.1', port, timeout=8)
    try:
        with_socket.request(method, path, json.dumps(payload).encode() if payload is not None else None, headers)
        response = with_socket.getresponse()
        status, body, hdr = response.status, response.read(), dict(response.getheaders())
        return status, body, hdr
    finally:
        with_socket.close()

def decoded(result, expected):
    status, body, headers = result
    assert status == expected, (status, body[:400])
    return json.loads(body), headers

def main():
    with tempfile.TemporaryDirectory() as temp:
        with socket.socket() as s:
            s.bind(('127.0.0.1',0)); port=s.getsockname()[1]
        password = secrets.token_urlsafe(24)
        env = dict(os.environ, DOSE_SAFE_PRODUCTION='1', DOSE_SAFE_HOST='0.0.0.0', PORT=str(port),
                   DOSE_SAFE_ADMIN_EMAIL='qa-admin@example.invalid', DOSE_SAFE_ADMIN_PASSWORD=password,
                   DOSE_SAFE_DB_PATH=str(Path(temp)/'data'/'dose_safe.db'))
        def start():
            proc=subprocess.Popen([sys.executable,'-u','server.py'],cwd=ROOT,env=env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
            for _ in range(100):
                if proc.poll() is not None: raise RuntimeError('Servidor encerrou durante inicialização')
                try:
                    if call(port,'GET','/api/health')[0]==200: return proc
                except OSError: pass
                time.sleep(.1)
            proc.terminate();proc.wait();raise RuntimeError('Health check não respondeu')
        def login(email,pw):
            data,h=decoded(call(port,'POST','/api/auth/login',{'email':email,'password':pw}),200)
            cookie=h['Set-Cookie']; assert all(x in cookie for x in ['Secure','HttpOnly','SameSite=Lax'])
            # HTTPS é terminado pelo proxy Render; em HTTP de teste enviamos manualmente o cookie.
            return cookie.split(';')[0],data['user']
        proc=start()
        try:
            health,h=decoded(call(port,'GET','/api/health'),200)
            assert health['app_version']=='1.9.0' and health['schema_version']=='1' and health['demo_mode'] is False
            assert 'Strict-Transport-Security' in h
            for path,mime in [('/','text/html'),('/responsive.css','text/css'),('/styles.css','text/css'),('/js/main.js','application/javascript'),('/vendor/react.production.min.js','application/javascript'),('/assets/logo-mark.png','image/png')]:
                status,body,h=call(port,'GET',path);assert status==200 and body and mime in h['Content-Type'],(path,status,h)
            assert call(port,'GET','/api/patients')[0]==401
            assert call(port,'POST','/api/auth/login',{'email':'claudio@dosesafe.local','password':'DoseSafe123!'})[0]==401
            admin,user=login(env['DOSE_SAFE_ADMIN_EMAIL'],password);assert user['role']=='admin'
            data,_=decoded(call(port,'GET','/api/patients',cookie=admin),200);assert not data['patients']
            account={'name':'Conta QA Fictícia','email':'qa-student@example.invalid','password':password,'role':'student'}
            decoded(call(port,'POST','/api/auth/register',account),201)
            cookie,_=login(account['email'],password)
            data,_=decoded(call(port,'GET','/api/medications',cookie=cookie),200);assert len(data['medications'])==100
            ids={x['generic_name']:x['id'] for x in data['medications']}
            patient,_=decoded(call(port,'POST','/api/patients',{'name':'Paciente Fictício QA','birth_date':'1980-01-01','weight_kg':70,'allergy_status':'nenhuma'},cookie),201)
            pid=patient['patient']['id']
            item={'medication_id':ids['Dipirona'],'form_kind':'tablet','dose_unit':'comprimido(s)','dispense_unit':'comprimido(s)','strength_unit':'mg','strength_value':500,'dose_quantity':1,'dispense_quantity':12,'route':'oral','frequency':'6/6h','duration_mode':'days','duration_days':3,'indication':'dor','presentation':'p','presentation_label':'p','dispense_mode':'auto'}
            assert call(port,'POST','/api/prescriptions',{'patient_id':pid,'items':[dict(item,dose_quantity=3,dispense_quantity=36,indication='')],'reviewed':True},cookie)[0]==409
            saved,_=decoded(call(port,'POST','/api/prescriptions',{'patient_id':pid,'items':[item]},cookie),201)
            rxid=saved['id']
            status,pdf,h=call(port,'GET',f'/api/prescriptions/{rxid}/pdf',cookie=cookie)
            assert status==200 and pdf.startswith(b'%PDF-') and pdf.rstrip().endswith(b'%%EOF')
            assert h['Content-Type']=='application/pdf' and 'attachment' in h['Content-Disposition']
            print('PASS: modo produção, health 1.9.0, arquivos estáticos, conta demo ausente, cadastro/login, cookie seguro, catálogo, paciente, bloqueio HTTP 409 e PDF autenticado.')
            proc.terminate();proc.wait(timeout=5);proc=start()
            cookie,_=login(account['email'],password)
            patients,_=decoded(call(port,'GET','/api/patients',cookie=cookie),200)
            assert any(x['id']==pid for x in patients['patients'])
            history,_=decoded(call(port,'GET','/api/prescriptions',cookie=cookie),200)
            assert any(x['id']==rxid for x in history['prescriptions'])
            assert call(port,'GET',f'/api/prescriptions/{rxid}/pdf',cookie=cookie)[0]==200
            decoded(call(port,'POST','/api/auth/logout',{},cookie),200)
            assert call(port,'GET','/api/patients',cookie=cookie)[0]==401
            print('PASS: dados e PDF preservados após reiniciar com o mesmo arquivo SQLite; logout invalida sessão.')
        finally:
            proc.terminate();proc.wait(timeout=5)
if __name__=='__main__': main()
