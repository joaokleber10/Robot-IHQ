"""Teste no Windows: entra como admin, desliga pelo painel e confere que robô e painel pararam."""
import http.cookiejar
import json
import ssl
import sys
import time
import urllib.request as u
from pathlib import Path

from dotenv import dotenv_values

BASE = "https://127.0.0.1:8000/api/v1"
env = dotenv_values(".env")
abrir = u.build_opener(u.HTTPSHandler(context=ssl._create_unverified_context()),
                       u.HTTPCookieProcessor(http.cookiejar.CookieJar()))
corpo = json.dumps({"usuario": env["ADMIN_USUARIO"], "senha": env["ADMIN_SENHA_INICIAL"]}).encode()
abrir.open(u.Request(f"{BASE}/auth/login", corpo, {"Content-Type": "application/json"}))
print("login admin ok")
pids = json.loads(Path("backend/dados/processos.json").read_text(encoding="utf-8-sig"))
print("desligar:", abrir.open(u.Request(f"{BASE}/sistema/desligar", b"", method="POST")).status)
time.sleep(5)
try:
    abrir.open(f"{BASE}/health", timeout=3)
    sys.exit("FALHOU: o painel continuou respondendo")
except OSError:
    print("painel desligado")
import subprocess  # noqa: E402
for nome, pid in pids.items():
    vivo = str(pid) in subprocess.run(["tasklist", "/FI", f"PID eq {pid}"], capture_output=True, text=True).stdout
    print(nome, pid, "vivo" if vivo else "encerrado")
    if vivo:
        sys.exit(f"FALHOU: processo {nome} continuou rodando")
if Path("backend/dados/processos.json").exists():
    sys.exit("FALHOU: processos.json ficou")
print("TUDO OK")
