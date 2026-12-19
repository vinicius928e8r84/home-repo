import subprocess
import sys

from scripts.freios.contexto import Achado, carregar_json
from scripts.freios.testes import ambiente_sem_git

ID = "rapidos"
TITULO = "Os testes rápidos do pre-push passam e cabem no orçamento de tempo"
CONSERTO = (
    "Conserte o teste que falha. Se a lista passou do orçamento, tire de scripts/freios/rapidos.json "
    "(no_pre_push: false) o módulo mais lento; o resto da suíte roda só no CI."
)
LINHAS_DA_SAIDA = 30


def segundos(medidas, nome):
    item = medidas["modulos"][nome]
    return item["s"] if isinstance(item, dict) else item


def escolhidos(medidas):
    return sorted(nome for nome, item in medidas["modulos"].items() if isinstance(item, dict) and item["no_pre_push"])


def estouros(medidas):
    nomes = escolhidos(medidas)
    lentos = [n for n in nomes if segundos(medidas, n) > medidas["teto_por_modulo_s"]]
    total = sum(segundos(medidas, n) for n in nomes)
    problemas = [f"{n}: {medidas['modulos'][n]['s']} s (teto por módulo {medidas['teto_por_modulo_s']} s)" for n in lentos]
    if total > medidas["orcamento_s"]:
        ordem = sorted(nomes, key=lambda n: -segundos(medidas, n))[:5]
        mais_lentos = ", ".join(f"{n} ({medidas['modulos'][n]['s']} s)" for n in ordem)
        problemas.append(f"soma {round(total, 2)} s passa do orçamento de {medidas['orcamento_s']} s; mais lentos: {mais_lentos}")
    return problemas


def verificar(ctx):
    medidas = carregar_json("rapidos.json")
    problemas = estouros(medidas)
    if problemas:
        return [Achado(ID, "scripts/freios/rapidos.json", p) for p in problemas]
    resposta = subprocess.run(
        [sys.executable, "-m", "unittest", *escolhidos(medidas)],
        cwd=ctx.raiz, env=ambiente_sem_git(), capture_output=True, check=False,
    )
    if resposta.returncode == 0:
        return []
    saida = resposta.stderr.decode("utf-8", errors="replace").strip().splitlines()
    return [Achado(ID, "", "\n".join(saida[-LINHAS_DA_SAIDA:]))]
