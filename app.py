import os
import secrets
import sqlite3
import hmac
from pathlib import Path
from datetime import datetime, timezone
from dotenv import load_dotenv
load_dotenv(Path(__file__).with_name('.env'))
from flask import Flask, render_template, request, jsonify, session, redirect, url_for
from openai import OpenAI
from almacenamiento import EN_AZURE, ruta_bd, inicializar, conexion, reservar
from azure_config import endpoint_v1

app = Flask(__name__)
CLAVE = os.getenv('FLASK_SECRET_KEY','').strip()
DEMO = os.getenv('DEMO_PASSWORD','').strip()
PROTEGIDO = EN_AZURE or bool(DEMO)
if PROTEGIDO and (len(CLAVE)<32 or len(DEMO)<12):
    raise RuntimeError('Configura FLASK_SECRET_KEY (32+ caracteres) y DEMO_PASSWORD (12+ caracteres) antes de publicar.')
app.secret_key = CLAVE or secrets.token_hex(32)
app.config.update(MAX_CONTENT_LENGTH=65536, SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE='Lax', SESSION_COOKIE_SECURE=EN_AZURE or os.getenv('HTTPS_ONLY')=='1')
BD = ruta_bd()
inicializar(BD)
PROMPT='''Eres el asistente virtual de un proyecto académico SENATI, orientado a estudiantes y postulantes de Huancayo, Perú. Responde en español directamente, con claridad y amabilidad, en aproximadamente 120 palabras. Explica carreras, programación, inteligencia artificial, matrícula, prácticas y oportunidades laborales. Aprovecha tus conocimientos generales y conserva el contexto. Distingue información general de datos vigentes de la sede. No inventes tarifas, fechas, requisitos ni disponibilidad de carreras. Si falta un dato exacto, explica lo que sí sabes y orienta hacia https://www.senati.edu.pe/. No afirmes realizar trámites oficiales. Usa texto simple, sin marcas Markdown, para facilitar la lectura en voz alta. No solicites datos personales, contraseñas, documentos ni información sensible.'''
CATEGORIAS=('Matrícula','Admisión','Carreras','Horarios','Trámites','Soporte académico','Otros')

def csrf():
    session.setdefault('csrf',secrets.token_hex(24))
    session.setdefault('sid',secrets.token_hex(24))
    return session['csrf']

def coincide(a,b):
    return isinstance(a,str) and isinstance(b,str) and hmac.compare_digest(a.encode('utf-8'),b.encode('utf-8'))

def autorizado():
    return bool(session.get('csrf')) and coincide(session['csrf'],request.headers.get('X-CSRF',''))

@app.before_request
def proteger():
    if PROTEGIDO and not session.get('demo_ok') and request.endpoint not in ('static','acceso'):
        if request.path.startswith('/api/'):
            return jsonify(error='Sesión no autorizada. Ingresa nuevamente.'),401
        return redirect(url_for('acceso'))

@app.after_request
def cabeceras(resp):
    resp.headers['X-Content-Type-Options']='nosniff'
    resp.headers['Referrer-Policy']='same-origin'
    resp.headers['X-Frame-Options']='DENY'
    resp.headers['Content-Security-Policy']="default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; connect-src 'self'; frame-ancestors 'none'; base-uri 'self'; form-action 'self'"
    if request.endpoint!='static': resp.headers['Cache-Control']='no-store'
    return resp

@app.errorhandler(413)
def demasiado_grande(_):
    return jsonify(error='Solicitud demasiado grande.'),413

@app.errorhandler(sqlite3.Error)
def fallo_bd(e):
    app.logger.error('Error SQLite: %s',type(e).__name__)
    return jsonify(error='El almacenamiento no está disponible. Intenta nuevamente.'),503

@app.route('/acceso',methods=['GET','POST'])
def acceso():
    if not PROTEGIDO or session.get('demo_ok'): return redirect(url_for('inicio'))
    token=csrf(); error=''; code=200
    if request.method=='POST':
        if not coincide(token,request.form.get('csrf','')): error='Recarga la página.'; code=403
        elif not reservar(BD,'login',[(session['sid'],5,300),('global',40,300)]): error='Demasiados intentos. Intenta en unos minutos.'; code=429
        elif coincide(DEMO,request.form.get('password','')):
            session.clear(); session['demo_ok']=True; csrf(); return redirect(url_for('inicio'))
        else: error='Contraseña incorrecta.'; code=401
    return render_template('acceso.html',csrf=token,error=error),code

