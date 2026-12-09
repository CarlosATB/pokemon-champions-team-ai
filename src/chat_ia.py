"""
Chat com um agente de IA (modelo de linguagem da Groq) ligado ao site.

    papel do agente + tabela de tipos + fatos dos Pokémon citados (prompt de sistema)
    + histórico + pergunta -> API da Groq -> resposta

1ª parte: chat genérico sobre Pokémon e VGC.
    Modelos de linguagem às vezes "alucinam" (ex.: dizer que Fada toma 4x de Dragão,
    quando Fada é imune). Para evitar isso, o próprio código calcula os fatos e
    manda junto: a tabela de tipos do projeto (src/tipos.py) e, para cada Pokémon
    citado na conversa, os tipos, status base, habilidades e fraquezas/resistências
    calculadas. O agente é instruído a confiar nesses fatos e não na memória dele.
2ª parte: o chat ligado ao time e aos algoritmos do site ("tool calling").
    O agente não monta nem analisa times sozinho: ele pede para o site rodar uma
    ferramenta (src/ferramentas_chat.py: ver o time, montar um time, trocas da IA,
    build mais usada), recebe o resultado e só explica. Assim, "quero um time com
    Umbreon" é respondido pelo Sistema de Recomendação + IA treinada do grupo.

    pergunta -> agente pede ferramenta -> site roda -> resultado -> agente explica

A interface (a bolinha no canto inferior direito) fica em src/tela_chat.py.
Este arquivo não usa o Streamlit, para poder ser testado sem o site.
"""

import math
import os
import re
from time import sleep

import requests

from src import config, dados
from src.ferramentas_chat import DEFINICOES, NOMES_BONITOS, executar
from src.tipos import TIPOS, TIPOS_PT, efetividade, multiplicador

# Prompt curto de propósito: ele vai em TODA chamada, e o plano grátis da Groq tem limite
# de tokens por minuto (8 mil) e por dia (200 mil). Ver "Economia de tokens" no README.
PAPEL_DO_AGENTE = f"""Você é o assistente do site "Pokémon Champions Team AI" (trabalho de IA, \
CEUB). Responda em português do Brasil, curto (até 3 parágrafos ou uma lista curta).
Formato: Pokémon Champions, duplas (VGC), {config.REGULATION_NAME}, nível {config.LEVEL}, leva \
{config.TEAM_SIZE} e escolhe {config.PICK_SIZE}, sem repetir espécie nem item, \
{config.MAX_MEGA_PER_BATTLE} Mega por batalha, sem Tera, EVs até {config.EV_MAX} por status e \
{config.EV_TOTAL} no total. Se não souber algo do Champions, diga que não tem certeza.
Tipos, fraquezas, imunidades e status: use SÓ a tabela e os fatos abaixo (calculados pelo site), \
nunca a memória. Pokémon citado que não está nos fatos não é da regulamentação: avise.
Use as ferramentas (algoritmos do site) em vez da memória: "meu time" -> ver_meu_time; pedido \
de time -> montar_time (NUNCA escreva um time inventado; para um estilo como chuva ou Trick Room, \
passe 1 ou 2 Pokémon típicos); "quem eu troco" -> sugerir_trocas; build -> build_do_pokemon. \
Ao apresentar um time montado, não troque nada, diga a nota da IA, explique em poucas frases e \
avise que o botão "Colocar no time" preenche os cards. Se a ferramenta avisar um problema, explique."""

MAX_POKEMON_NOS_FATOS = 4  # quantos Pokémon citados entram nos fatos (para o prompt não crescer demais)


def _pt(tipos) -> str:
    return ", ".join(TIPOS_PT[t] for t in tipos) or "nenhum"


def tabela_de_tipos_em_texto() -> str:
    """A tabela 18 × 18 de src/tipos.py, só com o que não é dano normal."""
    linhas = ["Tabela de tipos (tipo do GOLPE -> efeito no tipo do ALVO; o resto é 1x):"]
    for golpe in TIPOS:
        partes = []
        for valor, rotulo in ((2.0, "2x"), (0.5, "0,5x"), (0.0, "0x/imune")):
            alvos = [alvo for alvo in TIPOS if multiplicador(golpe, alvo) == valor]
            if alvos:
                partes.append(f"{rotulo} em {_pt(alvos)}")
        linhas.append(f"- {TIPOS_PT[golpe]}: " + "; ".join(partes))
    return "\n".join(linhas)


