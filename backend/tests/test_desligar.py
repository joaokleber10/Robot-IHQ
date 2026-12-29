"""Botão "Desligar robô" do painel (pedido do João, 22/12/2026)."""
import json

from app.routers import sistema


def _preparar(monkeypatch, ambiente, com_arquivo=True):
    mortos, timers = [], []
    monkeypatch.setattr(sistema.os, "kill", lambda pid, sig: mortos.append(pid))

    class TimerFalso:
        def __init__(self, atraso, func):
            timers.append(func)

        def start(self):
            pass
    monkeypatch.setattr(sistema.threading, "Timer", TimerFalso)
    monkeypatch.setattr(sistema.os, "_exit", lambda c: mortos.append(("exit", c)))
    arq = ambiente / "dados" / "processos.json"
    if com_arquivo:
        arq.parent.mkdir(parents=True, exist_ok=True)
        arq.write_text("\ufeff" + json.dumps({"api": 111, "robo": 222}), encoding="utf-8")  # PowerShell grava com BOM
    return mortos, timers, arq


def test_admin_desliga_robo_e_painel(logado, monkeypatch, ambiente):
    mortos, timers, arq = _preparar(monkeypatch, ambiente)
    assert logado.get("/api/v1/health").json()["pode_desligar"] is True
    r = logado.post("/api/v1/sistema/desligar")
    assert r.status_code == 202, r.text
    assert mortos == [222]  # o robô na hora; a API só depois de responder
    timers[0]()
    assert mortos == [222, 111, ("exit", 0)] and not arq.exists()


def test_operador_nao_desliga(logado, monkeypatch, ambiente):
    mortos, _, _ = _preparar(monkeypatch, ambiente)
    logado.post("/api/v1/usuarios", json={"nome": "ana.op", "senha": "senha-operador-1", "papel": "operador"})
    logado.post("/api/v1/auth/login", json={"usuario": "ana.op", "senha": "senha-operador-1"})
    assert logado.post("/api/v1/sistema/desligar").status_code == 403 and mortos == []


def test_sem_instalacao_windows_recusa(logado, monkeypatch, ambiente):
    mortos, _, _ = _preparar(monkeypatch, ambiente, com_arquivo=False)
    assert logado.get("/api/v1/health").json()["pode_desligar"] is False
    r = logado.post("/api/v1/sistema/desligar")
    assert r.status_code == 409 and "Parar o Robô IHQ" in r.json()["detail"] and mortos == []
