"""
Montar um time a pedido (usado pelo chat: "quero um time com Umbreon").

Quem monta o time são os algoritmos do próprio site, não o modelo de linguagem:
  1. Começa com os Pokémon pedidos.
  2. Completa até 6 com o Sistema de Recomendação (co-ocorrência): a cada vaga,
     entra o parceiro que mais aparece junto com quem já está no time
     (src/recomendacao.py, sugerir_parceiros).
  3. A IA treinada com batalhas reais (src/modelo_nota.py) refina o time: testa
     trocar cada Pokémon que não foi pedido por outros do meta e fica com a troca
     que mais aumenta a chance de vencer (src/trocas_ia.py). Repete algumas vezes.
  4. Cada Pokémon recebe a build mais usada (item, habilidade, golpes, natureza
     e EVs), sem repetir item.
O chat (src/chat_ia.py) só chama esta função e explica o resultado.
Este arquivo não usa o Streamlit, para poder ser testado sem o site.
"""

import difflib

from src import config, dados
from src.leitor import completar, montar_time
from src.modelo_nota import analise_da_ia, carregar_modelo
from src.nomes import to_id
from src.opcoes import (montagem_recomendada, opcoes_de_golpes, opcoes_de_habilidades,
                        opcoes_de_itens, pedra_da_mega, pode_escolher)
from src.recomendacao import candidatos, nome_do_pokemon, sugerir_parceiros, sugerir_para_pokemon
from src.trocas_ia import _numero, membro_candidato, testar_trocas

RODADAS_DA_IA = 3       # quantas trocas a IA pode fazer para refinar o time
GANHO_MINIMO = 0.02     # troca que melhora menos que isso não vale a pena


class PedidoInvalido(ValueError):
    """Pedido que não dá para montar (ex.: duas Megas). A mensagem vai para o chat."""


# ---------------------------------------------------------------------------
# Nomes escritos pelo usuário -> ids
# ---------------------------------------------------------------------------

def achar_pokemon(nome: str) -> str | None:
    """Id de um Pokémon que pode ir no card, a partir do nome escrito no chat.

    Aceita "Umbreon", "Rotom-Wash", "Charizard-Mega-Y", "Mega Charizard Y" e
    pequenos erros de digitação ("umbreom"). None se não achar.
    """
    pokemon = dados.carregar_pokemon()
    tentativas = [dados.id_do_pokemon(nome), to_id(nome)]
    pid = to_id(nome)
    if pid.startswith("mega"):  # "Mega Charizard Y" -> "charizardmegay"
        resto = pid[4:]
        tentativas += [f"{resto[:-1]}mega{resto[-1]}", f"{resto}mega"]
    for tentativa in tentativas:
        if tentativa in pokemon and pode_escolher(tentativa):
            return tentativa
    escolhiveis = [p for p in pokemon if pode_escolher(p)]
    parecidos = difflib.get_close_matches(pid, escolhiveis, n=1, cutoff=0.85)
    return parecidos[0] if parecidos else None


def ids_dos_nomes(nomes: list[str]) -> tuple[list[str], list[str]]:
    """(ids encontrados, nomes que não foram reconhecidos ou não são permitidos)."""
    achados, faltando = [], []
    for nome in nomes:
        pid = achar_pokemon(nome) if nome and nome.strip() else None
        (achados if pid else faltando).append(pid or nome)
    return list(dict.fromkeys(achados)), faltando  # sem repetir


# ---------------------------------------------------------------------------
# Cards (o formato dos seletores da tela "Montar o time")
# ---------------------------------------------------------------------------

def card_recomendado(pid: str, itens_ocupados: dict | None = None) -> dict:
    """O Pokémon montado com o que a maioria dos jogadores usa (Sistema de Recomendação)."""
    nome = dados.carregar_pokemon()[pid]["nome"]
    membro = completar({"especie": nome, "item": "", "habilidade": "", "natureza": "",
                        "golpes": []})
    sugestao = sugerir_para_pokemon(membro, itens_ocupados)
    vazio = {"pokemon": pid, "item": None, "habilidade": None, "golpes": [], "natureza": None,
             "evs": {}}
    if not sugestao["tem_dados"]:
        return vazio
    return {**vazio, **montagem_recomendada(pid, sugestao)}


def cards_recomendados(ids: list[str]) -> list[dict]:
    """Um card para cada Pokémon, com a build mais usada e sem repetir item."""
    cards, ocupados = [], {}
    for pid in ids:
        card = card_recomendado(pid, ocupados)
        if pedra_da_mega(pid):  # a Mega segura sempre a própria pedra
            card["item"] = pedra_da_mega(pid)
        if card.get("item"):
            ocupados[card["item"]] = dados.carregar_pokemon()[pid]["nome"]
        cards.append(card)
    return cards


def nome_no_card(pid: str) -> str:
    """Nome como no Showdown quando existe ("Indeedee-F"); senão, o da PokéAPI."""
    uso = dados.carregar_uso()["pokemon"]
    return uso.get(pid, dados.carregar_pokemon()[pid])["nome"]


def time_dos_cards(cards: list[dict]) -> list[dict]:
    """Cards (ids) -> time no formato do leitor (nomes do Showdown), como a análise usa."""
    itens = dados.carregar_itens()["legais"]
    golpes = dados.carregar_golpes()
    habilidades = dados.carregar_habilidades()
    time = [{
        "especie": nome_no_card(card["pokemon"]),
        "item": itens.get(card.get("item"), "") if card.get("item") else "",
        "habilidade": habilidades.get(card.get("habilidade"), card.get("habilidade") or ""),
        "natureza": card.get("natureza") or "",
        "evs": card.get("evs") or {},
        "golpes": [golpes[g]["nome"] for g in card.get("golpes") or [] if g in golpes],
    } for card in cards]
    return montar_time(time)


