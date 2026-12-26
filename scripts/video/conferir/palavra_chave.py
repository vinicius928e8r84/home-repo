from scripts.video.montar.chave_do_mapa import falta_de_fonte, rotulos

NOME = "legenda com palavra-chave do mapa na cor de destaque"


def hexa(cor_ass):
    bgr = cor_ass[-6:]
    return "#" + bgr[4:] + bgr[2:4] + bgr[:2]


def com_a_cor(texto, cor_ass):
    marca = ("\\1c" + cor_ass + "&").upper()
    return sum(linha.upper().count(marca) for linha in texto.splitlines() if linha.startswith("Dialogue:"))


def conferir_palavra_chave(c, caminho):
    lg = c.parte.pd.legenda
    if lg.destaque != "rotulos":
        return c.rel.trava("estilo", NOME, [], f"o padrão não pede palavra-chave do mapa (destaque: {lg.destaque})")
    P = c.parte
    falta = falta_de_fonte(P)
    if falta:
        return c.rel.trava("estilo", NOME, [falta], "")
    if not any(rotulos(P, cena) for cena in P.cenas):
        return c.rel.trava("estilo", NOME, [], "a parte não tem rótulos de mapa, então não há palavra-chave a destacar")
    n = com_a_cor(caminho.read_text(encoding="utf-8"), lg.cor_forte)
    falta = [f"o padrão pede a palavra-chave do rótulo do mapa em {hexa(lg.cor_forte)}, e {caminho.name} não tem nenhuma palavra nessa cor"] if not n else []
    c.rel.trava("estilo", NOME, falta, f"{n} palavras-chave do mapa em {hexa(lg.cor_forte)} na legenda")