PALAVRAS_DE_TIPO = {t.lower() for t in TIPOS} | {t.lower() for t in TIPOS_PT.values()} | {
    "tipo", "tipos", "type", "fraco", "fraca", "fraqueza", "fraquezas", "resiste", "imune",
    "super efetivo", "supereficaz", "efetivo"}


def fala_de_tipos(texto: str) -> bool:
    """A pergunta fala de tipos/fraquezas? Só então a tabela de tipos vai no prompt."""
    texto = texto.lower()
    return any(re.search(rf"(?<!\w){re.escape(p)}(?!\w)", texto) for p in PALAVRAS_DE_TIPO)


def pokemon_citados(texto: str) -> list[str]:
    """Ids dos Pokémon (dos dados do site) cujo nome aparece no texto.
    Citar a forma normal (ex.: "Charizard") traz também as Megas dela."""
    pokemon = dados.carregar_pokemon()
    texto = texto.lower()
    citados = []
    for pid, info in pokemon.items():
        if re.search(rf"(?<![\w-]){re.escape(info['nome'].lower())}(?![\w-])", texto):
            citados.append(pid)
    # As Megas e formas da mesma espécie de quem foi citado
    especies = {pokemon[pid]["especie_base"] for pid in citados}
    extras = [pid for pid, info in pokemon.items() if info["especie_base"] in especies
              and info["mega"] and pid not in citados]
    return (citados + extras)[:MAX_POKEMON_NOS_FATOS]


def fatos_do_pokemon(pid: str) -> str:
    """Tipos, status, habilidades e o que cada tipo de golpe faz nele (calculado pela tabela)."""
    info = dados.carregar_pokemon()[pid]
    habilidades = dados.carregar_habilidades()
    dano = {golpe: efetividade(golpe, info["tipos"]) for golpe in TIPOS}
    grupos = [("toma 4x de", [t for t, x in dano.items() if x == 4]),
              ("toma 2x de", [t for t, x in dano.items() if x == 2]),
              ("resiste (0,5x ou 0,25x) a", [t for t, x in dano.items() if 0 < x < 1]),
              ("é IMUNE (0x) a", [t for t, x in dano.items() if x == 0])]
    status = info["status"]
    from src.analise import HABILIDADES_DEFENSIVAS  # ex.: Levitate = imune a Terrestre
    notas_habilidade = [
        f"com {habilidades.get(h, h)}: " + ", ".join(
            f"{TIPOS_PT[t]} vira {str(dano[t] * x).replace('.', ',').removesuffix(',0')}x"
            for t, x in HABILIDADES_DEFENSIVAS[h].items())
        for h in info["habilidades"] if h in HABILIDADES_DEFENSIVAS]
    return (f"- {info['nome']}: tipo {_pt(info['tipos'])}; status base HP {status['hp']}, "
            f"Atk {status['atk']}, Def {status['def']}, SpA {status['spa']}, SpD {status['spd']}, "
            f"Spe {status['spe']}; habilidades possíveis: "
            f"{', '.join(habilidades.get(h, h) for h in info['habilidades'])}. "
            + "; ".join(f"{rotulo} {_pt(tipos)}" for rotulo, tipos in grupos if tipos)
            + (f". Habilidade muda: {'; '.join(notas_habilidade)}" if notas_habilidade else "") + ".")


def _perguntas_recentes(historico: list[dict]) -> str:
    """As 2 últimas perguntas do usuário: é delas que saem os fatos e a tabela."""
    return " ".join([m["content"] for m in historico if m["role"] == "user"][-2:])


def fatos_da_conversa(historico: list[dict]) -> str:
    """Fatos calculados pelo código sobre os Pokémon citados nas últimas perguntas."""
    try:
        linhas = [fatos_do_pokemon(pid) for pid in pokemon_citados(_perguntas_recentes(historico))]
    except Exception:  # sem os dados, o chat continua sem os fatos
        linhas = []
    if not linhas:
        return ""
    return "Fatos dos Pokémon citados (calculados pelo site):\n" + "\n".join(linhas)


