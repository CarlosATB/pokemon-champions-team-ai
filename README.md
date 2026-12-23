# Pokémon Champions Team AI

[![Tela "Montar o time" do site](docs/site.png)](https://pokemon-champions-team-ai.streamlit.app/)

IA que analisa times de **Pokémon Champions** no formato de **duplas (VGC)**: aponta fraquezas, checa as funções do time e recomenda habilidades, itens, golpes e parceiros com base em dados reais de uso. Feito em **Python + Streamlit**.

> Trabalho prático da disciplina de Inteligência Artificial (CEUB).
>
> 🌐 **Site:** <https://pokemon-champions-team-ai.streamlit.app/> (Streamlit Community Cloud; atualiza a cada merge na `main`)

---

## O que a IA faz

1. **Sistema de Recomendação** — usa as estatísticas de milhares de batalhas reais (Smogon / Pokémon Showdown). A ideia é a mesma da recomendação de uma loja online: *"quem usa este Pokémon também costuma usar esta habilidade, este item e este parceiro"*. Em **Trocar um Pokémon**, quem decide é a IA da análise: ela testa cada Pokémon do meta no lugar de quem sai e sugere as trocas que mais aumentam a chance de vencer.
2. **Análise do time feita pela IA** — um modelo de **Machine Learning (regressão logística, feita com numpy)** aprendeu com **milhares de batalhas reais do Pokémon Showdown** (replays de jogadores com rating 1200+) quais pontos fazem um time **vencer**. Ele avalia o time em 5 categorias, em ordem de importância: **cobertura contra o top 10** (ataque e defesa), **sinergia** (aparecem juntos no meta, cobrem as fraquezas um do outro), **winrate** dos Pokémon, **controle de velocidade** (breakers rápidos, Trick Room, Tailwind) e **situacionais** (Fake Out, Screens e clima — só contam se o time se beneficia), além de um **ponto de alerta** para times com físicos demais. Dá uma nota de 0 a 10, responde "Fake Out / Screens / clima ajudam o time?" e mostra tudo em **gráficos** (inclusive os resultados do treinamento). As abas de fraquezas, cobertura e funções de duplas continuam como dados de apoio em "Detalhes"; as **ameaças do meta** aparecem junto com a análise da IA. Visual carvão (cinza-escuro) com painéis de vidro e ícones da biblioteca **Material Symbols**. O botão **Auto build** monta todos os Pokémon do time de uma vez com a build recomendada (a mais usada no meta, sem repetir item).
3. **Chat com um agente de IA** — o botão redondo no canto inferior direito abre um chat (em todas as abas). O agente é um modelo de linguagem da **Groq** (API gratuita) que responde perguntas sobre Pokémon e duplas (VGC) em português, conhecendo as regras do Champions. Ele está ligado ao site: responde sobre o time montado nos cards, monta times a pedido (ex.: "quero um time com Umbreon") com os algoritmos do próprio site e tem o botão **Colocar no time**, que preenche os cards. Detalhes em [Chat com o agente de IA](#chat-com-o-agente-de-ia-srcchat_iapy).
4. **Algoritmo Genético** *(opcional)* — testa trocas no time e vai "evoluindo" para versões com melhor cobertura e sinergia.

Cada sugestão vem com a explicação do **porquê**.

## Quem fez o quê

Trabalho em dupla:

- **Carlos** ([CarlosATB](https://github.com/CarlosATB)) — ideia e planejamento do projeto ([`CHECKLIST.md`](CHECKLIST.md)); dados (Smogon, PokéAPI, Showdown e a amostra de replays da M-D); análise do time por regras (fraquezas, cobertura, funções de duplas, ameaças do meta); sistema de recomendação por co-ocorrência (habilidade, item, golpes, parceiros e substitutos); **quase toda a interface**: tela **Montar o time** no estilo teambuilder (6 cards, sprites, dado, ajustes de EVs/natureza, Importar/Exportar do Showdown), telas de análise e recomendações, **Mais usados**, **Sobre**, tema escuro, grade de tipos e abas no topo; **chat com o agente de IA** (Groq, com tool calling ligado ao time); atualização para a regulamentação M-D; testes e publicação no Streamlit Cloud.
- **valiinn** ([valiinn](https://github.com/valiinn)) — **IA da análise com Machine Learning** (regressão logística treinada com replays reais: `src/modelo_nota.py`, `src/replays.py`, `src/dicas_ia.py`, aba de gráficos); **Trocar um Pokémon com a IA** (`src/trocas_ia.py`); ajustes visuais (fundo carvão com painéis de vidro, ícones Material Symbols, análise em cards e navegação em 3 visões) e o botão **Auto build**.

## Formato considerado

- Pokémon Champions, duplas, nível 50 — leva 6 e escolhe 4.
- Não pode repetir espécie nem item; uma Mega Evolução por batalha; sem Tera.
- A regulamentação atual fica configurada em [`src/config.py`](src/config.py). Quando ela mudar, basta atualizar esse arquivo.

## Estrutura do projeto

```
pokemon-champions-team-ai/
├── app.py              # interface (Streamlit): 1. Seu time, 2. Análise, 3. Recomendações
├── .streamlit/config.toml # tema escuro
├── src/
│   ├── config.py       # regulamentação, regras do formato e fontes de dados
│   ├── baixar_dados.py # baixa os dados (Showdown, PokéAPI, Smogon) e gera o cache
│   ├── dados.py        # lê o cache em JSON (usado pelo resto do projeto)
│   ├── nomes.py        # padroniza os nomes entre as fontes
│   ├── tipos.py        # tabela de efetividade de tipos 18 × 18
│   ├── funcoes_duplas.py # golpes/habilidades de cada função de duplas
│   ├── leitor.py       # lê o time no formato do Showdown (botão Export)
│   ├── tela_montar.py  # 1. Seu time: 6 cards, dado, ajustes, Importar/Exportar
│   ├── navegacao.py    # 2. O que a IA achou: 3 visões (Análise da IA / Melhorar o time / Detalhes)
│   ├── tela_analise.py # visão "Análise da IA" (nota, cards por categoria, ameaças do meta, próximo passo) e "Detalhes"
│   ├── tela_recomendacoes.py # visão "Melhorar o time": trocas da IA, montagem, parceiros
│   ├── importar_exportar.py # texto do Showdown <-> cards
│   ├── opcoes.py       # opções dos seletores (ordenadas pelo uso), dado, Pedra Mega
│   ├── visual.py       # cores dos tipos, ícones (Material Symbols) e CSS (carvão com vidro)
│   ├── validacao.py    # confere as regras do formato (espécie/item repetido, Megas...)
│   ├── analise.py      # fraquezas, cobertura ofensiva, funções e ameaças do meta
│   ├── dicas.py        # transforma a análise em dicas em texto
│   ├── recomendacao.py # habilidade/item/golpes/EVs, parceiros e substitutos (co-ocorrência)
│   ├── replays.py      # baixa e lê batalhas reais (replays) do Pokémon Showdown
│   ├── modelo_nota.py  # Machine Learning: pontos da análise + regressão logística (quem vence?)
│   ├── dicas_ia.py     # dicas e respostas escritas a partir do que o modelo aprendeu
│   ├── chat_ia.py      # chat: papel do agente + chamada da API da Groq + loop das ferramentas
│   ├── ferramentas_chat.py # ferramentas do agente (ver o time, montar time, trocas, build)
│   ├── montador.py     # monta um time a pedido (recomendação + IA treinada)
│   ├── tela_chat.py    # o chatzinho flutuante no canto inferior direito
│   ├── trocas_ia.py    # "Trocar um Pokémon": a IA testa cada troca e mede o ganho de força
│   └── times_exemplo.py # times prontos para testes e demonstração
├── data/
│   ├── raw/            # dados baixados (Smogon, PokéAPI)
│   └── processed/      # dados tratados usados pelo app
├── static/sprites/     # imagens dos Pokémon e dos itens (PokéAPI), servidas pelo Streamlit
├── tests/              # testes automatizados
├── requirements.txt
└── CHECKLIST.md        # acompanhamento do projeto
```

## Como rodar localmente

```bash
# 1. Clonar o repositório
git clone https://github.com/CarlosATB/pokemon-champions-team-ai.git
cd pokemon-champions-team-ai

# 2. (Opcional) criar um ambiente virtual
python -m venv .venv
# Windows: .venv\Scripts\activate   |   Linux/Mac: source .venv/bin/activate

# 3. Instalar as dependências
pip install -r requirements.txt

# 4. (Só quando mudar a regulamentação/mês) baixar os dados
python -m src.baixar_dados

# 5. (Opcional) baixar mais batalhas reais e treinar de novo a IA da análise
python -m src.replays 12000   # baixa até 12.000 batalhas (continua de onde parou)
python -m src.modelo_nota      # treina, avalia e salva o modelo

# 6. Rodar o site
streamlit run app.py

# 7. Rodar os testes
pytest
```

### Como funciona a IA da análise (`src/modelo_nota.py`)

1. **Dados** — 12.000 batalhas reais do formato de duplas do Champions, baixadas dos replays públicos do Pokémon Showdown (`src/replays.py`). Para cada batalha guardamos os 2 times (Pokémon, golpes, item, habilidade) e quem venceu. Usamos as de rating 1200+ (≈ 5.000), onde o time pesa mais que o erro de jogador iniciante.
2. **Pontos da análise (entradas)** — 12 números por time, em 5 categorias + 1 alerta, **em ordem de importância**:
   1. *Cobertura contra o top 10 mais usados*: ataque (quantos o time acerta com dano dobrado) e defesa (quantos ataques do top 10 alguém resiste).
   2. *Sinergia*: aparecem juntos no meta (parceiros do Smogon) e cobrem as fraquezas um do outro.
   3. *Winrate*: média da taxa de vitória de cada Pokémon nas batalhas de treino (suavizada, e sem contar a própria batalha — senão a IA "colaria").
   4. *Controle de velocidade*: breakers rápidos (velocidade ≥ 100 e ataque ≥ 110), Trick Room (lentos com quem usa TR), Tailwind.
   5. *Situacionais* — só contam se o time **se beneficia** deles, então quase nunca são a melhor categoria:
      - *Fake Out*: +1 se outro Pokémon faz setup ou prepara o campo (Tailwind, Trick Room, Screens…); −1 se o time tem Psychic Terrain (bloqueia prioridade); 0 se não usa.
      - *Screens* (Reflect, Light Screen, Aurora Veil): +1 se protegem alguém que faz setup ou joga no Trick Room.
      - *Clima*: quantos aproveitam − quantos são prejudicados (0 se o time não coloca clima).
   - *Ponto de alerta*: muitos atacantes físicos e poucos especiais (físicos − especiais − 2). Ameaças bulky do meta (Defesa ≥ 100, ex.: Kingambit) seguram bem golpes físicos — o peso desse ponto só pode tirar força.
3. **Modelo** — regressão logística com descida do gradiente: recebe a diferença entre as categorias do time 1 e do time 2 e aprende a probabilidade de o time 1 vencer. O treino **respeita a ordem**: cada categoria pesa pelo menos 0,01 a mais que a de baixo (Cobertura > Sinergia > Winrate > Velocidade > Situacionais) e o alerta só pode ser ≤ 0. Pesos aprendidos: 0,058 > 0,048 > 0,038 > 0,028 > 0,018; alerta −0,026.
4. **Avaliação** — 80% treino / 20% teste e validação cruzada (5 partes): acerta ≈ 52% de quem venceu (chutar dá 50%). É pouco porque **quem joga melhor costuma vencer com qualquer time** — a montagem explica só uma parte do resultado, e o site deixa isso claro. Sem a ordem, os dados sozinhos dariam ≈ 56% apoiados quase só no winrate; a ordem troca um pouco de acerto por uma análise que segue o que importa no VGC.
5. **Uso** — o modelo fica salvo em `data/processed/modelo_nota.json`. Na análise do site aparecem a nota (0 a 10 = mais forte que X% dos times reais), as dicas, as respostas sobre Fake Out/Screens/clima e a aba **Gráficos** (notas por categoria, impacto de cada ponto, seu time × vencedores × perdedores, pesos aprendidos, acurácia e a força dos times reais). A nota aparece com o time completo (6 Pokémon).
6. **Trocar um Pokémon** (`src/trocas_ia.py`) — para cada candidato do meta, a IA monta o time com ele no lugar de quem sai (golpes, item e habilidade mais usados) e calcula a nova força; as sugestões são as de maior ganho, explicadas pelos pontos que mais mudam. Se o usuário não escolhe quem sai, a IA testa trocar cada um e fica com a melhor troca. Com menos de 6 Pokémon, vale a regra antiga (co-ocorrência + fraquezas + funções).

### Chat com o agente de IA (`src/chat_ia.py`)

1. **Prompt** — a mensagem de sistema diz ao agente as regras do formato (sem Tera, sem repetir espécie/item…) e pede para responder em português, curto, sem inventar. Vão também as últimas 10 mensagens da conversa.
   - **Contra a "alucinação":** modelos de linguagem às vezes inventam (ex.: "Fada toma 4x de Dragão", quando Fada é imune). Por isso o código manda junto **fatos calculados**: a tabela de tipos do projeto (`src/tipos.py`) e, para cada Pokémon citado na conversa, tipos, status base, habilidades e as fraquezas/resistências/imunidades já calculadas (inclusive Levitate e afins). O agente é instruído a usar só esses fatos; se um Pokémon não está nos dados, ele avisa que não é da regulamentação. Modelo maior (`openai/gpt-oss-120b`) e temperatura baixa (0,2).
2. **Resposta** — a conversa é enviada para a API da Groq (compatível com a da OpenAI) pelo `requests`; sem biblioteca nova. Modelo em `src/config.py` (`CHAT_MODELO`), com um reserva caso ele saia do ar.
3. **Ferramentas (tool calling)** — o agente não monta nem analisa times sozinho. Ele recebe a lista de ferramentas do site (`src/ferramentas_chat.py`), escolhe qual chamar, o código do site roda e devolve o resultado em texto, e o agente só explica:
   - `ver_meu_time` — o time dos cards + análise, nota da IA e parceiros sugeridos;
   - `montar_time` — `src/montador.py`: começa com os Pokémon pedidos, completa com a **recomendação por co-ocorrência**, a **IA treinada** testa trocas nos que não foram pedidos e cada um recebe a build mais usada (sem repetir item, no máximo 1 Mega);
   - `sugerir_trocas` (trocas da IA) e `build_do_pokemon` (build mais usada).
4. **Economia de tokens** — o plano grátis da Groq aceita uns 8 mil tokens por minuto e 200 mil por dia, contando prompt, histórico, ferramentas e resposta, e cada pergunta com ferramenta faz 2 chamadas. Por isso: prompt curto, tabela de tipos só quando a pergunta fala de tipos, fatos só dos Pokémon das 2 últimas perguntas, só as 6 últimas mensagens (respostas antigas cortadas), descrições e resultados das ferramentas enxutos e resposta de até 700 tokens. Se o limite por minuto estourar com espera curta (até 12 s), o chat espera e tenta de novo sozinho; senão, diz quanto esperar (ou que o limite do dia acabou).
5. **Chave** — fica nos **Secrets** do Streamlit Cloud (ou em `.streamlit/secrets.toml` no PC, que não vai para o GitHub). Sem chave, o chat mostra como configurar.

Para ligar o chat:

1. Crie uma conta grátis em <https://console.groq.com> → **API Keys** → **Create API Key** e copie a chave (`gsk_...`).
2. **No site publicado:** em share.streamlit.io, no app → **⋮ → Settings → Secrets**, cole `GROQ_API_KEY = "gsk_..."` e salve.
3. **No PC:** crie `.streamlit/secrets.toml` com a mesma linha (modelo em `.streamlit/secrets.example.toml`).

## Fontes de dados

- [Smogon Usage Stats](https://www.smogon.com/stats/) — estatísticas mensais de uso do Pokémon Showdown.
- [PokéAPI](https://pokeapi.co/) — tipos e status base dos Pokémon.
- [Pokémon Showdown](https://github.com/smogon/pokemon-showdown) — Pokémon e Megas legais, golpes, movepool, itens e habilidades do Champions.
- [Groq](https://console.groq.com/) — API gratuita do modelo de linguagem usado no chat.
- [Replays do Pokémon Showdown](https://replay.pokemonshowdown.com/) — batalhas reais (times e vencedor) usadas para treinar a IA da análise.
## Andamento

O progresso do projeto está em [`CHECKLIST.md`](CHECKLIST.md).

---

*Projeto acadêmico, sem fins comerciais. Pokémon é marca registrada da Nintendo, Creatures Inc. e GAME FREAK inc.*
