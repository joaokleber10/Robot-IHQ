"""Configuração do sistema: variáveis de ambiente (.env) e config.json.

Credenciais ficam só no ambiente. O config.json guarda seletores, nomes de status,
modelos de texto e o painel de anticorpos; parte dele é editável pelo painel.
"""
from __future__ import annotations

import json
import os
import threading
from dataclasses import dataclass, field
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]  # pasta backend/
CONFIG_PADRAO = RAIZ / "config.padrao.json"

# Chaves do config.json que o painel pode alterar (RF-25). O resto só pelo arquivo.
CHAVES_EDITAVEIS = {"painel_anticorpos", "modelo_parecer", "tempo_espera_ms", "max_tentativas",
                    "confirmar_gravacoes", "pausar_apos_erros_seguidos", "patologista_supervisor"}

# Regras que valem sempre como estão no config.padrao.json, mesmo num config.json salvo antes de mudarem
# (ex.: 29/12/2026 o João inverteu a interpretação: 1º anticorpo Positivo, demais Negativo).
CHAVES_DO_PADRAO = {"interpretacao_primeira", "interpretacao_demais"}

_lock = threading.Lock()


def carregar_dotenv() -> None:
    """Lê o .env da raiz do projeto (ou de backend/) para quem roda sem Docker.

    Variáveis já definidas no ambiente valem mais que o arquivo (ex.: ROBO_MODO=real na linha de comando).
    """
    import sys
    if "pytest" in sys.modules:
        return
    try:
        from dotenv import load_dotenv
    except ImportError:
        return
    for arq in (RAIZ.parent / ".env", RAIZ / ".env"):
        if arq.is_file():
            load_dotenv(arq, override=False)
            return


def _lista(valor: str) -> list[str]:
    return [v.strip() for v in valor.split(",") if v.strip()]


@dataclass(frozen=True)
class Settings:
    aplis_url: str = field(default_factory=lambda: os.environ.get("APLIS_URL", "https://lapp.aplis.inf.br").rstrip("/"))
    aplis_usuario: str = field(default_factory=lambda: os.environ.get("APLIS_USUARIO", ""))
    aplis_senha: str = field(default_factory=lambda: os.environ.get("APLIS_SENHA", ""), repr=False)
    session_secret: str = field(default_factory=lambda: os.environ.get("SESSION_SECRET", ""), repr=False)
    cors_origins: list[str] = field(default_factory=lambda: _lista(os.environ.get("CORS_ORIGINS", "http://localhost:5173")))
    dados_dir: Path = field(default_factory=lambda: Path(os.environ.get("DADOS_DIR", RAIZ / "dados")))
    logs_dir: Path = field(default_factory=lambda: Path(os.environ.get("LOGS_DIR", RAIZ / "logs")))
    perfil_dir: Path = field(default_factory=lambda: Path(os.environ.get("PERFIL_DIR", RAIZ / "perfil_navegador")))
    # "simulacao" (padrão): o worker NÃO abre o apLIS, só simula as etapas.
    # "real": opera o apLIS, sempre pedindo confirmação no painel antes de cada gravação.
    robo_modo: str = field(default_factory=lambda: os.environ.get("ROBO_MODO", "simulacao"))
    admin_usuario: str = field(default_factory=lambda: os.environ.get("ADMIN_USUARIO", "admin"))
    admin_senha_inicial: str = field(default_factory=lambda: os.environ.get("ADMIN_SENHA_INICIAL", ""), repr=False)
    cookie_seguro: bool = field(default_factory=lambda: os.environ.get("COOKIE_SEGURO", "0") == "1")
    # Usuários do apLIS que entram como administradores do painel (separe por vírgula). Os demais entram como operador.
    admins_aplis: frozenset[str] = field(default_factory=lambda: frozenset(
        u.lower() for u in _lista(os.environ.get("ADMINS_APLIS", ""))))
    retencao_dias: int = field(default_factory=lambda: int(os.environ.get("RETENCAO_DIAS", "90")))

    @property
    def db_url(self) -> str:
        return os.environ.get("DATABASE_URL", f"sqlite:///{self.dados_dir / 'robo_ihq.db'}")

    @property
    def config_path(self) -> Path:
        """Config editável pelo painel. Fica junto dos dados para sobreviver a atualizações."""
        return Path(os.environ.get("CONFIG_PATH", self.dados_dir / "config.json"))

    @property
    def capturas_dir(self) -> Path:
        return self.logs_dir / "capturas"


def get_settings() -> Settings:
    return Settings()


def carregar_config(caminho: Path | None = None) -> dict:
    caminho = Path(caminho or get_settings().config_path)
    with _lock:
        if not caminho.exists():  # primeira execução: parte do padrão versionado
            caminho.parent.mkdir(parents=True, exist_ok=True)
            caminho.write_text(CONFIG_PADRAO.read_text(encoding="utf-8"), encoding="utf-8")
        cfg = json.loads(Path(caminho).read_text(encoding="utf-8"))
    # Chaves novas da versão atual que ainda não existem no arquivo salvo vêm do padrão
    padrao = json.loads(CONFIG_PADRAO.read_text(encoding="utf-8"))
    junto = {**padrao, **cfg}
    junto.update({k: padrao[k] for k in CHAVES_DO_PADRAO if k in padrao})
    # Seletores novos (ex.: de uma etapa nova) também vêm do padrão; os já salvos continuam valendo.
    if isinstance(padrao.get("seletores"), dict) and isinstance(cfg.get("seletores"), dict):
        junto["seletores"] = {**padrao["seletores"], **cfg["seletores"]}
    return junto


def salvar_config_editavel(novos: dict, caminho: Path | None = None) -> dict:
    """Grava só as chaves editáveis pelo painel; ignora o resto."""
    caminho = Path(caminho or get_settings().config_path)
    carregar_config(caminho)  # garante que o arquivo existe
    with _lock:
        atual = json.loads(caminho.read_text(encoding="utf-8"))
        for k, v in novos.items():
            if k in CHAVES_EDITAVEIS:
                atual[k] = v
        tmp = caminho.with_suffix(".tmp")
        tmp.write_text(json.dumps(atual, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        tmp.replace(caminho)
        return atual
