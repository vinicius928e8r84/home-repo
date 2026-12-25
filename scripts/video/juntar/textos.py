import re

LINHA_DE_CORTE = re.compile(r"\| \d+ \|")
DO_CABECALHO = re.compile(r"(\d+) trechos de .*?, (\d+:\d+\.\d+)")
ENTRA_EM = 4
FOLGA_S = 0.1


def segundos(texto):
    total = 0.0
    for pedaco in texto.split(":"):
        total = total * 60 + float(pedaco)
    return total


def conferir_cortes(nome, texto, duracao):
    def recusar(porque):
        raise ValueError(f"a lista de cortes de {nome} {porque}; rode `montar partes/{nome}.json lista` de novo")

    linhas, dito = [linha.split(" | ") for linha in texto.splitlines() if LINHA_DE_CORTE.match(linha)], DO_CABECALHO.search(texto)
    if not linhas or not dito:
        recusar("esta vazia ou sem o total de trechos no cabecalho")
    if [colunas[0] for colunas in linhas] != [f"| {n}" for n in range(1, int(dito.group(1)) + 1)]:
        recusar(f"tem {len(linhas)} trechos e o cabecalho diz {dito.group(1)}, ou estao fora de ordem")
    if abs(segundos(dito.group(2)) - duracao) > FOLGA_S:
        recusar(f"e de um video de {dito.group(2)}, e este tem {duracao:.2f} s")
    try:
        entradas = [segundos(colunas[ENTRA_EM]) for colunas in linhas]
    except (IndexError, ValueError):
        recusar("tem uma linha cortada ou sem a hora em que o trecho entra")
    if entradas != sorted(entradas) or entradas[-1] >= duracao:
        recusar("tem trecho fora do tempo do video")


def hora(t):
    c = round(t * 100)
    return f"{c // 360000}:{c // 6000 % 60:02d}:{c // 100 % 60:02d}.{c % 100:02d}"


def legendas(textos, comecos):
    saida = []
    for i, (texto, comeco) in enumerate(zip(textos, comecos)):
        for linha in texto.splitlines():
            if linha.startswith(("Dialogue:", "Comment:")):
                antes, de, ate, resto = linha.split(",", 3)
                saida.append(",".join([antes, hora(segundos(de) + comeco), hora(segundos(ate) + comeco), resto]))
            elif i == 0:
                saida.append(linha)
    return "\n".join(saida) + "\n"


def corte_adiado(linha, numero, comeco):
    colunas = linha.split(" | ")
    t = segundos(colunas[ENTRA_EM]) + comeco
    colunas[0], colunas[ENTRA_EM] = f"| {numero}", f"{int(t // 60):02d}:{t % 60:05.2f}"
    return " | ".join(colunas)


def lista_de_cortes(nome, partes, textos, comecos):
    cabeca = [linha for linha in textos[0].splitlines() if linha.startswith("|") and not LINHA_DE_CORTE.match(linha)]
    cortes = [(linha, comeco) for texto, comeco in zip(textos, comecos) for linha in texto.splitlines() if LINHA_DE_CORTE.match(linha)]
    linhas = [corte_adiado(linha, n, comeco) for n, (linha, comeco) in enumerate(cortes, 1)]
    return "\n".join([f"# {nome}: lista de cortes, juntada de {', '.join(partes)}", "", *cabeca, *linhas]) + "\n"
