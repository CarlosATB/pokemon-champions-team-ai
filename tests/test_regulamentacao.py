"""Regulamentação M-D: os 28 Pokémon novos funcionam no site mesmo sem dados de uso."""

import pytest
from apoio import precisa_dados

from src import config, dados, opcoes
from src.analise import analisar
from src.leitor import time_de_nomes
from src.montador import card_valido, montar_time_a_pedido
from src.recomendacao import recomendar_time, sugerir_parceiros, sugerir_substitutos

pytestmark = precisa_dados

NOVOS = ["heatran", "latias", "latios", "dondozo", "tatsugiri", "regigigas",
         "porygonz", "greninjabond", "flamigo", "grafaiai"]


def test_config_da_m_d():
    assert config.FORMAT_ID == "gen9championsvgc2026regmd"
    assert config.STATS_FORMAT_ID.startswith("gen9championsvgc2026reg")


@pytest.mark.parametrize("pokemon_id", NOVOS + ["heatranmega", "latiasmega", "tatsugiristretchymega"])
def test_novos_sao_legais_e_tem_dados(pokemon_id):
    assert pokemon_id in dados.carregar_legais()
    info = dados.carregar_pokemon()[pokemon_id]
    assert info["tipos"] and info["status"]
    assert opcoes.opcoes_de_golpes(pokemon_id)
    assert opcoes.opcoes_de_habilidades(pokemon_id)


def test_novas_megas_e_pedras():
    pedras = dados.carregar_itens()["pedras_mega"]
    assert pedras["heatranite"]["megas"] == ["heatranmega"]
    assert set(pedras["tatsugirinite"]["megas"]) == {
        "tatsugiricurlymega", "tatsugiridroopymega", "tatsugiristretchymega"}
    assert opcoes.opcoes_de_itens("latiosmega") == ["latiosite"]


def test_time_com_novos_e_analisado_e_recomendado():
    time = time_de_nomes(["Heatran", "Dondozo", "Tatsugiri", "Incineroar", "Sinistcha", "Latios"])
    assert analisar(time)
    assert len(recomendar_time(time)) == 6
    sugerir_parceiros(time)
    assert sugerir_substitutos(time)["substitutos"]


def test_montar_time_a_pedido_com_pokemon_novo():
    resultado = montar_time_a_pedido(["Heatran"])
    assert resultado["cards"][0]["pokemon"] == "heatran"
    assert all(card_valido(c) for c in resultado["cards"])


def test_pokemon_novos_aparecem_nas_estatisticas():
    uso = dados.carregar_uso()["pokemon"]
    assert "heatran" in uso and "regidrago" in uso
    if dados.carregar_uso().get("fonte") == "replays":
        assert dados.carregar_uso()["formato"] == config.FORMAT_ID
        assert uso["heatran"]["parceiros"] and uso["heatran"]["itens"]
