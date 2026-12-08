"""Testes do montador de times a pedido (usado pelo chat)."""

import pytest
from apoio import precisa_dados

from src import config, dados
from src.montador import (PedidoInvalido, achar_pokemon, card_valido, montar_time_a_pedido,
                          time_dos_cards)
from src.validacao import tem_erro, validar_time


@precisa_dados
@pytest.mark.parametrize("nome, esperado", [
    ("Umbreon", "umbreon"), ("umbreom", "umbreon"), ("Rotom-Wash", "rotomwash"),
    ("Charizard-Mega-Y", "charizardmegay"), ("Mega Charizard Y", "charizardmegay"),
    ("Digimon", None),
])
def test_achar_pokemon_pelo_nome_escrito(nome, esperado):
    assert achar_pokemon(nome) == esperado


@precisa_dados
def test_time_com_umbreon_e_completo_e_valido():
    resultado = montar_time_a_pedido(["Umbreon"])
    ids = [c["pokemon"] for c in resultado["cards"]]
    assert ids[0] == "umbreon" and len(ids) == config.TEAM_SIZE
    assert all(card_valido(c) for c in resultado["cards"])
    assert not tem_erro(validar_time(resultado["time"]))  # sem espécie/item repetido, 1 Mega
    itens = [c["item"] for c in resultado["cards"] if c["item"]]
    assert len(itens) == len(set(itens))
    pokemon = dados.carregar_pokemon()
    assert sum(pokemon[p]["mega"] for p in ids) <= config.MAX_MEGA_PER_BATTLE
    assert any("co-ocorrência" in p for p in resultado["passos"])
    if resultado["nota"] is not None:  # com o modelo treinado
        assert 0 <= resultado["nota"] <= 10


@precisa_dados
def test_respeita_evitar_e_avisa_nao_reconhecidos():
    sem_evitar = [c["pokemon"] for c in montar_time_a_pedido(["Umbreon"])["cards"]]
    evitar = [dados.carregar_pokemon()[p]["nome"] for p in sem_evitar[1:3]]
    resultado = montar_time_a_pedido(["Umbreon", "Digimon"], evitar=evitar)
    ids = [c["pokemon"] for c in resultado["cards"]]
    assert not set(sem_evitar[1:3]) & set(ids)
    assert resultado["nao_reconhecidos"] == ["Digimon"]


@precisa_dados
def test_pedidos_impossiveis_explicam_o_motivo():
    with pytest.raises(PedidoInvalido, match="Mega"):
        montar_time_a_pedido(["Charizard-Mega-Y", "Salamence-Mega"])
    with pytest.raises(PedidoInvalido, match="espécie"):
        montar_time_a_pedido(["Charizard", "Charizard-Mega-Y"])


@precisa_dados
def test_time_dos_cards_vira_o_formato_do_leitor():
    time = time_dos_cards(montar_time_a_pedido(["Incineroar"])["cards"])
    assert time[0]["especie"] == "Incineroar" and time[0]["id"] == "incineroar"
    assert len(time[0]["golpes"]) == 4 and time[0]["item"]
