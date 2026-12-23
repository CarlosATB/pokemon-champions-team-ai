"""
Estatísticas de uso tiradas de replays da regulamentação ATUAL (quando o Smogon ainda não publicou).

O Smogon só publica as estatísticas de um mês no começo do mês seguinte. Enquanto
isso, os Pokémon novos de uma regulamentação não aparecem nos "mais usados" nem
como parceiros. Este módulo resolve isso com batalhas REAIS da regulamentação
atual (replays públicos do Pokémon Showdown):

- uso e parceiros (co-ocorrência): contados nos times dos replays;
- builds (itens, habilidades, golpes, EVs):
    1. das fichas completas (formatos com Open Team Sheets), se tiver o bastante;
    2. senão, as do Smogon da regulamentação anterior, se o Pokémon já existia;
    3. senão, o que foi revelado na batalha (golpes usados, item consumido...).

É uma AMOSTRA (alguns milhares de batalhas, contra milhões no Smogon), e o site
avisa isso. Quando sair o mês no Smogon, voltar para `python -m src.baixar_dados smogon`.

Rodar com internet (no PC; demora alguns minutos):

    python -m src.uso_replays           # baixa ~3000 replays da regulamentação atual
    python -m src.uso_replays 1000      # baixa só 1000
"""

import json
import sys
from collections import Counter, defaultdict

from src import config, dados
from src.baixar_dados import _porcentagens, salvar_json
from src.replays import baixar

QUANTAS_BATALHAS = 3000
MINIMO_DE_TIMES = 5     # Pokémon que aparece em menos times que isso fica de fora (amostra pequena)
MINIMO_DE_FICHAS = 10   # fichas completas necessárias para usar as builds dos replays
# Com fichas completas (melhor de 3, Open Team Sheets) sabemos o time todo, inclusive a Pedra
# Mega de quem não Mega Evoluiu. Se houver batalhas assim o bastante, usamos só elas.
MINIMO_DE_BATALHAS_COM_FICHA = 300


def chave_de_uso(membro: dict, pedras: dict) -> str:
    """Nome nas estatísticas: a Mega, se segura a própria Pedra Mega (igual ao Smogon)."""
    especie, pedra = membro["especie"], pedras.get(membro.get("item", ""))
    if pedra and especie.startswith(pedra["pokemon"]):
        return next((m for m in pedra["megas"] if m.startswith(especie)), pedra["megas"][0])
    return especie


def forma_legal(pokemon_id: str, legais: set[str]) -> str | None:
    """Formas só visuais viram a forma legal ("sinistchamasterpiece" -> "sinistcha",
    "mausholdfour" -> "maushold"). None se não for legal na regulamentação."""
    if not legais or pokemon_id in legais:
        return pokemon_id
    prefixos = [p for p in legais if pokemon_id.startswith(p)]
    return max(prefixos, key=len) if prefixos else None


def tem_ficha(batalha: dict) -> bool:
    return all(m.get("ficha") for lado in ("p1", "p2") for m in batalha[lado])


def times_dos_replays(batalhas: list[dict], pedras: dict, legais: set[str]) -> list[list[dict]]:
    """Cada batalha tem dois times; cada time vira uma lista de membros com a chave de uso."""
    times = []
    for batalha in batalhas:
        for lado in ("p1", "p2"):
            time = []
            for m in batalha[lado]:
                especie = forma_legal(m["especie"], legais)
                if especie:
                    chave = forma_legal(chave_de_uso({**m, "especie": especie}, pedras), legais)
                    time.append({**m, "especie": especie, "chave": chave or especie})
            times.append(time)
    return times


