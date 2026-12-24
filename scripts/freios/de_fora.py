import json

from scripts.freios.contexto import PASTA, RAIZ_PADRAO, Configuracao, carregar_json

DONO_DA_FABRICA = "vinicius928e8r84/home-repo"
LISTA = RAIZ_PADRAO / "scripts/fabrica/lista.json"


def ler_lista():
    return json.loads(LISTA.read_text(encoding="utf-8"))


def excecoes_do_repo(slug, lista):
    if slug == DONO_DA_FABRICA:
        return carregar_json("excecoes.json")
    do_repo = lista["repos"].get(slug, {}).get("excecoes", {})
    para_todos = lista["para_todos"]
    return {nome: para_todos.get(nome, []) + do_repo.get(nome, []) for nome in {*para_todos, *do_repo}}


def ferramenta_de_fora(ferramenta):
    if ferramenta["nome"] == "eslint":
        comando = [str(PASTA / "node_modules/.bin/eslint"), "--no-error-on-unmatched-pattern", "--config",
                   str(PASTA / "eslint.config.mjs")]
        return {**ferramenta, "comando": comando, "quando_existe": [str(PASTA / "eslint.config.mjs")],
                "instalado_em": str(PASTA / "node_modules"), "alvo_tudo": ["."]}
    comando = [str(PASTA / "ruff.toml") if parte.endswith("ruff.toml") else parte for parte in ferramenta["comando"]]
    return {**ferramenta, "comando": comando, "quando_existe": [str(PASTA / "ruff.toml")]}


def configuracao_de_fora(slug, base, modo):
    limites = carregar_json("limites.json")
    limites["ferramentas"] = [ferramenta_de_fora(f) for f in limites["ferramentas"]]
    return Configuracao(limites, excecoes_do_repo(slug, ler_lista()), base, modo)
