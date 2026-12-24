import re

LINHA_DE_CORTE = re.compile(r"\| \d+ \|")
ENTRA_EM = 4


def segundos(texto):
    total = 0.0
    for pedaco in texto.split(":"):
        total = total * 60 + float(pedaco)
    return total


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
