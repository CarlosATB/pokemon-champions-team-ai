"""Testes do chat com o agente de IA (sem chamar a API de verdade)."""

import pytest
from streamlit.testing.v1 import AppTest

from src import config
from apoio import precisa_dados

from src.chat_ia import (
    ErroDoChat, chave_da_api, fatos_do_pokemon, montar_mensagens, perguntar, pokemon_citados,
    tabela_de_tipos_em_texto,
)


class RespostaFalsa:
    def __init__(self, status: int, corpo: dict | None = None, texto: str = ""):
        self.status_code, self._corpo, self.text = status, corpo, texto

    def json(self):
        if self._corpo is None:
            raise ValueError("sem json")
        return self._corpo


def _resposta(texto: str) -> RespostaFalsa:
    return RespostaFalsa(200, {"choices": [{"message": {"content": texto}}]})


def test_chave_vem_dos_secrets_ou_do_ambiente(monkeypatch):
    monkeypatch.delenv(config.CHAT_NOME_DA_CHAVE, raising=False)
    assert chave_da_api({}) is None
    assert chave_da_api({config.CHAT_NOME_DA_CHAVE: " abc "}) == "abc"
    monkeypatch.setenv(config.CHAT_NOME_DA_CHAVE, "do-ambiente")
    assert chave_da_api(None) == "do-ambiente"


def test_mensagens_tem_o_papel_do_agente_e_limitam_o_historico():
    historico = [{"role": "user", "content": str(n)} for n in range(30)]
    mensagens = montar_mensagens(historico)
    assert mensagens[0]["role"] == "system" and "português" in mensagens[0]["content"]
    assert "sem Tera" in mensagens[0]["content"]  # conhece as regras do formato
    assert len(mensagens) == 1 + config.CHAT_MAX_MENSAGENS
    assert mensagens[-1]["content"] == "29"


def test_perguntar_manda_a_chave_e_le_a_resposta():
    chamadas = []

    def post(url, json, timeout, headers):
        chamadas.append((url, json, headers))
        return _resposta("  Use Intimidate.  ")

    assert perguntar([{"role": "user", "content": "oi"}], "minha-chave", post=post) == "Use Intimidate."
    url, corpo, headers = chamadas[0]
    assert url == config.CHAT_API_URL and corpo["model"] == config.CHAT_MODELO
    assert headers["Authorization"] == "Bearer minha-chave"


def test_modelo_fora_do_ar_usa_o_reserva():
    modelos = []

    def post(url, json, timeout, headers):
        modelos.append(json["model"])
        if len(modelos) == 1:
            return RespostaFalsa(404, texto='{"error": "The model does not exist"}')
        return _resposta("ok")

    assert perguntar([], "k", post=post) == "ok"
    assert modelos == [config.CHAT_MODELO, config.CHAT_MODELO_RESERVA]


@pytest.mark.parametrize("status, trecho", [(401, "chave"), (429, "por minuto"), (500, "500")])
def test_erros_viram_mensagens_amigaveis(status, trecho):
    with pytest.raises(ErroDoChat, match=trecho):
        perguntar([], "k", post=lambda *a, **k: RespostaFalsa(status, texto="erro"))


def test_tabela_de_tipos_no_prompt_tem_as_imunidades():
    tabela = tabela_de_tipos_em_texto()
    assert "- Dragão: 2x em Dragão; 0,5x em Aço; 0x/imune em Fada" in tabela
    assert "- Terrestre:" in tabela and "0x/imune em Voador" in tabela
    pergunta = [{"role": "user", "content": "Fada é fraca a quê?"}]
    assert tabela in montar_mensagens(pergunta)[0]["content"]
    # sem falar de tipos, a tabela fica de fora (economia de tokens)
    assert tabela not in montar_mensagens([{"role": "user", "content": "oi"}])[0]["content"]


def test_temperatura_baixa_e_modelo_maior():
    corpos = []

    def post(url, json, timeout, headers):
        corpos.append(json)
        return _resposta("ok")

    perguntar([], "k", post=post)
    assert corpos[0]["temperature"] == config.CHAT_TEMPERATURA <= 0.3
    assert corpos[0]["model"] == "openai/gpt-oss-120b"


@precisa_dados
def test_pokemon_citados_e_as_megas_deles():
    citados = pokemon_citados("o garchomp e o Rotom-Wash aguentam? e o xerneas?")
    assert "garchomp" in citados and "rotomwash" in citados
    assert any(pid.startswith("garchompmega") for pid in citados)  # a Mega vem junto
    assert all("xerneas" not in pid for pid in citados)  # não está nos dados da regulamentação
    assert pokemon_citados("oi, tudo bem?") == []


