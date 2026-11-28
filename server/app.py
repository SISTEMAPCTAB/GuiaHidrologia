"""Backend independiente de la guía. No usar la base de datos del modelo."""
import os, sqlite3, secrets, hashlib, hmac, json, time, re
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from fastapi import FastAPI, Request, HTTPException, Response
from fastapi.responses import JSONResponse

DB = Path(os.environ.get("GUIA_DB", "/var/lib/guia-hidrologia/guia.sqlite3"))
PREFIX = os.environ.get("GUIA_PREFIX", "/guia-hidrologia").rstrip("/")
COOKIE = "amh_guia_session"
REQUIRED = json.loads('{"0":["mini"],"1":["mini","lluvia"],"2":["mini","enos"],"3":["mini"],"4":["mini"],"5":["mini","comparator"],"6":["mini","route"],"7":["mini","route","time"],"8":["mini","lluvia","scenario"],"9":["mini","chontalpa"],"10":["mini","scenario","water"],"11":["mini","comparator"],"12":["mini","hydro"],"13":["mini","scenario"],"14":["mini"],"15":["mini","cases"],"16":["mini","tools"],"17":["mini"]}')
app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)

def now():
    return datetime.now(timezone.utc).isoformat()

@contextmanager
def db():
    DB.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    c = sqlite3.connect(DB, timeout=15)
    c.row_factory = sqlite3.Row
    c.execute("PRAGMA foreign_keys=ON")
    try:
        yield c
        c.commit()
    except Exception:
        c.rollback()
        raise
    finally:
        c.close()

def init():
    with db() as c:
        c.execute("PRAGMA journal_mode=WAL")
        c.executescript("""
        CREATE TABLE IF NOT EXISTS users(id TEXT PRIMARY KEY,email TEXT UNIQUE NOT NULL, password TEXT NOT NULL,full_name TEXT NOT NULL,institution TEXT,municipality TEXT,is_admin INTEGER DEFAULT 0,created_at TEXT,last_access_at TEXT);
        CREATE TABLE IF NOT EXISTS sessions(token TEXT PRIMARY KEY,user_id TEXT REFERENCES users(id),expires INTEGER);
        CREATE TABLE IF NOT EXISTS activities(user_id TEXT REFERENCES users(id),module_index INTEGER,activity_id TEXT,completed_at TEXT,PRIMARY KEY(user_id,module_index,activity_id));
        CREATE TABLE IF NOT EXISTS attempts(id INTEGER PRIMARY KEY,user_id TEXT REFERENCES users(id),score INTEGER,correct_count INTEGER,total_questions INTEGER,approved INTEGER,created_at TEXT);
        CREATE TABLE IF NOT EXISTS certificates(user_id TEXT PRIMARY KEY REFERENCES users(id),folio TEXT UNIQUE,course_code TEXT,score INTEGER,issued_at TEXT);
        CREATE TABLE IF NOT EXISTS exam_forms(user_id TEXT PRIMARY KEY REFERENCES users(id),form_id TEXT NOT NULL,questions TEXT NOT NULL,created INTEGER NOT NULL);
        CREATE TABLE IF NOT EXISTS throttles(key TEXT PRIMARY KEY,window INTEGER,count INTEGER);
        """)
init()

def password_hash(password, salt=None):
    salt = salt or secrets.token_hex(16)
    return salt + ":" + hashlib.scrypt(password.encode(),salt=bytes.fromhex(salt),n=16384,r=8,p=1).hex()

def token_hash(token):
    return hashlib.sha256(token.encode()).hexdigest()

def limit(c,key,max_count=10,seconds=900):
    t=int(time.time())//seconds
    c.execute("INSERT INTO throttles VALUES(?,?,1) ON CONFLICT(key) DO UPDATE SET count=CASE WHEN window=excluded.window THEN count+1 ELSE 1 END,window=excluded.window",(key,t))
    n=c.execute("SELECT count FROM throttles WHERE key=?",(key,)).fetchone()[0]
    c.commit()
    if n>max_count: raise HTTPException(429,"Demasiados intentos. Intenta más tarde.")

