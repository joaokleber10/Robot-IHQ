from __future__ import annotations

import re
from datetime import datetime

from pydantic import BaseModel, Field, field_validator

from .models import Papel, StatusCaso, StatusExecucao

PADRAO_CASO = re.compile(r"^\d{3}-\d{4,6}$")


class Login(BaseModel):
    usuario: str = Field(min_length=1, max_length=80)
    senha: str = Field(min_length=1, max_length=200)


class UsuarioOut(BaseModel):
    id: int
    nome: str
    papel: Papel
    ativo: bool
    origem: str = "local"
    aplis_conectado: bool = False  # a sessão tem o login do apLIS para o robô usar


class UsuarioNovo(BaseModel):
    nome: str = Field(min_length=2, max_length=80)
    senha: str = Field(min_length=8, max_length=200)
    papel: Papel = Papel.operador


class NumeroCaso(BaseModel):
    original: str

    @field_validator("original")
    @classmethod
    def _formato(cls, v: str) -> str:
        v = re.sub(r"\s+", "", v)
        if not PADRAO_CASO.match(v):
            raise ValueError("Use o formato 126-12345.")
        if v.startswith("7"):
            raise ValueError("Esse é um número de IHQ. Informe o caso de origem (126-..., 127-...).")
        if not v.startswith("1"):
            raise ValueError("O caso de origem começa com 1 (126-..., 127-...).")
        return v


class Topografia(BaseModel):
    topografia: str = Field(min_length=2, max_length=200)


class Confirmacao(BaseModel):
    etapa: int
    aprovar: bool = True


class EventoOut(BaseModel):
    id: int
    etapa: int
    nome_etapa: str
    inicio: datetime
    fim: datetime | None
    resultado: str
    mensagem: str | None
    tem_captura: bool


class CasoOut(BaseModel):
    id: int
    execucao_id: int
    original: str
    linha_planilha: int | None
    ihq_criada: str | None
    anticorpos: list[str]
    topografia: str | None
    topografias_encontradas: list[str]
    patologista_supervisor: str | None
    status: StatusCaso
    etapa_atual: int
    aguardando_etapa: int | None
    tentativas: int
    erro_tipo: str | None
    erro_msg: str | None
    atualizado_em: datetime


class CasoDetalhe(CasoOut):
    eventos: list[EventoOut]


class Contadores(BaseModel):
    total: int = 0
    na_fila: int = 0
    executando: int = 0
    ok: int = 0
    erro: int = 0
    pendente: int = 0
    ja_existente: int = 0
    cancelado: int = 0


class ExecucaoOut(BaseModel):
    id: int
    iniciada_por: str
    criada_em: datetime
    inicio: datetime | None
    fim: datetime | None
    origem_arquivo: str | None
    status: StatusExecucao
    modo: str
    aplis_usuario: str | None = None
    contadores: Contadores


class ExecucaoDetalhe(ExecucaoOut):
    casos: list[CasoOut]
    avisos: list[str] = []


class ConfigEditavel(BaseModel):
    painel_anticorpos: list[str] = Field(min_length=1, max_length=40)
    modelo_parecer: str = Field(min_length=5, max_length=2000)
    tempo_espera_ms: int = Field(ge=2000, le=120000)
    max_tentativas: int = Field(ge=0, le=5)
    # False = automático (padrão). True = para antes de cada gravação no apLIS (útil na calibração).
    confirmar_gravacoes: bool = False
    # Pausa a execução depois de N casos seguidos com erro (0 = nunca), para um problema de tela não afetar a lista toda.
    pausar_apos_erros_seguidos: int = Field(default=3, ge=0, le=50)
    # Patologista supervisor fixo para todas as IHQs (João, 18/12). Vazio = usa o patologista do laudo de origem.
    patologista_supervisor: str = Field(default="", max_length=200)

    @field_validator("painel_anticorpos")
    @classmethod
    def _limpa(cls, v: list[str]) -> list[str]:
        limpos = [a.strip() for a in v if a and a.strip()]
        if not limpos:
            raise ValueError("Informe ao menos um anticorpo.")
        return limpos
