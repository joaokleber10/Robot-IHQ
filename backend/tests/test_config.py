import json

from app.config import carregar_config


def test_config_antiga_ganha_seletores_novos(tmp_path):
    """Config salva antes de uma etapa nova continua com os seletores dela e ganha os que faltam."""
    arq = tmp_path / "config.json"
    arq.write_text(json.dumps({"seletores": {"busca_codigo": "#outro"}}), encoding="utf-8")
    cfg = carregar_config(arq)
    assert cfg["seletores"]["busca_codigo"] == "#outro"
    assert cfg["seletores"]["botao_imuno_micro"] == "#divBtnImuno"
    assert cfg["interpretacao_primeira"] == "Negativo"


def test_env_externo_do_instalador(tmp_path, monkeypatch):
    """Instalado pelo .exe, o .env fica em ProgramData e chega pela variável ROBO_IHQ_ENV."""
    import os
    import sys

    from app.config import carregar_dotenv

    env = tmp_path / ".env"
    env.write_text("ROBO_IHQ_TESTE_ENV=veio-do-externo\n", encoding="utf-8")
    monkeypatch.setenv("ROBO_IHQ_ENV", str(env))
    monkeypatch.delenv("ROBO_IHQ_TESTE_ENV", raising=False)
    monkeypatch.delitem(sys.modules, "pytest")  # carregar_dotenv não lê .env durante os testes
    carregar_dotenv()
    assert os.environ.get("ROBO_IHQ_TESTE_ENV") == "veio-do-externo"
    monkeypatch.delenv("ROBO_IHQ_TESTE_ENV")