def calcular_uso(batalhas: list[dict], uso_anterior: dict, pedras: dict, nomes: dict,
                 minimo: float = 1.0, legais: set[str] | None = None) -> dict:
    """Mesmo formato do uso.json do Smogon (ver baixar_dados.processar_smogon).

    `nomes` = pokemon.json (para o nome bonito); `legais` = ids legais (formas visuais
    viram a forma legal; o resto é ignorado).
    """
    com_ficha = [b for b in batalhas if tem_ficha(b)]
    if len(com_ficha) >= MINIMO_DE_BATALHAS_COM_FICHA:
        batalhas = com_ficha
    times = times_dos_replays(batalhas, pedras, legais or set())
    total_times = len(times) or 1
    aparece = Counter()
    parceiros = defaultdict(Counter)
    fichas = defaultdict(list)       # membros com ficha completa
    revelados = defaultdict(list)    # membros só com o que apareceu na batalha
    for time in times:
        chaves = {m["chave"] for m in time}
        for membro in time:
            chave = membro["chave"]
            aparece[chave] += 1
            for outro in chaves - {chave}:
                parceiros[chave][outro] += 1
            (fichas if membro.get("ficha") else revelados)[chave].append(membro)

    pokemon = {}
    for chave, vezes in aparece.items():
        if vezes < MINIMO_DE_TIMES:
            continue
        info = {
            "nome": uso_anterior.get(chave, {}).get("nome") or nomes.get(chave, {}).get("nome", chave),
            "uso": round(100 * vezes / total_times, 2),
            "parceiros": _porcentagens(parceiros[chave], vezes, minimo),
        }
        if len(fichas[chave]) >= MINIMO_DE_FICHAS:
            info.update(_builds(fichas[chave], minimo, spreads=True))
            info["builds"] = "fichas"
            # A ficha aberta não mostra os pontos de status (EVs): usa os da regulamentação anterior.
            if not info["spreads"] and chave in uso_anterior:
                info["spreads"] = uso_anterior[chave]["spreads"]
        elif chave in uso_anterior:
            anterior = uso_anterior[chave]
            info.update({k: anterior[k] for k in ("habilidades", "itens", "golpes", "spreads")})
            info["builds"] = "anterior"
        else:
            info.update(_builds(fichas[chave] + revelados[chave], minimo, spreads=False))
            info["builds"] = "revelados"
        pokemon[chave] = {k: info[k] for k in
                          ("nome", "habilidades", "itens", "golpes", "spreads", "parceiros", "uso", "builds")}

    # Quem quase não apareceu na amostra continua com os dados da regulamentação anterior
    # (builds e parceiros), para o site ainda sugerir item/golpes. O uso fica no máximo no
    # limite que a amostra consegue ver, para não passar à frente de quem foi visto.
    limite = round(100 * MINIMO_DE_TIMES / total_times, 2)
    for chave, anterior in uso_anterior.items():
        if chave not in pokemon and forma_legal(chave, legais or set()) == chave:
            pokemon[chave] = {**{k: anterior[k] for k in
                                 ("nome", "habilidades", "itens", "golpes", "spreads", "parceiros")},
                              "uso": min(anterior["uso"], limite), "builds": "anterior_sem_uso"}

    pokemon = dict(sorted(pokemon.items(), key=lambda kv: kv[1]["uso"], reverse=True))
    return {
        "formato": config.FORMAT_ID,
        "fonte": "replays",
        "mes": None,
        "rating": None,
        "batalhas": len(batalhas),
        "com_ficha": len(com_ficha) >= MINIMO_DE_BATALHAS_COM_FICHA,
        "pokemon": pokemon,
    }


def _builds(membros: list[dict], minimo: float, spreads: bool) -> dict:
    """% de cada habilidade, item, golpe e EVs entre os membros (só o que se sabe)."""
    total = len(membros) or 1
    contar = lambda campo: Counter(m[campo] for m in membros if m.get(campo))  # noqa: E731
    golpes = Counter(g for m in membros for g in m["golpes"])
    return {
        "habilidades": _porcentagens(contar("habilidade"), total, minimo),
        "itens": _porcentagens(contar("item"), total, minimo),
        "golpes": _porcentagens(golpes, total, minimo),
        "spreads": _porcentagens(contar("spread"), total, minimo) if spreads else {},
    }


def main(quantas: int = QUANTAS_BATALHAS) -> None:
    batalhas = baixar(quantas, config.REPLAYS_ATUAIS_FILE, config.REPLAYS_FORMATOS)
    if not batalhas:
        print("Nenhum replay encontrado: confira FORMAT_ID / REPLAYS_FORMATOS em src/config.py.")
        return
    with open(config.USO_FILE, encoding="utf-8") as arquivo:
        anterior = json.load(arquivo)
    if anterior.get("fonte") == "replays":  # já foi trocado antes: usa o Smogon guardado
        anterior = json.load(open(config.USO_SMOGON_FILE, encoding="utf-8"))
    else:
        salvar_json(anterior, config.USO_SMOGON_FILE)  # guarda o do Smogon para poder voltar
    uso = calcular_uso(batalhas, anterior["pokemon"], dados.carregar_itens()["pedras_mega"],
                       dados.carregar_pokemon(), legais=set(dados.carregar_legais()))
    salvar_json(uso, config.USO_FILE)
    fontes = Counter(p["builds"] for p in uso["pokemon"].values())
    print(f"  {len(uso['pokemon'])} Pokémon em {uso['batalhas']} batalhas "
          f"(builds: {fontes['fichas']} das fichas, {fontes['anterior']} da regulamentação "
          f"anterior, {fontes['revelados']} só do que foi revelado)")


if __name__ == "__main__":
    main(int(sys.argv[1]) if len(sys.argv) > 1 else QUANTAS_BATALHAS)
