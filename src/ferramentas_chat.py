"""
Ferramentas do agente do chat (2ª parte da Fase 5.6).

O modelo de linguagem da Groq não monta times nem analisa nada sozinho: ele
escolhe qual ferramenta chamar ("tool calling") e o CÓDIGO DO SITE faz o trabalho.
Depois o modelo só explica o resultado em português.

    pergunta -> modelo escolhe a ferramenta -> função do site roda -> resultado em texto
             -> modelo explica o resultado

Ferramentas:
- ver_meu_time      -> o time dos cards + análise (regras), nota da IA (batalhas reais)
                       e parceiros sugeridos (co-ocorrência)
- montar_time       -> src/montador.py (recomendação + IA refinando + builds mais usadas)
- sugerir_trocas    -> src/trocas_ia.py (a IA testa trocas no time dos cards)
- build_do_pokemon  -> src/recomendacao.py (item, habilidade, golpes e EVs mais usados)

Cada ferramenta devolve texto (o que o modelo lê). montar_time também devolve o
time em cards, que o chat mostra com o botão "Colocar no time".
"""

import json

from src import config
from src.importar_exportar import exportar
from src.leitor import completar
from src.montador import PedidoInvalido, achar_pokemon, montar_time_a_pedido, nome_no_card

# Definições no formato da API (compatível com a da OpenAI).
DEFINICOES = [
    {"type": "function", "function": {
        "name": "ver_meu_time",
        "description": "Mostra o time que o usuário montou agora nos cards do site e a análise "
                       "feita pelo site: fraquezas, cobertura, funções de duplas, ameaças do meta, "
                       "nota da IA treinada com batalhas reais e parceiros sugeridos. Use em toda "
                       "pergunta sobre 'meu time'.",
        "parameters": {"type": "object", "properties": {}},
    }},
    {"type": "function", "function": {
        "name": "montar_time",
        "description": "Monta um time completo de 6 com os algoritmos do site (recomendação por "
                       "co-ocorrência + IA treinada com batalhas reais + builds mais usadas). Use "
                       "sempre que o usuário pedir um time novo (ex.: 'quero um time com Umbreon') "
                       "ou pedir para completar o time dele. Nunca monte um time sozinho.",
        "parameters": {"type": "object", "properties": {
            "pokemon": {"type": "array", "items": {"type": "string"},
                        "description": "Pokémon que o time precisa ter, em inglês como no "
                                       "Showdown (ex.: 'Umbreon', 'Charizard-Mega-Y'). Pode ser vazio."},
            "evitar": {"type": "array", "items": {"type": "string"},
                       "description": "Pokémon que o usuário não quer no time."},
            "completar_meu_time": {"type": "boolean",
                                   "description": "true para manter os Pokémon que já estão nos "
                                                  "cards e só completar o time."},
        }},
    }},
    {"type": "function", "function": {
        "name": "sugerir_trocas",
        "description": "A IA do site testa trocar Pokémon do time dos cards por outros do meta e "
                       "diz quais trocas mais aumentam a chance de vencer. Precisa do time completo.",
        "parameters": {"type": "object", "properties": {
            "sai": {"type": "string",
                    "description": "Pokémon do time que o usuário quer trocar (opcional; sem ele "
                                   "a IA escolhe quem sai)."},
        }},
    }},
    {"type": "function", "function": {
        "name": "build_do_pokemon",
        "description": "Item, habilidade, golpes, natureza e EVs que os jogadores mais usam com "
                       "um Pokémon (estatísticas do Smogon da regulamentação atual).",
        "parameters": {"type": "object", "properties": {
            "pokemon": {"type": "string", "description": "Nome do Pokémon, ex.: 'Incineroar'."},
        }, "required": ["pokemon"]},
    }},
]

NOMES_BONITOS = {"ver_meu_time": "análise do seu time", "montar_time": "montador de times",
                 "sugerir_trocas": "trocas da IA", "build_do_pokemon": "build mais usada"}


# ---------------------------------------------------------------------------
# Texto do time (o que o modelo lê)
# ---------------------------------------------------------------------------

