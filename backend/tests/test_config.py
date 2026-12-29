import json

from app.config import carregar_config


def test_config_antiga_ganha_seletores_novos(tmp_path):
    """Config salva antes de uma etapa nova continua com os seletores dela e ganha os que faltam."""
    arq = tmp_path / "config.json"
    arq.write_text(json.dumps({"seletores": {"busca_codigo": "#outro"}}), encoding="utf-8")
    cfg = carregar_config(arq)
    assert cfg["seletores"]["busca_codigo"] == "#outro"
    assert cfg["seletores"]["botao_imuno_micro"] == "#divBtnImuno"
    assert cfg["interpretacao_primeira"] == "Positivo"


def test_interpretacao_invertida_vale_mesmo_em_config_antigo(tmp_path):
    """29/12/2026: 1º anticorpo Positivo, demais Negativo, também onde o config.json já tinha a regra antiga."""
    arq = tmp_path / "config.json"
    arq.write_text(json.dumps({"interpretacao_primeira": "Negativo", "interpretacao_demais": "Positivo"}), encoding="utf-8")
    cfg = carregar_config(arq)
    assert (cfg["interpretacao_primeira"], cfg["interpretacao_demais"]) == ("Positivo", "Negativo")
