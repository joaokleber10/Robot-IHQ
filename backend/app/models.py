"""Modelo de dados (SQLite). Ver docs/requisitos-robo-ihq.md, seção 7."""
from __future__ import annotations

from datetime import datetime, timezone
from enum import StrEnum

from sqlmodel import Field, SQLModel


def agora() -> datetime:
    return datetime.now(timezone.utc)


class Papel(StrEnum):
    operador = "operador"
    admin = "admin"


class StatusExecucao(StrEnum):
    conferencia = "conferencia"      # lista carregada, aguardando o operador iniciar
    na_fila = "na_fila"              # iniciada, aguardando o worker
    executando = "executando"
    pausada = "pausada"
    cancelada = "cancelada"
    concluida = "concluida"


class StatusCaso(StrEnum):
    na_fila = "na_fila"
    executando = "executando"
    aguardando_confirmacao = "aguardando_confirmacao"
    ok = "ok"
    erro = "erro"
    pendente = "pendente"            # falta dado confiável; precisa de decisão humana
    ja_existente = "ja_existente"    # já havia IHQ para este caso de origem
    cancelado = "cancelado"


class TipoComando(StrEnum):
    pausar = "pausar"
    retomar = "retomar"
    cancelar = "cancelar"
    confirmar = "confirmar"          # autoriza uma gravação no apLIS
    recusar = "recusar"              # recusa uma gravação; o caso vai para pendente


class Usuario(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    nome: str = Field(index=True, unique=True)
    senha_hash: str
    papel: Papel = Papel.operador
    ativo: bool = True
    origem: str = "local"  # "local" (senha do painel) ou "aplis" (entra com o login do apLIS)
    sessao_versao: int = 0  # muda ao sair do painel: invalida os cookies de sessão já emitidos


class Execucao(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    iniciada_por: str
    criada_em: datetime = Field(default_factory=agora)
    inicio: datetime | None = None
    fim: datetime | None = None
    origem_arquivo: str | None = None
    status: StatusExecucao = Field(default=StatusExecucao.conferencia, index=True)
    modo: str = "simulacao"
    aplis_usuario: str | None = None      # login do apLIS que o robô usa nesta lista (sem a senha)
    aplis_credencial: str | None = None   # usuário e senha CIFRADOS; apagado quando a lista termina


class Caso(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    execucao_id: int = Field(foreign_key="execucao.id", index=True)
    original: str = Field(index=True)
    linha_planilha: int | None = None
    ihq_criada: str | None = Field(default=None, index=True)
    anticorpos: str = "[]"           # JSON com a lista usada neste caso
    topografia: str | None = None
    topografias_encontradas: str | None = None  # JSON, para o operador decidir
    patologista_supervisor: str | None = None
    status: StatusCaso = Field(default=StatusCaso.na_fila, index=True)
    etapa_atual: int = -1            # índice da última etapa concluída
    aguardando_etapa: int | None = None
    tentativas: int = 0
    erro_tipo: str | None = None
    erro_msg: str | None = None
    atualizado_em: datetime = Field(default_factory=agora)


class Evento(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    caso_id: int = Field(foreign_key="caso.id", index=True)
    etapa: int
    nome_etapa: str
    inicio: datetime = Field(default_factory=agora)
    fim: datetime | None = None
    resultado: str = "em_andamento"  # em_andamento | ok | erro | pendente | aguardando
    mensagem: str | None = None
    captura_path: str | None = None


class Comando(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    tipo: TipoComando
    execucao_id: int = Field(foreign_key="execucao.id", index=True)
    caso_id: int | None = Field(default=None, foreign_key="caso.id")
    etapa: int | None = None
    criado_por: str
    criado_em: datetime = Field(default_factory=agora)
    consumido_em: datetime | None = None