@app.post('/salir')
def salir():
    if not coincide(session.get('csrf',''),request.form.get('csrf','')) or not session.get('csrf'): return 'Solicitud inválida',403
    session.clear(); return redirect(url_for('inicio'))

@app.get('/')
def inicio(): return render_template('index.html',csrf=csrf(),protegido=PROTEGIDO)

@app.get('/api/estado')
def estado():
    with conexion(BD) as con: con.execute('SELECT 1').fetchone()
    try: endpoint_v1(os.getenv('AZURE_OPENAI_ENDPOINT','')); configurado=bool(os.getenv('AZURE_OPENAI_API_KEY'))
    except ValueError: configurado=False
    return jsonify(servidor='Activo',base_de_datos='SQLite',azure_configurado=configurado,nota='Configuración presente; no verifica conexión con Azure.')

@app.post('/api/chat')
def chat():
    if not autorizado(): return jsonify(error='Recarga la página.'),403
    data=request.get_json(silent=True)
    if not isinstance(data,dict): return jsonify(error='Solicitud inválida.'),400
    texto=data.get('texto',''); historial=data.get('historial',[])
    if not isinstance(texto,str) or not texto.strip() or len(texto)>2000: return jsonify(error='Escribe una pregunta de hasta 2000 caracteres.'),400
    mensajes=[{'role':'system','content':PROMPT}]
    if isinstance(historial,list):
        for m in historial[-12:]:
            if isinstance(m,dict) and m.get('role') in ('user','assistant') and isinstance(m.get('content'),str): mensajes.append({'role':m['role'],'content':m['content'][:2000]})
    mensajes.append({'role':'user','content':texto.strip()})
    clave=os.getenv('AZURE_OPENAI_API_KEY','').strip()
    try: endpoint=endpoint_v1(os.getenv('AZURE_OPENAI_ENDPOINT',''))
    except ValueError: return jsonify(error='Configura el endpoint de Azure en el servidor.'),503
    if not clave or clave.startswith('PEGA_'): return jsonify(error='Configura la clave de Azure en el servidor.'),503
    if not reservar(BD,'chat',[(session['sid'],5,60),('global',100,86400)]): return jsonify(error='Límite de consultas alcanzado. Intenta más tarde.'),429
    try:
        with OpenAI(api_key=clave,base_url=endpoint,timeout=30,max_retries=0) as client:
            r=client.chat.completions.create(model=os.getenv('AZURE_OPENAI_MODEL','gpt-4.1'),messages=mensajes,max_tokens=450,temperature=.5)
        respuesta=r.choices[0].message.content
        if not respuesta: return jsonify(error='No se recibió texto. Intenta nuevamente.'),502
        return jsonify(respuesta=respuesta)
    except Exception as e:
        code=getattr(e,'status_code',None)
        app.logger.warning('Fallo Azure: %s (HTTP %s)',type(e).__name__,code)
        return jsonify(error={401:'Azure rechazó la clave o el endpoint.',403:'Azure rechazó el acceso al recurso.',404:'Azure no encuentra el modelo implementado.',429:'Límite de Azure alcanzado. Intenta más tarde.'}.get(code,'No se pudo consultar Azure. Verifica la conexión.')),502

@app.post('/api/solicitudes')
def guardar():
    if not autorizado(): return jsonify(error='Recarga la página.'),403
    d=request.get_json(silent=True)
    if not isinstance(d,dict): return jsonify(error='Datos inválidos.'),400
    n,c,s=(d.get(k,'') for k in ('estudiante','categoria','solicitud'))
    if not all(isinstance(x,str) and x.strip() for x in (n,c,s)) or len(n)>120 or len(s)>2000 or c not in CATEGORIAS: return jsonify(error='Revisa los campos.'),400
    if not reservar(BD,'solicitud',[(session['sid'],5,3600),('global',100,86400)]): return jsonify(error='Límite de registros alcanzado.'),429
    with conexion(BD) as con:
        cur=con.execute('INSERT INTO solicitudes (estudiante,categoria,solicitud,fecha) VALUES (?,?,?,?)',(n.strip(),c,s.strip(),datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S')))
        id_=cur.lastrowid
    return jsonify(id=id_),201

if __name__=='__main__': app.run(host='127.0.0.1',port=5000,debug=False)
