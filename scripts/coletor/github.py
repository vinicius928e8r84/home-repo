import json
import subprocess
from datetime import UTC, datetime, time, timedelta

TETO_DA_BUSCA = 1000
POR_PAGINA = 100
MENOR_PERIODO = timedelta(minutes=1)
FORMATO = "%Y-%m-%dT%H:%M:%SZ"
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


def _buscar(consulta, inicio, fim, chamar):
    itens = {}
    pagina = 1
    periodo = f"{inicio:{FORMATO}}..{fim:{FORMATO}}"
    while True:
        campos = ("-f", f"q={consulta}:{periodo}", "-f", "sort=created", "-f", "order=asc")
        resposta = chamar("api", "-X", "GET", "search/issues", *campos, "-F", f"per_page={POR_PAGINA}", "-F", f"page={pagina}")
        if resposta["total_count"] > TETO_DA_BUSCA:
            if fim - inicio <= MENOR_PERIODO:
                qual = periodo.replace("..", " e ")
                raise RuntimeError(f"mais de {TETO_DA_BUSCA} resultados do GitHub entre {qual}, e não dá para dividir mais")
            meio = (inicio + (fim - inicio) / 2).replace(microsecond=0)
            return _buscar(consulta, inicio, meio, chamar) | _buscar(consulta, meio, fim, chamar)
        if resposta.get("incomplete_results"):
            raise RuntimeError("a busca do GitHub veio incompleta: use um --desde mais recente")
        antes = len(itens)
        itens.update((item["html_url"], item) for item in resposta["items"])
        if len(itens) >= resposta["total_count"]:
            return itens
        if len(itens) == antes:
            raise RuntimeError("a busca do GitHub veio incompleta: rode de novo")
        pagina += 1


def coletar(desde, chamar=gh, agora=None):
    inicio = datetime.combine(desde, time(), UTC)
    fim = max(inicio, agora or datetime.now(UTC))
    dono = chamar("api", "user")["login"]
    repositorios = chamar("repo", "list", dono, "-L", "1000", "--json", "name,visibility")
    publicos = {repo["name"] for repo in repositorios if repo["visibility"] == "PUBLIC"}
    for tipo, especie, campo in BUSCAS:
        for item in _buscar(f"user:{dono} {especie} {campo}", inicio, fim, chamar).values():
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
