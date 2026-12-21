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
