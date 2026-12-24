import json
import subprocess

TETO_DA_BUSCA = 1000
POR_PAGINA = 100
BUSCAS = (
    ("pr_mesclada", "is:pr", "merged"),
    ("issue_aberta", "is:issue", "created"),
    ("issue_fechada", "is:issue", "closed"),
)


def gh(*argumentos):
    saida = subprocess.run(["gh", *argumentos], capture_output=True, text=True, timeout=120, check=False)
    if saida.returncode:
        raise RuntimeError(f"gh {argumentos[0]} saiu com código {saida.returncode}")
    return json.loads(saida.stdout)


def _buscar(consulta, chamar):
    itens = {}
    pagina = 1
    while True:
        campos = ("-f", f"q={consulta}", "-f", "sort=created", "-f", "order=asc")
        resposta = chamar("api", "-X", "GET", "search/issues", *campos, "-F", f"per_page={POR_PAGINA}", "-F", f"page={pagina}")
        if resposta["total_count"] > TETO_DA_BUSCA or resposta.get("incomplete_results"):
            raise RuntimeError("a busca do GitHub veio incompleta: use um --desde mais recente")
        antes = len(itens)
        itens.update((item["html_url"], item) for item in resposta["items"])
        if len(itens) >= resposta["total_count"]:
            return list(itens.values())
        if len(itens) == antes:
            raise RuntimeError("a busca do GitHub veio incompleta: rode de novo")
        pagina += 1


def coletar(desde, chamar=gh):
    dono = chamar("api", "user")["login"]
    repositorios = chamar("repo", "list", dono, "-L", "1000", "--json", "name,visibility")
    publicos = {repo["name"] for repo in repositorios if repo["visibility"] == "PUBLIC"}
    for tipo, especie, campo in BUSCAS:
        for item in _buscar(f"user:{dono} {especie} {campo}:>={desde:%Y-%m-%d}", chamar):
            repo = item["repository_url"].rsplit("/", 1)[-1]
            data = item["created_at"] if campo == "created" else item["closed_at"]
            yield {
                "id": f"github:{tipo}:{item['html_url']}:{data}",
                "fonte": "github",
                "data": data,
                "tipo": tipo,
                "texto": item["title"],
                "link": item["html_url"],
                "repo": repo,
                "publico": repo in publicos,
            }