def profile(u):
    return {k:u[k] for k in ("id","email","full_name","institution","municipality","is_admin","created_at","last_access_at")}

def user(c,req,admin=False):
    token=req.cookies.get(COOKIE,"")
    u=c.execute("SELECT u.* FROM users u JOIN sessions s ON s.user_id=u.id WHERE s.token=? AND s.expires>?",(token_hash(token),int(time.time()))).fetchone()
    if not u or (admin and not u["is_admin"]): raise HTTPException(401,"Acceso no autorizado")
    return u

def session(c,u,response):
    token=secrets.token_urlsafe(32)
    c.execute("DELETE FROM sessions WHERE expires<?",(int(time.time()),))
    c.execute("INSERT INTO sessions VALUES(?,?,?)",(token_hash(token),u["id"],int(time.time())+604800))
    response.set_cookie(COOKIE,token,max_age=604800,httponly=True,secure=True,samesite="strict",path=PREFIX+"/")
    return {"user":profile(u)}

@app.middleware("http")
async def guard(req,call_next):
    if req.method not in ("GET","HEAD","OPTIONS"):
        origin=req.headers.get("origin")
        expected=os.environ.get("GUIA_ORIGIN")
        if not expected or origin!=expected:
            return JSONResponse({"detail":"Origen no autorizado"},403)
    response=await call_next(req)
    response.headers["Cache-Control"]="no-store"
    return response

@app.get("/health")
def health():
    return {"ok":True,"service":"guia-hidrologia"}

@app.post("/register")
def register(body:dict,req:Request,response:Response):
    email=str(body.get("email","")).strip().lower()
    pw=str(body.get("password",""))
    name=str(body.get("full_name","")).strip()
    municipality=str(body.get("municipality","")).strip()
    institution=str(body.get("institution","")).strip()
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+",email) or len(email)>254 or not 8<=len(pw)<=128 or not 1<=len(name)<=150 or not 1<=len(municipality)<=100 or len(institution)>200:
        raise HTTPException(400,"Revisa los campos del registro")
    with db() as c:
        limit(c,"register:"+str(req.client.host),15)
        uid=secrets.token_hex(16)
        try:
            c.execute("INSERT INTO users VALUES(?,?,?,?,?,?,0,?,?)",(uid,email,password_hash(pw),name,institution,municipality,now(),now()))
        except sqlite3.IntegrityError:
            raise HTTPException(409,"No se pudo crear la cuenta; intenta ingresar")
        return session(c,c.execute("SELECT * FROM users WHERE id=?",(uid,)).fetchone(),response)

@app.post("/login")
def login(body:dict,req:Request,response:Response):
    email=str(body.get("email","")).strip().lower()
    pw=str(body.get("password",""))
    with db() as c:
        limit(c,"login:"+str(req.client.host),30)
        limit(c,"account:"+hashlib.sha256(email.encode()).hexdigest(),10)
        u=c.execute("SELECT * FROM users WHERE email=?",(email,)).fetchone()
        if not u or len(pw)>128 or not hmac.compare_digest(password_hash(pw,u["password"].split(":")[0]),u["password"]):
            raise HTTPException(401,"Correo o contraseña incorrectos")
        c.execute("UPDATE users SET last_access_at=? WHERE id=?",(now(),u["id"]))
        return session(c,u,response)

@app.post("/logout")
def logout(req:Request,response:Response):
    with db() as c:
        c.execute("DELETE FROM sessions WHERE token=?",(token_hash(req.cookies.get(COOKIE,"")),))
    response.delete_cookie(COOKIE,path=PREFIX+"/")
    return {"ok":True}

@app.get("/me")
def me(req:Request):
    with db() as c:
        return {"user":profile(user(c,req))}