def card_valido(card: dict) -> bool:
    """O card só tem o que aquele Pokémon pode usar (os seletores aceitam)."""
    pid = card["pokemon"]
    return (pode_escolher(pid)
            and (not card.get("item") or card["item"] in opcoes_de_itens(pid))
            and (not card.get("habilidade") or card["habilidade"] in opcoes_de_habilidades(pid))
            and all(g in opcoes_de_golpes(pid) for g in card.get("golpes") or []))


# ---------------------------------------------------------------------------
# O montador
# ---------------------------------------------------------------------------

def _conferir_pedido(fixos: list[str]) -> None:
    pokemon = dados.carregar_pokemon()
    if len(fixos) > config.TEAM_SIZE:
        raise PedidoInvalido(f"Foram pedidos {len(fixos)} Pokémon; o time tem só {config.TEAM_SIZE}.")
    especies = [pokemon[p]["especie_base"] for p in fixos]
    repetidas = {e for e in especies if especies.count(e) > 1}
    if repetidas:
        raise PedidoInvalido("O time não pode repetir espécie: "
                             + ", ".join(nome_do_pokemon(e) for e in sorted(repetidas)) + ".")
    megas = [pokemon[p]["nome"] for p in fixos if pokemon[p]["mega"]]
    if len(megas) > config.MAX_MEGA_PER_BATTLE:
        raise PedidoInvalido(f"Só pode {config.MAX_MEGA_PER_BATTLE} Mega por time: "
                             + ", ".join(megas) + ".")


def _proximo_parceiro(time: list[dict], evitar: set[str]) -> tuple[str, str]:
    """O parceiro que mais aparece com o time (co-ocorrência) e o porquê."""
    for parceiro in sugerir_parceiros(time, quantos=15):
        if parceiro["id"] not in evitar and pode_escolher(parceiro["id"]):
            return parceiro["id"], f"{parceiro['confianca']:.0f}% junto"
    for pid in candidatos(time):  # sem parceiro conhecido: o mais usado do meta que cabe
        if pid not in evitar and pode_escolher(pid):
            return pid, "muito usado no meta"
    raise PedidoInvalido("Não achei Pokémon suficientes para completar o time.")


def _refinar_com_a_ia(time: list[dict], fixos: set[str], evitar: set[str], modelo: dict) -> list[str]:
    """A IA testa trocar quem não foi pedido e aplica as trocas que mais ajudam."""
    passos = []
    for _ in range(RODADAS_DA_IA):
        melhor = None
        for membro in time:
            if membro["id"] in fixos:
                continue
            for troca in testar_trocas(time, membro, modelo):
                if troca["id"] in evitar or not pode_escolher(troca["id"]):
                    continue
                if melhor is None or troca["ganho"] > melhor[1]["ganho"]:
                    melhor = (membro, troca)
                break  # a lista já vem da melhor troca para a pior
        if melhor is None or melhor[1]["ganho"] < GANHO_MINIMO:
            break
        sai, troca = melhor
        time[time.index(sai)] = membro_candidato(troca["id"])
        passos.append(f"A IA trocou {sai['especie']} por {troca['nome']} "
                      f"(a chance de vencer foi para {_numero(troca['chance'])}%).")
    return passos


def montar_time_a_pedido(nomes: list[str], evitar: list[str] | None = None,
                         modelo: dict | None = None) -> dict:
    """Monta um time completo com os Pokémon pedidos.

    Devolve {cards, time, nota, chance, passos, nao_reconhecidos}.
    cards = o formato dos seletores (para o botão "Colocar no time").
    Levanta PedidoInvalido com uma mensagem em português se não der.
    """
    fixos, nao_reconhecidos = ids_dos_nomes(nomes)
    evitar_ids = set(ids_dos_nomes(evitar or [])[0]) - set(fixos)
    _conferir_pedido(fixos)
    pokemon = dados.carregar_pokemon()

    time = montar_time([membro_candidato(p) for p in fixos]) if fixos else []
    passos = [f"Você pediu: {', '.join(pokemon[p]['nome'] for p in fixos)}."] if fixos else []
    if not time:  # nada pedido: começa pelo mais usado do meta
        primeiro = next(p for p in candidatos([]) if p not in evitar_ids and pode_escolher(p))
        time = [membro_candidato(primeiro)]
        passos.append(f"Comecei pelo mais usado do meta: {pokemon[primeiro]['nome']}.")
    adicionados = []
    while len(time) < config.TEAM_SIZE:
        pid, porque = _proximo_parceiro(time, evitar_ids)
        time.append(membro_candidato(pid))
        adicionados.append(f"{pokemon[pid]['nome']} ({porque})")

    if adicionados:
        passos.append("Recomendação (co-ocorrência) completou com: " + ", ".join(adicionados) + ".")
    modelo = modelo or carregar_modelo()
    if modelo is not None:
        passos += _refinar_com_a_ia(time, set(fixos), evitar_ids, modelo)

    cards = cards_recomendados([m["id"] for m in time])
    time_final = time_dos_cards(cards)
    ia = analise_da_ia(time_final, modelo) if modelo is not None else None
    return {"cards": cards, "time": time_final,
            "nota": ia["nota"] if ia else None, "chance": ia["chance"] if ia else None,
            "categorias": ia["categorias"] if ia else [],
            "passos": passos, "nao_reconhecidos": nao_reconhecidos}
