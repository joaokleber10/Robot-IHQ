from __future__ import annotations


class ErroRobo(Exception):
    """Falha numa etapa. `tipo` aparece no painel e no relatório (RF-17)."""

    TIPOS = {
        "login": "Login no apLIS",
        "nao_encontrado": "Caso não encontrado",
        "dado_ausente": "Dado ausente no laudo",
        "tela": "Tela ou campo não reconhecido",
        "tempo": "Tempo esgotado",
        "aplis": "Erro do apLIS",
        "recusado": "Gravação recusada pelo operador",
        "conferir": "Conferir no apLIS antes de seguir",
        "interno": "Erro interno do robô",
    }

    def __init__(self, tipo: str, mensagem: str, transitorio: bool = False):
        super().__init__(mensagem)
        self.tipo = tipo if tipo in self.TIPOS else "interno"
        self.mensagem = mensagem
        self.transitorio = transitorio