@precisa_dados
def test_fatos_calculados_pela_tabela():
    garchomp = fatos_do_pokemon("garchomp")
    assert "toma 4x de Gelo" in garchomp and "IMUNE (0x) a Elétrico" in garchomp
    assert "Levitate: Terrestre vira 0x" in fatos_do_pokemon("rotomwash")


@precisa_dados
def test_fatos_vao_no_prompt():
    sistema = montar_mensagens([{"role": "user", "content": "Garchomp é fraco a quê?"}])[0]["content"]
    assert "Fatos dos Pokémon citados" in sistema and "toma 4x de Gelo" in sistema


def _so_o_chat():
    from src.tela_chat import mostrar_chat
    mostrar_chat()


def test_chat_sem_chave_explica_como_configurar(monkeypatch):
    monkeypatch.delenv(config.CHAT_NOME_DA_CHAVE, raising=False)
    tela = AppTest.from_function(_so_o_chat).run()
    assert not tela.exception
    assert any("console.groq.com" in i.value for i in tela.info)


def test_chat_responde_com_a_api_falsa(monkeypatch):
    monkeypatch.setenv(config.CHAT_NOME_DA_CHAVE, "chave-de-teste")
    monkeypatch.setattr("requests.post", lambda *a, **k: _resposta("Resposta do agente"))
    tela = AppTest.from_function(_so_o_chat).run()
    tela.chat_input(key="chat_pergunta").set_value("Qual o problema do meu time?").run()
    assert not tela.exception
    historico = tela.session_state["chat_historico"]
    assert [m["role"] for m in historico] == ["user", "assistant"]
    assert historico[1]["content"] == "Resposta do agente"


# ---------------------------------------------------------------------------
# 2ª parte: ferramentas (tool calling)
# ---------------------------------------------------------------------------

def _pede_ferramenta(nome: str, argumentos: str) -> RespostaFalsa:
    return RespostaFalsa(200, {"choices": [{"message": {"content": None, "tool_calls": [
        {"id": "call_1", "type": "function", "function": {"name": nome, "arguments": argumentos}}]}}]})


def test_ferramentas_vao_na_chamada_e_o_resultado_volta_ao_agente(monkeypatch):
    from src import chat_ia
    corpos = []
    respostas = [_pede_ferramenta("ver_meu_time", "{}"), _resposta("Seu time é fraco a Fogo.")]

    def post(url, json, timeout, headers):
        corpos.append(json)
        return respostas[len(corpos) - 1]

    monkeypatch.setattr(chat_ia, "executar", lambda nome, args, time: (f"resultado de {nome}", None))
    resposta = chat_ia.conversar([{"role": "user", "content": "e o meu time?"}], "k", [], post=post)
    assert resposta["texto"] == "Seu time é fraco a Fogo."
    assert resposta["ferramentas"] == ["análise do seu time"] and resposta["time"] is None
    assert {f["function"]["name"] for f in corpos[0]["tools"]} >= {"ver_meu_time", "montar_time"}
    segunda = corpos[1]["messages"]
    assert segunda[-2]["tool_calls"][0]["id"] == "call_1"
    assert segunda[-1] == {"role": "tool", "tool_call_id": "call_1", "content": "resultado de ver_meu_time"}


def test_agente_preso_em_ferramentas_termina_sem_elas(monkeypatch):
    from src import chat_ia
    corpos = []

    def post(url, json, timeout, headers):
        corpos.append(json)
        return _pede_ferramenta("ver_meu_time", "{}") if "tools" in json else _resposta("fim")

    monkeypatch.setattr(chat_ia, "executar", lambda nome, args, time: ("ok", None))
    assert chat_ia.conversar([], "k", post=post)["texto"] == "fim"
    assert len(corpos) == config.CHAT_MAX_FERRAMENTAS + 1 and "tools" not in corpos[-1]


def test_prompt_manda_usar_as_ferramentas_e_nao_inventar_time():
    sistema = montar_mensagens([])[0]["content"]
    assert "montar_time" in sistema and "NUNCA escreva um time inventado" in sistema


@precisa_dados
def test_montar_time_pelo_agente_devolve_o_time_para_o_botao():
    from src.ferramentas_chat import executar
    texto, proposta = executar("montar_time", '{"pokemon": ["Umbreon"]}', [])
    assert "Umbreon" in texto and "co-ocorrência" in texto
    assert proposta["nomes"][0] == "Umbreon" and len(proposta["cards"]) == config.TEAM_SIZE
    assert "Umbreon @" in proposta["texto"]  # texto do Showdown para exportar
    texto, proposta = executar("montar_time", '{"pokemon": ["Charizard-Mega-Y", "Salamence-Mega"]}', [])
    assert proposta is None and "Mega" in texto