def _membro_em_texto(membro: dict) -> str:
    linha = membro["especie"] + (f" @ {membro['item']}" if membro.get("item") else "")
    detalhes = []
    if membro.get("habilidade"):
        detalhes.append(f"habilidade {membro['habilidade']}")
    if membro.get("natureza"):
        detalhes.append(f"natureza {membro['natureza']}")
    evs = {s: v for s, v in (membro.get("evs") or {}).items() if v}
    if evs:
        detalhes.append("EVs " + ", ".join(f"{v} {s}" for s, v in evs.items()))
    golpes = membro.get("golpes") or []
    detalhes.append("golpes: " + (", ".join(golpes) if golpes else "nenhum escolhido"))
    return f"- {linha} ({'; '.join(detalhes)})"


def contexto_do_time(time: list[dict]) -> str:
    """Resumo do time e do que os algoritmos do site acharam dele, em texto."""
    if not time:
        return "O usuário ainda não montou nenhum Pokémon nos cards."

    linhas = [f"Time nos cards agora ({len(time)} de {config.TEAM_SIZE}):"]
    linhas += [_membro_em_texto(m) for m in time]

    # Cada parte é opcional: se uma análise falhar, o chat continua funcionando.
    try:
        from src.analise import analisar, tipos_perigosos
        analise = analisar(time)
        perigosos = tipos_perigosos(analise)
        if perigosos:
            linhas.append("Tipos perigosos (muitos fracos, poucos seguram): " + ", ".join(
                f"{p['tipo']} ({p['fracos']} fracos, {p['seguram']} seguram)" for p in perigosos))
        sem_2x = [c["tipo"] for c in analise["cobertura"] if not c.get("supereficazes")]
        if sem_2x and len(sem_2x) != len(analise["cobertura"]):
            linhas.append("Tipos que o time não acerta com dano dobrado: " + ", ".join(sem_2x))
        if analise["sem_ataques"]:
            linhas.append("Sem golpes de ataque escolhidos: " + ", ".join(analise["sem_ataques"]))
        linhas.append("Funções de duplas -> " + "; ".join(
            f"{nome}: {', '.join(quem) if quem else 'ninguém'}"
            for nome, quem in analise["funcoes"].items()))
        if analise["ameacas"]:
            linhas.append("Ameaças do meta: " + "; ".join(
                f"{a['nome']} (acerta forte {', '.join(a['acerta'])})" for a in analise["ameacas"]))
    except Exception:
        pass

    try:
        if len(time) == config.TEAM_SIZE:
            from src.modelo_nota import analise_da_ia
            ia = analise_da_ia(time)
            if ia:
                linhas.append(f"Nota da IA do site: {ia['nota']}/10; chance de vencer um time "
                              f"médio do meta: {ia['chance']}%.")
                linhas.append("Notas por categoria (0-10): " + ", ".join(
                    f"{c['nome']} {c['nota']}" for c in ia["categorias"]))
        else:
            linhas.append("A nota da IA do site só sai com o time completo (6 Pokémon).")
            from src.recomendacao import sugerir_parceiros
            parceiros = sugerir_parceiros(time)
            if parceiros:
                linhas.append("Parceiros sugeridos pela recomendação (co-ocorrência no meta): "
                              + "; ".join(f"{p['nome']} ({p['confianca']}% dos times com o seu)"
                                          for p in parceiros))
    except Exception:
        pass
    return "\n".join(linhas)


# ---------------------------------------------------------------------------
# As ferramentas
# ---------------------------------------------------------------------------

def _montar_time(args: dict, time: list[dict]) -> tuple[str, dict | None]:
    pedidos = list(args.get("pokemon") or [])
    if args.get("completar_meu_time"):
        pedidos = [m["especie"] for m in time] + pedidos
    try:
        resultado = montar_time_a_pedido(pedidos, args.get("evitar") or [])
    except PedidoInvalido as erro:
        return f"Não deu para montar: {erro}", None
    linhas = ["Time montado pelos algoritmos do site:"]
    linhas += [_membro_em_texto(m) for m in resultado["time"]]
    if resultado["nota"] is not None:
        linhas.append(f"Nota da IA: {resultado['nota']}/10; chance de vencer um time médio: "
                      f"{resultado['chance']}%. Por categoria: " + ", ".join(
                          f"{c['nome']} {c['nota']}" for c in resultado["categorias"]))
    linhas.append("Como foi montado: " + " ".join(resultado["passos"]))
    if resultado["nao_reconhecidos"]:
        linhas.append("Não reconhecidos ou não permitidos na regulamentação (ficaram de fora): "
                      + ", ".join(resultado["nao_reconhecidos"]))
    linhas.append("O usuário vê este time no chat com um botão 'Colocar no time' que preenche "
                  "os cards. Não troque nenhum Pokémon nem a build ao explicar.")
    proposta = {"cards": resultado["cards"], "nota": resultado["nota"],
                "chance": resultado["chance"],
                "nomes": [nome_no_card(c["pokemon"]) for c in resultado["cards"]],
                "texto": exportar(resultado["cards"])}
    return "\n".join(linhas), proposta