def chave_da_api(secrets=None) -> str | None:
    """A chave vem dos Secrets do Streamlit (site publicado) ou de uma variável de
    ambiente (no PC). Nunca fica no repositório."""
    nome = config.CHAT_NOME_DA_CHAVE
    try:
        if secrets is not None and nome in secrets:
            return str(secrets[nome]).strip() or None
    except Exception:  # sem arquivo de secrets, o Streamlit dá erro ao ler
        pass
    return os.environ.get(nome, "").strip() or None


def _encurtar(mensagem: dict, ultima: bool) -> dict:
    """Respostas antigas do agente vão cortadas: o histórico pesa em toda chamada."""
    texto = mensagem["content"]
    if mensagem["role"] == "assistant" and not ultima and len(texto) > config.CHAT_MAX_CARACTERES_ANTIGOS:
        texto = texto[:config.CHAT_MAX_CARACTERES_ANTIGOS] + "…"
    return {"role": mensagem["role"], "content": texto}


def montar_mensagens(historico: list[dict]) -> list[dict]:
    """[prompt de sistema: papel do agente + (tabela de tipos) + (fatos)] + as últimas mensagens.
    A tabela só vai quando a pergunta fala de tipos; os fatos, quando cita Pokémon."""
    recentes = historico[-config.CHAT_MAX_MENSAGENS:]
    partes = [PAPEL_DO_AGENTE]
    if fala_de_tipos(_perguntas_recentes(recentes)):
        partes.append(tabela_de_tipos_em_texto())
    fatos = fatos_da_conversa(recentes)
    if fatos:
        partes.append(fatos)
    return [{"role": "system", "content": "\n\n".join(partes)}] + [
        _encurtar(m, n == len(recentes) - 1) for n, m in enumerate(recentes)]


class ErroDoChat(Exception):
    """Erro com uma mensagem amigável para mostrar no chat."""


def _pedir(mensagens: list[dict], chave: str, modelo: str, post,
           ferramentas: list[dict] | None = None) -> requests.Response:
    corpo = {"model": modelo, "messages": mensagens, "temperature": config.CHAT_TEMPERATURA,
             "max_tokens": config.CHAT_MAX_TOKENS}
    if ferramentas:
        corpo["tools"] = ferramentas
        corpo["tool_choice"] = "auto"
    if modelo.startswith("openai/gpt-oss"):
        corpo["reasoning_effort"] = "low"  # pensa pouco: responde mais rápido
    return post(config.CHAT_API_URL, json=corpo, timeout=30,
                headers={"Authorization": f"Bearer {chave}"})


def _modelo_fora_do_ar(resposta) -> bool:
    texto = resposta.text.lower()
    return resposta.status_code in (400, 404) and "model" in texto and any(
        trecho in texto for trecho in ("not exist", "not found", "decommissioned", "does not"))


def _chamar(mensagens: list[dict], chave: str, post, ferramentas=None, dormir=sleep) -> dict:
    """Uma chamada à API. Devolve a mensagem do agente ({content, tool_calls?}).
    Se o modelo principal não existir mais, tenta o reserva."""
    try:
        resposta = _pedir(mensagens, chave, config.CHAT_MODELO, post, ferramentas)
        if _modelo_fora_do_ar(resposta):
            resposta = _pedir(mensagens, chave, config.CHAT_MODELO_RESERVA, post, ferramentas)
        if resposta.status_code == 400 and ferramentas and "tool" in resposta.text.lower():
            # O modelo errou o formato da ferramenta (acontece às vezes): tenta mais uma vez.
            resposta = _pedir(mensagens, chave, config.CHAT_MODELO, post, ferramentas)
            if resposta.status_code == 400:  # errou de novo: responde sem ferramentas
                resposta = _pedir(mensagens, chave, config.CHAT_MODELO, post)
        espera = segundos_de_espera(resposta) if resposta.status_code == 429 else None
        if espera is not None and not limite_do_dia(resposta) and espera <= config.CHAT_ESPERA_MAXIMA:
            # Limite por minuto com espera curta: espera e tenta de novo, sem o usuário ver erro.
            dormir(espera)
            resposta = _pedir(mensagens, chave, config.CHAT_MODELO, post, ferramentas)
    except requests.RequestException as erro:
        raise ErroDoChat("Não consegui falar com o agente agora (sem conexão). "
                         "Tente de novo em instantes.") from erro

    if resposta.status_code == 401:
        raise ErroDoChat("A chave da API foi recusada. Confira o GROQ_API_KEY nos Secrets.")
    if resposta.status_code == 429:
        raise ErroDoChat(mensagem_de_limite(resposta))
    if resposta.status_code != 200:
        raise ErroDoChat(f"O agente respondeu com erro ({resposta.status_code}). Tente de novo.")
    try:
        mensagem = resposta.json()["choices"][0]["message"]
        assert isinstance(mensagem, dict)
    except (ValueError, KeyError, IndexError, TypeError, AssertionError) as erro:
        raise ErroDoChat("O agente mandou uma resposta que não entendi. Tente de novo.") from erro
    return mensagem