@precisa_dados
def test_ver_meu_time_e_trocas_usam_o_time_dos_cards():
    from apoio import time_exemplo
    from src.ferramentas_chat import executar
    time = time_exemplo("Meta")
    texto, _ = executar("ver_meu_time", "", time)
    assert time[0]["especie"] in texto and "Funções:" in texto
    assert "precisam de 6" in executar("sugerir_trocas", "{}", time[:3])[0]
    assert "Melhores substitutos" in executar("sugerir_trocas", "{}", time)[0]
    assert "Intimidate" in executar("build_do_pokemon", '{"pokemon": "Incineroar"}', [])[0]
    assert "não foi reconhecido" in executar("build_do_pokemon", '{"pokemon": "Agumon"}', [])[0]
    assert "deu erro" in executar("ver_meu_time", "{}", [{"quebrado": True}])[0]  # não derruba o chat


@precisa_dados
def test_botao_colocar_no_time_preenche_os_cards(monkeypatch):
    from src import chat_ia
    from src.ferramentas_chat import executar as executar_de_verdade
    respostas = iter([_pede_ferramenta("montar_time", '{"pokemon": ["Umbreon"]}'),
                      _resposta("Aqui está um time com Umbreon.")])
    monkeypatch.setenv(config.CHAT_NOME_DA_CHAVE, "chave-de-teste")
    monkeypatch.setattr("requests.post", lambda *a, **k: next(respostas))
    monkeypatch.setattr(chat_ia, "executar", executar_de_verdade)
    tela = AppTest.from_function(_so_o_chat, default_timeout=60).run()
    tela.chat_input(key="chat_pergunta").set_value("quero um time com Umbreon").run()
    assert not tela.exception, [e.value for e in tela.exception]
    resposta = tela.session_state["chat_historico"][-1]
    assert resposta["time"]["nomes"][0] == "Umbreon"
    tela.button(key="chat_colocar_1").click().run()
    assert not tela.exception, [e.value for e in tela.exception]
    assert tela.session_state["especie_0"] == "umbreon"
    assert all(tela.session_state[f"especie_{v}"] for v in range(config.TEAM_SIZE))


def test_erro_de_ferramenta_tenta_de_novo_e_depois_responde_sem_elas():
    corpos = []

    def post(url, json, timeout, headers):
        corpos.append(json)
        if "tools" in json:
            return RespostaFalsa(400, texto='{"error": {"code": "tool_use_failed"}}')
        return _resposta("resposta sem ferramentas")

    from src.chat_ia import conversar
    assert conversar([], "k", post=post)["texto"] == "resposta sem ferramentas"
    assert ["tools" in c for c in corpos] == [True, True, False]


# ---------------------------------------------------------------------------
# Economia de tokens e limite do plano grátis
# ---------------------------------------------------------------------------

def test_historico_antigo_vai_cortado():
    historico = [{"role": "user", "content": "oi"}, {"role": "assistant", "content": "a" * 2000},
                 {"role": "user", "content": "e agora?"}, {"role": "assistant", "content": "b" * 2000}]
    mensagens = montar_mensagens(historico)
    assert len(mensagens[2]["content"]) <= config.CHAT_MAX_CARACTERES_ANTIGOS + 1  # antiga: cortada
    assert len(mensagens[4]["content"]) == 2000  # a última fica inteira


@precisa_dados
def test_prompt_e_ferramentas_cabem_no_limite_por_minuto():
    import json
    from src.ferramentas_chat import DEFINICOES
    sistema = montar_mensagens([{"role": "user", "content": "quero um time com Umbreon"}])[0]["content"]
    tokens = (len(sistema) + len(json.dumps(DEFINICOES, ensure_ascii=False))) // 4  # ~4 letras/token
    assert tokens < 800  # eram ~2.000 antes da economia


def test_limite_por_minuto_curto_espera_e_tenta_de_novo():
    from src.chat_ia import _chamar
    esperas, respostas = [], iter([
        RespostaFalsa(429, texto="Rate limit reached on tokens per minute (TPM). Please try again in 2.5s."),
        _resposta("ok")])
    mensagem = _chamar([], "k", lambda *a, **k: next(respostas), dormir=esperas.append)
    assert mensagem["content"] == "ok" and esperas == [3]


@pytest.mark.parametrize("texto, trecho", [
    ("on tokens per minute (TPM): Limit 8000. Please try again in 40.2s.", "Espere 41 s"),
    ("on tokens per day (TPD): Limit 200000. Please try again in 7m12.3s.", "de hoje"),
    ("erro", "Espere uns segundos"),
])
def test_limite_vira_mensagem_dizendo_quanto_esperar(texto, trecho):
    with pytest.raises(ErroDoChat, match=trecho):
        perguntar([], "k", post=lambda *a, **k: RespostaFalsa(429, texto=texto))
