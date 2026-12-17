from scripts.video.conferir.base import LIMITES, mmss
from scripts.video.montar.legenda_largura import largura, largura_livre


def margens_dos_estilos(caminho):
    colunas, saida = [], {}
    for linha in caminho.read_text(encoding="utf-8").splitlines():
        if linha.startswith("Format:") and "Fontname" in linha:
            colunas = [c.strip() for c in linha[7:].split(",")]
        elif linha.startswith("Style:") and colunas:
            estilo = dict(zip(colunas, (c.strip() for c in linha[6:].split(","))))
            saida[estilo["Name"]] = (int(estilo["MarginL"]), int(estilo["MarginR"]))
    return saida


def _livre(pd, margens, estilo):
    do_estilo = pd.quadro.largura - sum(margens[estilo]) if estilo in margens else largura_livre(pd)
    return min(do_estilo, LIMITES["fala"]["legenda_largura_px"])


def forma_dos_blocos(blocos, margens, pd):
    lim, achados = LIMITES["fala"], []
    for b in blocos:
        linhas = b["puro"].split("\\N")
        quando, livre = mmss(b["ini"]), _livre(pd, margens, b["estilo"])
        if len(linhas) > lim["legenda_linhas"]:
            achados.append(f"bloco de {quando}: {len(linhas)} linhas, o pedido é {lim['legenda_linhas']}: “{' / '.join(linhas)}”")
        achados += [f"bloco de {quando}: linha de {largura(ln, pd.legenda):.0f} px e a largura livre é {livre} px: “{ln}”" for ln in linhas if largura(ln, pd.legenda) > livre]
    return achados


def tempo_dos_blocos(blocos):
    lim, achados = LIMITES["fala"], []
    tol = lim["legenda_arredondamento_s"]
    for b, prox in zip(blocos, blocos[1:] + [None]):
        dur = b["fim"] - b["ini"]
        pausa = None if prox is None else prox["ini"] - b["fim"]
        if dur < lim["legenda_piso_sem_pausa_s"] - tol:
            achados.append(f"bloco de {mmss(b['ini'])}: {dur:.2f} s na tela, abaixo do piso de {lim['legenda_piso_sem_pausa_s']} s: “{b['puro']}”")
        elif dur < lim["legenda_bloco_minimo_s"] - tol and pausa is not None and pausa > tol:
            achados.append(f"bloco de {mmss(b['ini'])}: {dur:.2f} s na tela com pausa depois, devia ir a {lim['legenda_bloco_minimo_s']} s: “{b['puro']}”")
    return achados
