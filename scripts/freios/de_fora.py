import json

from scripts.freios.contexto import PASTA, RAIZ_PADRAO, Configuracao, carregar_json

DONO_DA_FABRICA = "itsfromvinicius/home-repo"
NOMES_DA_FABRICA = (DONO_DA_FABRICA, "vinicius928e8r84/home-repo")
LISTA = RAIZ_PADRAO / "scripts/fabrica/lista.json"
VARIAVEL_DOS_GLOBAIS = "FREIOS_ESLINT_GLOBAIS"


def ler_lista():
    return json.loads(LISTA.read_text(encoding="utf-8"))


def excecoes_do_repo(slug, lista):
    if slug in NOMES_DA_FABRICA:
        return carregar_json("excecoes.json")
    do_repo = lista["repos"].get(slug, {}).get("excecoes", {})
    para_todos = lista["para_todos"]
    return {nome: para_todos.get(nome, []) + do_repo.get(nome, []) for nome in {*para_todos, *do_repo}}


def ferramenta_de_fora(ferramenta, excecoes, globais=()):
    globs = [item["glob"] for item in excecoes.get(ferramenta["nome"], [])]
    if ferramenta["nome"] == "eslint":
        comando = [str(PASTA / "node_modules/.bin/eslint"), "--no-error-on-unmatched-pattern", "--config",
                   str(PASTA / "eslint.de_fora.mjs"), *(parte for g in globs for parte in ("--ignore-pattern", g))]
        return {**ferramenta, "comando": comando, "quando_existe": [str(PASTA / "eslint.de_fora.mjs")],
                "instalado_em": str(PASTA / "node_modules"), "alvo_tudo": ["."],
                "ambiente": {VARIAVEL_DOS_GLOBAIS: json.dumps(list(globais))}}
    comando = [str(PASTA / "ruff.regras.toml") if parte.endswith("ruff.toml") else parte for parte in ferramenta["comando"]]
    comando += ["--config", f"extend-exclude={json.dumps(globs)}"]
    return {**ferramenta, "comando": comando, "quando_existe": [str(PASTA / "ruff.regras.toml")]}


def configuracao_de_fora(slug, base, modo):
    limites = carregar_json("limites.json")
    lista = ler_lista()
    excecoes = excecoes_do_repo(slug, lista)
    do_repo = lista["repos"].get(slug, {})
    limites["so_erro_novo"] = do_repo.get("so_erro_novo", False)
    globais = do_repo.get("globais_do_eslint", [])
    limites["ferramentas"] = [ferramenta_de_fora(f, excecoes, globais) for f in limites["ferramentas"]]
    return Configuracao(limites, excecoes, base, modo)
