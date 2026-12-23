"""
Configuração central do projeto.

Tudo que depende da regulamentação atual do Pokémon Champions fica AQUI.
Quando a regulamentação mudar (ex.: M-C -> M-D), basta atualizar este arquivo
e baixar os dados novamente. Nenhum outro arquivo precisa ser alterado.
"""

from pathlib import Path

# ---------------------------------------------------------------------------
# Regulamentação / formato
# ---------------------------------------------------------------------------

# Nome amigável, usado na interface.
REGULATION_NAME = "Regulamentação M-D"

# Código do formato no Pokémon Showdown (duplas/VGC do Pokémon Champions).
# M-D vale de 02/12/2026 a 03/03/2027 (a M-C foi de 09/09 a 02/12/2026).
FORMAT_ID = "gen9championsvgc2026regmd"

# Formato e mês das estatísticas de uso do Smogon (formato AAAA-MM).
# O Smogon publica as estatísticas de um mês só no começo do mês seguinte, então
# as da M-D (dezembro/2026) saem no começo de janeiro/2027. Até lá, usamos as da
# M-C: a M-D tem TODOS os Pokémon da M-C e mais 28 novos (os novos ficam sem dados de uso).
# Quando sair: STATS_FORMAT_ID = FORMAT_ID, STATS_MONTH = "2026-12" e
# rodar `python -m src.baixar_dados smogon` no PC (a nuvem não acessa o smogon.com).
# Enquanto isso, o uso.json pode vir de replays da M-D: `python -m src.uso_replays`
# (o uso do Smogon fica guardado em uso_smogon.json; o comando smogon acima o substitui).
STATS_FORMAT_ID = "gen9championsvgc2026regmc"
STATS_MONTH = "2026-09"

# Enquanto o Smogon não publica: estatísticas tiradas de replays da regulamentação atual
# (src/uso_replays.py). Formatos buscados: o normal e o melhor de 3 (que mostra a ficha completa).
REPLAYS_FORMATOS = [FORMAT_ID + "bo3", FORMAT_ID]

# Corte de rating das estatísticas do Smogon.
# 0 = todas as batalhas | 1500 / 1630 / 1760 = só jogadores mais fortes.
# 1500 é um bom equilíbrio entre quantidade de dados e qualidade dos jogadores.
STATS_RATING = 1500

# "Mod" do Pokémon Showdown que define quem é legal nesta regulamentação.
# M-C e M-D usam "champions"; a M-B usava "championsregmb".
SHOWDOWN_MOD = "champions"

# ---------------------------------------------------------------------------
# Regras do formato (duplas do Pokémon Champions)
# ---------------------------------------------------------------------------

LEVEL = 50            # todos os Pokémon jogam no nível 50
TEAM_SIZE = 6         # leva 6 para a batalha...
PICK_SIZE = 4         # ...e escolhe 4
SPECIES_CLAUSE = True  # não pode repetir espécie
ITEM_CLAUSE = True     # não pode repetir item
MAX_MEGA_PER_BATTLE = 1  # só uma Mega Evolução por batalha
HAS_TERA = False       # o Champions não tem Terastalização
EV_MAX = 32            # pontos de status (os "EVs" do Champions): até 32 em cada status...
EV_TOTAL = 66          # ...e até 66 somando todos

# ---------------------------------------------------------------------------
# Fontes de dados
# ---------------------------------------------------------------------------

SMOGON_STATS_BASE = "https://www.smogon.com/stats"
POKEAPI_BASE = "https://pokeapi.co/api/v2"
SHOWDOWN_GITHUB_BASE = "https://raw.githubusercontent.com/smogon/pokemon-showdown/master"
# Imagens: espelhos da PokéAPI no GitHub (funcionam até de onde a pokeapi.co é bloqueada).
POKEAPI_INDICE_BASE = "https://raw.githubusercontent.com/PokeAPI/api-data/master/data/api/v2"
SPRITES_BASE = "https://raw.githubusercontent.com/PokeAPI/sprites/master/sprites"
# Replays (batalhas gravadas) públicos do Pokémon Showdown: times + quem venceu.
REPLAYS_BASE = "https://replay.pokemonshowdown.com"


def smogon_chaos_url(
    month: str = STATS_MONTH,
    format_id: str = STATS_FORMAT_ID,
    rating: int = STATS_RATING,
) -> str:
    """URL do arquivo 'chaos' do Smogon: o JSON completo com uso, golpes,
    habilidades, itens, EVs e parceiros de cada Pokémon."""
    return f"{SMOGON_STATS_BASE}/{month}/chaos/{format_id}-{rating}.json"


def showdown_legalidade_url(mod: str = SHOWDOWN_MOD) -> str:
    """URL do arquivo do Showdown que diz quais Pokémon são legais no mod."""
    return f"{SHOWDOWN_GITHUB_BASE}/data/mods/{mod}/formats-data.ts"


