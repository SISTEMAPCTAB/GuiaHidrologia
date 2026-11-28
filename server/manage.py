"""Administración local. Ejecutar como el usuario de servicio, nunca desde la web."""
import argparse, getpass, os, re, secrets, sqlite3
from pathlib import Path
from datetime import datetime, timezone
from server.app import DB, db, now, password_hash

def admin(email, name, reset=False):
    email=email.strip().lower()
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+",email) or len(email)>254:
        raise SystemExit("Correo inválido")
    pw=getpass.getpass("Contraseña (mínimo 12 caracteres): ")
    if not 12<=len(pw)<=128 or pw!=getpass.getpass("Repetir contraseña: "):
        raise SystemExit("Contraseña inválida o diferente")
    with db() as c:
        existing=c.execute("SELECT id,is_admin FROM users WHERE email=?",(email,)).fetchone()
        if reset:
            if not existing: raise SystemExit("Cuenta inexistente")
            c.execute("UPDATE users SET password=? WHERE id=?",(password_hash(pw),existing["id"]))
            c.execute("DELETE FROM sessions WHERE user_id=?",(existing["id"],))
        else:
            if existing: raise SystemExit("La cuenta existe; no se modifica ni eleva su rol")
            c.execute("INSERT INTO users VALUES(?,?,?,?,?,?,1,?,?)",(secrets.token_hex(16),email,password_hash(pw),name,"AMH","Centro",now(),now()))
    print("Operación completada")

def backup(directory):
    folder=Path(directory).resolve()
    folder.mkdir(parents=True,exist_ok=True,mode=0o700)
    if folder.stat().st_mode & 0o077: raise SystemExit("Directorio de respaldo debe ser privado (0700)")
    stamp=datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    target=folder/f"guia-{stamp}.sqlite3"
    fd=os.open(target,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600)
    os.close(fd)
    try:
        with sqlite3.connect(DB) as src, sqlite3.connect(target) as dest:
            src.backup(dest)
            if dest.execute("PRAGMA integrity_check").fetchone()[0]!="ok": raise RuntimeError("Respaldo inválido")
    except Exception:
        target.unlink(missing_ok=True)
        raise
    print(target)

if __name__=="__main__":
    os.umask(0o077)
    p=argparse.ArgumentParser()
    sub=p.add_subparsers(dest="command",required=True)
    a=sub.add_parser("create-admin"); a.add_argument("email"); a.add_argument("name")
    a=sub.add_parser("reset-password"); a.add_argument("email")
    a=sub.add_parser("backup"); a.add_argument("--directory",default="/var/lib/guia-hidrologia/backups")
    args=p.parse_args()
    if args.command=="backup": backup(args.directory)
    else: admin(args.email,getattr(args,"name",""),args.command=="reset-password")
