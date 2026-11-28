#!/usr/bin/env python3
"""Generar un paquete de instalación local. No instala ni modifica servicios."""
from pathlib import Path
import argparse, shutil, tarfile, tempfile, hashlib
ROOT=Path(__file__).resolve().parents[1]
FILES=["index.html","config.js","manifest.webmanifest","service-worker.js","favicon.ico"]
DIRS=["js","images","icons","admin","verificar"]
SERVER=["app.py","manage.py","requirements.txt","README.md","guia-hidrologia.service.example","guia-backup.service.example","guia-backup.timer.example","nginx-location.example"]
def build(out):
    out=Path(out).resolve()
    out.parent.mkdir(parents=True,exist_ok=True)
    if out.exists(): raise SystemExit("El paquete ya existe; no se sobrescribe")
    with tempfile.TemporaryDirectory() as tmp:
        base=Path(tmp)/"guia-hidrologia"
        public=base/"public"
        backend=base/"server"
        public.mkdir(parents=True)
        backend.mkdir()
        for name in FILES: shutil.copy2(ROOT/name,public/name)
        for name in DIRS:
            source=ROOT/name
            for item in source.rglob("*"):
                if item.is_symlink(): raise RuntimeError("Enlace inesperado")
                if item.is_file() and item.suffix.lower() in {".js",".html",".css",".png",".jpg",".jpeg",".webp",".svg",".ico",".woff",".woff2"}:
                    target=public/name/item.relative_to(source)
                    target.parent.mkdir(parents=True,exist_ok=True)
                    shutil.copy2(item,target)
        for name in SERVER: shutil.copy2(ROOT/"server"/name,backend/name)
        with tarfile.open(out,"x:gz") as tar: tar.add(base,arcname=base.name)
    print(hashlib.sha256(out.read_bytes()).hexdigest(),out.name)
if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("output")
    build(p.parse_args().output)