def state(c,uid):
    acts=[dict(x) for x in c.execute("SELECT module_index,activity_id,completed_at FROM activities WHERE user_id=?",(uid,))]
    completed=[int(i) for i,required in REQUIRED.items() if set(required)<={a["activity_id"] for a in acts if a["module_index"]==int(i)}]
    attempts=[dict(x) for x in c.execute("SELECT score,correct_count,total_questions,approved,created_at FROM attempts WHERE user_id=? ORDER BY id DESC",(uid,))]
    cert=c.execute("SELECT * FROM certificates WHERE user_id=?",(uid,)).fetchone()
    return {"completed_modules":completed,"activities":acts,"attempts":attempts,"certificate":dict(cert) if cert else None}

@app.get("/progress")
def progress(req:Request):
    with db() as c:
        return state(c,user(c,req)["id"])

@app.post("/activity")
def activity(body:dict,req:Request):
    i=body.get("module_index")
    a=body.get("activity_id")
    if type(i) is not int or a not in REQUIRED.get(str(i),[]): raise HTTPException(400,"Actividad inválida")
    with db() as c:
        u=user(c,req); uid=u["id"]
        if u["is_admin"]: raise HTTPException(403,"Cuenta administrativa")
        c.execute("BEGIN IMMEDIATE")
        if i>0 and i-1 not in state(c,uid)["completed_modules"]: raise HTTPException(403,"Completa el módulo anterior")
        if a=="mini":
            try: mini=json.loads(os.environ["GUIA_MINI_KEY"])
            except (KeyError,ValueError): raise HTTPException(503,"Mini evaluación pendiente de configuración")
            if not isinstance(mini,list) or len(mini)!=18 or any(type(x) is not int or x not in range(4) for x in mini): raise HTTPException(503,"Mini evaluación no configurada")
            answer=body.get("answer")
            if type(answer) is not int or answer!=mini[i]: raise HTTPException(400,"Respuesta incorrecta")
        c.execute("INSERT OR IGNORE INTO activities VALUES(?,?,?,?)",(uid,i,a,now()))
        c.execute("UPDATE users SET last_access_at=? WHERE id=?",(now(),uid))
        return state(c,uid)

def private_bank():
    try:
        bank=json.loads(Path(os.environ["GUIA_EXAM_BANK"]).read_text())
        if not isinstance(bank,list) or len(bank)<60: raise ValueError()
        for q in bank:
            if not isinstance(q["q"],str) or not q["q"].strip() or not isinstance(q["o"],list) or len(q["o"])!=4 or any(not isinstance(x,str) or not x.strip() for x in q["o"]) or len(set(q["o"]))!=4 or type(q["a"]) is not int or q["a"] not in range(4): raise ValueError()
        if len({q["q"].strip().casefold() for q in bank})!=len(bank): raise ValueError()
        return bank
    except (OSError,KeyError,ValueError,TypeError):
        raise HTTPException(503,"Banco académico pendiente de configuración")

def exam_access(c,req):
    u=user(c,req); uid=u["id"]
    if u["is_admin"]: raise HTTPException(403,"Cuenta administrativa")
    p=state(c,uid)
    if len(p["completed_modules"])!=18: raise HTTPException(403,"Completa los 18 módulos")
    if p["certificate"]: raise HTTPException(409,"Ya tienes un diploma. Consulta tu folio.")
    if p["attempts"]:
        last=datetime.fromisoformat(p["attempts"][0]["created_at"]).timestamp()
        if time.time()-last<300: raise HTTPException(429,"Espera cinco minutos desde el último intento.")
    return uid

