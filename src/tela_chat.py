"""
O chatzinho flutuante no canto inferior direito (em todas as abas do site).

- O botão redondo é um st.popover dentro de um container com key="chat_flutuante";
  o CSS em src/visual.py prende esse container no canto da tela.
- É um @st.fragment: mandar uma mensagem só redesenha o chat, não o site inteiro
  (a análise do time não roda de novo a cada pergunta).
- A conversa fica em st.session_state["chat_historico"]. Uma resposta pode trazer
  um time montado pelo site ("time"): ele aparece com o botão "Colocar no time".
- O time dos cards vem de tela_montar.cards_salvos(), que lê o session_state:
  funciona em qualquer aba.
A lógica (papel do agente, ferramentas e chamada da API) está em src/chat_ia.py
e src/ferramentas_chat.py.
"""

import streamlit as st

from src import config
from src.chat_ia import ErroDoChat, chave_da_api, conversar
from src.montador import time_dos_cards
from src.tela_montar import cards_salvos, colocar_cards

HISTORICO = "chat_historico"
ATUALIZAR_SITE = "chat_atualizar_site"
BOAS_VINDAS = ("Oi! Sou o assistente do site e uso as IAs dele. Experimente: "
               "*\"Quero um time com Umbreon\"*, *\"Qual o maior problema do meu time?\"* "
               "ou *\"Quem eu troco no meu time?\"*")


def _ler_secrets():
    try:
        return st.secrets
    except Exception:
        return None


def _sem_chave() -> None:
    st.info(
        f"O chat precisa de uma chave da API da Groq (grátis). Crie em console.groq.com → "
        f"API Keys e cadastre como `{config.CHAT_NOME_DA_CHAVE}` nos Secrets do Streamlit "
        f"(ou em `.streamlit/secrets.toml` no PC).", icon=":material/key:")


def _time_atual() -> list[dict]:
    try:
        return time_dos_cards(cards_salvos())
    except Exception:  # sem dados ou card estranho: o chat segue sem o time
        return []


def _ao_colocar_no_time(cards: list[dict]) -> None:
    colocar_cards(cards)
    st.session_state["avisos_importar"] = []
    st.session_state[ATUALIZAR_SITE] = True  # o fragmento pede para o site todo redesenhar


def _mostrar_resposta(n: int, mensagem: dict) -> None:
    with st.chat_message("assistant"):
        st.markdown(mensagem["content"])
        proposta = mensagem.get("time")
        if proposta:
            nota = (f" · nota da IA {proposta['nota']:.1f}/10".replace(".", ",")
                    if proposta.get("nota") is not None else "")
            st.markdown(f"**Time montado pelo site**{nota}: " + ", ".join(proposta["nomes"]))
            st.button("Colocar no time", key=f"chat_colocar_{n}", icon=":material/group_add:",
                      type="primary", on_click=_ao_colocar_no_time, args=(proposta["cards"],))
        if mensagem.get("ferramentas"):
            st.caption("Usou: " + ", ".join(mensagem["ferramentas"]))


@st.fragment
def mostrar_chat() -> None:
    if st.session_state.pop(ATUALIZAR_SITE, False):
        st.rerun(scope="app")  # os cards mudaram: redesenha a página com o time novo
    historico = st.session_state.setdefault(HISTORICO, [])
    with st.container(key="chat_flutuante"):
        with st.popover(":material/chat:"):
            st.markdown("**Agente de IA** · pergunte sobre o seu time ou peça um time")
            chave = chave_da_api(_ler_secrets())
            if not chave:
                _sem_chave()
                return
            conversa = st.container(height=420, key="chat_conversa")
            with conversa:
                st.chat_message("assistant").markdown(BOAS_VINDAS)
                for n, mensagem in enumerate(historico):
                    if mensagem["role"] == "assistant":
                        _mostrar_resposta(n, mensagem)
                    else:
                        st.chat_message("user").markdown(mensagem["content"])

            pergunta = st.chat_input("Escreva sua pergunta...", key="chat_pergunta")
            if pergunta:
                historico.append({"role": "user", "content": pergunta})
                with conversa:
                    st.chat_message("user").markdown(pergunta)
                    with st.spinner("Pensando..."):
                        try:
                            resposta = conversar(historico, chave, _time_atual())
                        except ErroDoChat as erro:
                            historico.pop()  # a pergunta não foi respondida: não entra no histórico
                            st.warning(str(erro), icon=":material/error:")
                            return
                    mensagem = {"role": "assistant", "content": resposta["texto"],
                                "ferramentas": resposta["ferramentas"], "time": resposta["time"]}
                    historico.append(mensagem)
                    _mostrar_resposta(len(historico) - 1, mensagem)

            if historico:
                st.button("Limpar conversa", key="chat_limpar", icon=":material/delete:",
                          on_click=lambda: st.session_state[HISTORICO].clear(), type="tertiary")
