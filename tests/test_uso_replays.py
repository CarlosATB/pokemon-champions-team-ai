"""Estatísticas de uso contadas em replays (src/uso_replays.py). Não precisa de internet."""

from src.uso_replays import calcular_uso, chave_de_uso

PEDRAS = {"heatranite": {"pokemon": "heatran", "mega": "heatranmega", "megas": ["heatranmega"]},
          "tatsugirinite": {"pokemon": "tatsugiri", "mega": "tatsugiricurlymega",
                            "megas": ["tatsugiricurlymega", "tatsugiridroopymega"]}}
NOMES = {"heatran": {"nome": "Heatran"}, "heatranmega": {"nome": "Heatran-Mega"}}


def membro(especie, item="", golpes=(), ficha=False, spread=""):
    return {"especie": especie, "item": item, "habilidade": "", "golpes": list(golpes),
            "ficha": ficha, "spread": spread}


def test_mega_conta_separado():
    assert chave_de_uso(membro("heatran", "heatranite"), PEDRAS) == "heatranmega"
    assert chave_de_uso(membro("heatran", "leftovers"), PEDRAS) == "heatran"
    assert chave_de_uso(membro("tatsugiridroopy", "tatsugirinite"), PEDRAS) == "tatsugiridroopymega"


def test_uso_parceiros_e_builds():
    time_a = [membro("heatran", "leftovers", ["magmastorm", "protect"], True, "Modest:32/0/0/32/2/0"),
              membro("incineroar", "sitrusberry", ["fakeout"])]
    time_b = [membro("incineroar", golpes=["fakeout", "partingshot"]), membro("garchomp")]
    batalhas = [{"p1": time_a, "p2": time_b}] * 10  # 20 times
    anterior = {"incineroar": {"habilidades": {"intimidate": 99.5}, "itens": {"sitrusberry": 60.0},
                               "golpes": {"fakeout": 98.0}, "spreads": {"Careful:32/0/0/0/32/2": 5.0},
                               "parceiros": {}}}
    uso = calcular_uso(batalhas, anterior, PEDRAS, NOMES)["pokemon"]
    assert uso["incineroar"]["uso"] == 100.0
    assert uso["heatran"]["uso"] == 50.0
    assert uso["incineroar"]["parceiros"] == {"heatran": 50.0, "garchomp": 50.0}
    # Heatran: 10 fichas completas -> builds dos replays, com EVs.
    assert uso["heatran"]["builds"] == "fichas"
    assert uso["heatran"]["spreads"] == {"Modest:32/0/0/32/2/0": 100.0}
    # Incineroar sem fichas: usa as builds da regulamentação anterior.
    assert uso["incineroar"]["builds"] == "anterior"
    assert uso["incineroar"]["habilidades"] == {"intimidate": 99.5}
    # Garchomp: sem ficha e sem dado anterior -> só o revelado (nada aqui).
    assert uso["garchomp"]["builds"] == "revelados" and uso["garchomp"]["spreads"] == {}
    assert list(uso)[0] == "incineroar"  # do mais usado para o menos usado


def test_formas_visuais_viram_a_forma_legal():
    from src.uso_replays import forma_legal
    legais = {"sinistcha", "maushold", "vivillon"}
    assert forma_legal("sinistchamasterpiece", legais) == "sinistcha"
    assert forma_legal("mausholdfour", legais) == "maushold"
    assert forma_legal("crawdaunt", legais) is None