def _sugerir_trocas(args: dict, time: list[dict]) -> str:
    from src.trocas_ia import trocas_da_ia
    if len(time) < config.TEAM_SIZE:
        return (f"O time dos cards tem {len(time)} Pokémon; as trocas da IA precisam de "
                f"{config.TEAM_SIZE}. Sugira completar o time (ferramenta montar_time com "
                "completar_meu_time).")
    sai = None
    if args.get("sai"):
        pid = achar_pokemon(args["sai"])
        sai = next((m for m in time if m["id"] == pid or m["forma"] == pid), None)
        if sai is None:
            return f"{args['sai']} não está no time dos cards."
    resultado = trocas_da_ia(time, sai)
    if resultado is None:
        return "A IA de trocas não está disponível (modelo não treinado)."
    linhas = [f"Sai: {resultado['sai']}. {resultado['motivo']}",
              f"Agora: nota {resultado['atual']['nota']}/10, chance {resultado['atual']['chance']}%.",
              "Melhores substitutos segundo a IA:"]
    linhas += [f"- {t['nome']}: {t['porque']}" for t in resultado["substitutos"]]
    linhas.append("O usuário pode aplicar a troca em 'O que a IA achou' -> 'Melhorar o time'.")
    return "\n".join(linhas)


def _build_do_pokemon(args: dict) -> str:
    from src.recomendacao import sugerir_para_pokemon
    pid = achar_pokemon(args.get("pokemon") or "")
    if pid is None:
        return f"{args.get('pokemon')} não foi reconhecido ou não é permitido na regulamentação."
    membro = completar({"especie": nome_no_card(pid), "item": "", "habilidade": "",
                        "natureza": "", "golpes": []})
    s = sugerir_para_pokemon(membro)
    if not s["tem_dados"]:
        return s["porque"]
    item = s["item"]["melhor"]
    return "\n".join([
        f"Build mais usada de {s['nome_nas_estatisticas']}:",
        f"- Habilidade: {s['habilidade']['nome']} ({s['habilidade']['uso']:.0f}%)",
        f"- Item: {item['nome']} ({item['uso']:.0f}%)" if item else "- Item: sem dados",
        "- Golpes: " + ", ".join(f"{g['nome']} ({g['uso']:.0f}%)" for g in s["golpes"]["lista"]),
        f"- Natureza e EVs: {s['natureza_evs']['natureza']} {s['natureza_evs']['evs']} "
        f"({s['natureza_evs']['uso']:.0f}% usam)",
    ])


def executar(nome: str, argumentos: str, time: list[dict]) -> tuple[str, dict | None]:
    """Roda a ferramenta pedida pelo modelo. Devolve (texto para o modelo, time proposto ou None).
    Erros viram texto: o modelo avisa o usuário em vez de o chat quebrar."""
    try:
        args = json.loads(argumentos or "{}") or {}
    except ValueError:
        args = {}
    try:
        if nome == "ver_meu_time":
            return contexto_do_time(time), None
        if nome == "montar_time":
            return _montar_time(args, time)
        if nome == "sugerir_trocas":
            return _sugerir_trocas(args, time), None
        if nome == "build_do_pokemon":
            return _build_do_pokemon(args), None
    except Exception as erro:  # noqa: BLE001 — o chat não pode cair por causa de uma ferramenta
        return f"A ferramenta {nome} deu erro ({type(erro).__name__}). Avise o usuário.", None
    return f"Ferramenta desconhecida: {nome}.", None