def showdown_url(arquivo: str, mod: str | None = SHOWDOWN_MOD) -> str:
    """URL de um arquivo de dados do Showdown (ex.: "moves.ts").

    Com mod: a versão do Champions (só o que muda em relação ao jogo base).
    Com mod=None: a versão base, com todos os detalhes.
    """
    if mod is None:
        return f"{SHOWDOWN_GITHUB_BASE}/data/{arquivo}"
    return f"{SHOWDOWN_GITHUB_BASE}/data/mods/{mod}/{arquivo}"


# ---------------------------------------------------------------------------
# Chat com o agente de IA (src/chat_ia.py)
# ---------------------------------------------------------------------------

# Groq: API gratuita (com limite de uso) e compatível com a da OpenAI.
# Para usar outra API compatível (ex.: Grok da xAI, "https://api.x.ai/v1/chat/completions"),
# basta trocar o endereço, o modelo e o nome da chave aqui.
CHAT_API_URL = "https://api.groq.com/openai/v1/chat/completions"
CHAT_MODELO = "openai/gpt-oss-120b"          # o maior: erra menos (o 20b inventava fraquezas)
CHAT_MODELO_RESERVA = "openai/gpt-oss-20b"   # usado se o primeiro sair do ar
CHAT_TEMPERATURA = 0.2      # baixa = respostas mais "certinhas", menos criativas
# Nome da chave nos Secrets do Streamlit (ou variável de ambiente). NUNCA colocar a chave no código.
CHAT_NOME_DA_CHAVE = "GROQ_API_KEY"
# Economia de tokens: o plano grátis da Groq tem 8 mil tokens por MINUTO e 200 mil por DIA
# (console.groq.com/docs/rate-limits). Conta tudo: prompt, histórico, ferramentas e resposta.
CHAT_MAX_MENSAGENS = 6      # quantas mensagens anteriores o agente "lembra"
CHAT_MAX_CARACTERES_ANTIGOS = 400  # respostas antigas do agente vão cortadas neste tamanho
CHAT_MAX_TOKENS = 700       # tamanho máximo da resposta (o modelo também "pensa" dentro disso)
CHAT_ESPERA_MAXIMA = 12    # limite por minuto com espera até isso (s): o chat espera sozinho
CHAT_MAX_FERRAMENTAS = 3    # quantas rodadas de ferramentas o agente pode usar por pergunta

# ---------------------------------------------------------------------------
# Pastas do projeto
# ---------------------------------------------------------------------------

ROOT_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT_DIR / "data"
RAW_DATA_DIR = DATA_DIR / "raw"              # dados baixados, sem tratamento
PROCESSED_DATA_DIR = DATA_DIR / "processed"  # dados limpos, usados pelo app

# Arquivos tratados (cache em JSON) que o site lê. Ficam no repositório,
# então o site nunca precisa baixar nada ao vivo.
LEGAIS_FILE = PROCESSED_DATA_DIR / "legais.json"     # ids legais na regulamentação
POKEMON_FILE = PROCESSED_DATA_DIR / "pokemon.json"   # tipos e status base (PokéAPI)
USO_FILE = PROCESSED_DATA_DIR / "uso.json"           # estatísticas de uso (Smogon)
GOLPES_FILE = PROCESSED_DATA_DIR / "golpes.json"     # tipo, categoria e poder dos golpes
MOVEPOOL_FILE = PROCESSED_DATA_DIR / "movepool.json" # golpes que cada Pokémon aprende
ITENS_FILE = PROCESSED_DATA_DIR / "itens.json"       # itens legais e Pedras Mega
HABILIDADES_FILE = PROCESSED_DATA_DIR / "habilidades.json"  # nome bonito das habilidades
MODELO_FILE = PROCESSED_DATA_DIR / "modelo_nota.json"  # modelo de ML da nota do time (src/modelo_nota.py)
REPLAYS_FILE = PROCESSED_DATA_DIR / "replays.json"    # batalhas reais (src/replays.py), treino do modelo
REPLAYS_ATUAIS_FILE = PROCESSED_DATA_DIR / "replays_atuais.json"  # replays da regulamentação atual (src/uso_replays.py)
USO_SMOGON_FILE = PROCESSED_DATA_DIR / "uso_smogon.json"  # cópia do uso do Smogon, guardada pelo src/uso_replays.py
# As imagens ficam em static/: o Streamlit serve essa pasta no endereço app/static/
# (enableStaticServing em .streamlit/config.toml), e o navegador busca cada imagem por lá.
SPRITES_DIR = ROOT_DIR / "static" / "sprites"  # imagem de cada Pokémon ({id}.png)
SPRITES_URL = "app/static/sprites"
ITEM_SPRITES_DIR = SPRITES_DIR / "itens"     # ícone de cada item ({id}.png)