def segundos_de_espera(resposta) -> int | None:
    """Quanto a Groq mandou esperar no erro 429 ('Please try again in 7m12.3s')."""
    espera = re.search(r"try again in (?:(\d+)h)?(?:(\d+)m)?(?:([\d.]+)s)?", resposta.text or "")
    if espera and any(espera.groups()):
        h, m, seg = (float(g or 0) for g in espera.groups())
        return math.ceil(h * 3600 + m * 60 + seg)
    try:
        return int(float(resposta.headers.get("retry-after")))
    except (AttributeError, TypeError, ValueError):
        return None


def limite_do_dia(resposta) -> bool:
    return any(t in (resposta.text or "") for t in ("per day", "(TPD)", "(RPD)"))


def mensagem_de_limite(resposta) -> str:
    """Erro 429 (limite do plano grátis) em português, dizendo quanto esperar.
    A Groq manda algo como: 'Rate limit reached ... on tokens per minute (TPM): Limit 8000,
    Used 7400, Requested 1200. Please try again in 4.5s.'"""
    total = segundos_de_espera(resposta)
    quanto = "" if total is None else (f"{total} s" if total < 60 else f"{math.ceil(total / 60)} min")
    if limite_do_dia(resposta):
        return ("O limite gratuito de hoje da API da Groq acabou"
                + (f" (libera em {quanto})" if quanto else "") + ". Tente mais tarde.")
    return ("Muitas perguntas seguidas: o plano grátis da Groq aceita poucos tokens por minuto. "
            + (f"Espere {quanto} e tente de novo." if quanto else "Espere uns segundos e tente de novo."))


def _texto(mensagem: dict) -> str:
    return ((mensagem.get("content") or "").strip()
            or "(o agente não respondeu nada; tente perguntar de outro jeito)")


def perguntar(mensagens: list[dict], chave: str, post=None) -> str:
    """Manda a conversa para a API (sem ferramentas) e devolve o texto da resposta.
    (post pode ser trocado por uma função falsa nos testes.)"""
    return _texto(_chamar(mensagens, chave, post or requests.post))


def conversar(historico: list[dict], chave: str, time: list[dict] | None = None,
              post=None) -> dict:
    """Responde a última pergunta deixando o agente usar as ferramentas do site.

    Loop do "tool calling": enquanto o agente pedir ferramentas (até
    CHAT_MAX_FERRAMENTAS rodadas), o site roda cada uma e devolve o resultado;
    quando ele responde em texto, acabou.
    Devolve {texto, ferramentas: [nomes usados], time: time proposto ou None}.
    """
    post = post or requests.post
    time = time or []
    mensagens = montar_mensagens(historico)
    usadas, proposta = [], None
    for _ in range(config.CHAT_MAX_FERRAMENTAS):
        mensagem = _chamar(mensagens, chave, post, DEFINICOES)
        chamadas = mensagem.get("tool_calls") or []
        if not chamadas:
            break
        mensagens.append({"role": "assistant", "content": mensagem.get("content") or "",
                          "tool_calls": chamadas})
        for chamada in chamadas:
            funcao = chamada.get("function", {})
            resultado, time_proposto = executar(funcao.get("name", ""), funcao.get("arguments"), time)
            proposta = time_proposto or proposta
            usadas.append(NOMES_BONITOS.get(funcao.get("name"), funcao.get("name", "?")))
            mensagens.append({"role": "tool", "tool_call_id": chamada.get("id", ""),
                              "content": resultado})
    else:  # muitas rodadas: pede a resposta final sem ferramentas
        mensagem = _chamar(mensagens, chave, post)
    return {"texto": _texto(mensagem), "ferramentas": list(dict.fromkeys(usadas)),
            "time": proposta}