@app.get("/exam/form")
def exam_form(req:Request):
    with db() as c:
        c.execute("BEGIN IMMEDIATE")
        uid=exam_access(c,req)
        row=c.execute("SELECT * FROM exam_forms WHERE user_id=?",(uid,)).fetchone()
        if row and int(time.time())-row["created"]<7200:
            form_id=row["form_id"]; questions=json.loads(row["questions"])
        else:
            rng=secrets.SystemRandom()
            questions=[]
            positions=[0,1,2,3]*5
            while True:
                rng.shuffle(positions)
                if not any(positions[i]==positions[i+1]==positions[i+2] for i in range(18)):
                    break
            for q,pos in zip(rng.sample(private_bank(),20),positions):
                order=[j for j in range(4) if j!=q["a"]]
                rng.shuffle(order)
                order.insert(pos,q["a"])
                questions.append({"q":q["q"],"o":[q["o"][j] for j in order],"a":pos})
            form_id=secrets.token_urlsafe(24)
            c.execute("INSERT OR REPLACE INTO exam_forms VALUES(?,?,?,?)",(uid,form_id,json.dumps(questions,ensure_ascii=False),int(time.time())))
        return {"form_id":form_id,"questions":[{"q":q["q"],"o":q["o"]} for q in questions]}

@app.post("/exam")
def exam(body:dict,req:Request):
    answers=body.get("answers")
    if not isinstance(answers,list) or len(answers)!=20 or any(type(x) is not int or x not in range(4) for x in answers): raise HTTPException(400,"Respuestas inválidas")
    with db() as c:
        c.execute("BEGIN IMMEDIATE")
        uid=exam_access(c,req)
        row=c.execute("SELECT * FROM exam_forms WHERE user_id=?",(uid,)).fetchone()
        if not row or row["form_id"]!=body.get("form_id") or int(time.time())-row["created"]>=7200: raise HTTPException(409,"Evaluación vencida. Abre nuevamente el módulo de examen.")
        key=[q["a"] for q in json.loads(row["questions"])]
        c.execute("DELETE FROM exam_forms WHERE user_id=?",(uid,))
        correct=sum(a==b for a,b in zip(answers,key)); score=correct*5; approved=score>=80; date=now()
        c.execute("INSERT INTO attempts(user_id,score,correct_count,total_questions,approved,created_at) VALUES(?,?,?,?,?,?)",(uid,score,correct,20,int(approved),date))
        if approved:
            c.execute("INSERT OR IGNORE INTO certificates VALUES(?,?,?,?,?)",(uid,"AMH-HID-2026-"+secrets.token_hex(12).upper(),"AMH-HID-2026",score,date))
        cert=state(c,uid)["certificate"]
        return {"score":score,"correct":correct,"total":20,"approved":approved,"created_at":date,"certificate":cert}

@app.get("/verify")
def verify(folio:str):
    with db() as c:
        row=c.execute("SELECT c.folio,c.score,c.issued_at,u.full_name FROM certificates c JOIN users u ON u.id=c.user_id WHERE c.folio=?",(folio,)).fetchone()
        if not row: raise HTTPException(404,"Diploma no encontrado")
        return {**dict(row),"course_name":"Guía Interactiva de Hidrología e Inundaciones de Tabasco"}

@app.get("/admin/dashboard")
def dashboard(req:Request):
    with db() as c:
        user(c,req,True)
        out=[]
        for u in c.execute("SELECT * FROM users WHERE is_admin=0"):
            p=state(c,u["id"]); a=p["attempts"]; cert=p["certificate"]; n=len(p["completed_modules"])
            out.append({**profile(u),"user_id":u["id"],"completed_count":n,"progress_pct":round(n*100/18),"attempt_count":len(a),"latest_score":a[0]["score"] if a else None,"approved":bool(cert),"folio":cert["folio"] if cert else None})
        return out

@app.get("/admin/detail/{uid}")
def detail(uid:str,req:Request):
    with db() as c:
        user(c,req,True)
        u=c.execute("SELECT * FROM users WHERE id=? AND is_admin=0",(uid,)).fetchone()
        if not u: raise HTTPException(404,"No encontrado")
        return {"profile":profile(u),**state(c,uid)}
