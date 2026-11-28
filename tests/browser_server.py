"""Servidor exclusivamente de pruebas: archivos públicos y API temporal."""
from pathlib import Path
import os
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from server.app import app as api

root = Path(__file__).resolve().parents[1]
site = Path(os.environ["GUIA_TEST_PUBLIC"])
app = FastAPI()
app.mount("/guia-hidrologia/api", api)
app.mount("/guia-hidrologia", StaticFiles(directory=site, html=True), name="guide")
