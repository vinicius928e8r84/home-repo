import subprocess
import sys
import time

from scripts.freios.contexto import Achado, carregar_json
from scripts.freios.testes import ambiente_sem_git

ID = "rapidos"
TITULO = "Os testes rápidos do pre-push passam e cabem no orçamento de tempo"
CONSERTO = (
    "Conserte o teste que falha. Se a lista passou do orçamento, tire de scripts/freios/rapidos.json "
    "(no_pre_push: false) o módulo mais lento; o resto da suíte roda só no CI."
)
LINHAS_DA_SAIDA = 30
TETO_REAL_S = 5.0
FATOR = 2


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


def tempos_da_saida(texto):
    tempos = {}
    for linha in texto.splitlines():
        partes = linha.split()
        if len(partes) == 3 and partes[0] == "TEMPO":
            tempos[partes[1]] = float(partes[2])
    return tempos


def avisar_do_tempo(ctx, medidas, real, tempos):
    gravado = sum(segundos(medidas, n) for n in escolhidos(medidas))
    sys.stdout.write(f"  rapidos: {len(escolhidos(medidas))} módulos em {real:.1f} s (gravado {gravado:.1f} s, teto {TETO_REAL_S:.0f} s)\n")
    if real <= TETO_REAL_S and real <= FATOR * gravado:
        return
    lentos = sorted(tempos, key=lambda n: tempos[n] - segundos(medidas, n), reverse=True)[:3]
    nomes = ", ".join(f"{n} ({tempos[n]:.2f} s, gravado {segundos(medidas, n)} s)" for n in lentos if n in medidas["modulos"])
    ctx.avisos.append(f"rapidos: levou {real:.1f} s (teto {TETO_REAL_S:.0f} s, gravado {gravado:.1f} s); mais acima do gravado: {nomes}")


def verificar(ctx):
    medidas = carregar_json("rapidos.json")
    problemas = estouros(medidas)
    if problemas:
        return [Achado(ID, "scripts/freios/rapidos.json", p) for p in problemas]
    inicio = time.perf_counter()
    resposta = subprocess.run(
        [sys.executable, "-m", "scripts.freios.rapidos_tempos", *escolhidos(medidas)],
        cwd=ctx.raiz, env=ambiente_sem_git(), capture_output=True, check=False,
    )
    avisar_do_tempo(ctx, medidas, time.perf_counter() - inicio, tempos_da_saida(resposta.stdout.decode("utf-8", errors="replace")))
    if resposta.returncode == 0:
        return []
    saida = resposta.stderr.decode("utf-8", errors="replace").strip().splitlines()
    return [Achado(ID, "", "\n".join(saida[-LINHAS_DA_SAIDA:]))]
