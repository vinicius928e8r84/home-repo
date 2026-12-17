from scripts.video import regras, sujeira
from scripts.video.conferir.base import mmss
from scripts.video.conferir.cortes import trechos_no_video

GRUPO = "fala"
TRAVA = "take-limpo"
NOME = "take limpo: nenhuma palavra ouvida fora do texto, repetida ou faltando em um trecho, salvo exceção do dono"
CHAVE = "excecoes_do_take"


def experimental():
    return regras.experimental(TRAVA)


def excecoes_da_parte(P):
    saida = {}
    for e in P.cfg.get(CHAVE) or ():
        if e.get("aprovada_por") == "dono" and e.get("em") and e.get("trecho") and e.get("texto"):
            saida.setdefault(int(e["trecho"]), set()).add(" ".join(sujeira.palavras_do_texto(e["texto"])))
    return saida


def liberado(achado, num, excecoes):
    return " ".join(sujeira.palavras_do_texto(achado["texto"])) in excecoes.get(num, ())


def do_trecho(ouvido, tr):
    ws = [p for p in ouvido["palavras"] if tr["t0"] <= (p["inicio"] + p["fim"]) / 2 < tr["t1"]]
    return sujeira.achar(sujeira.do_ouvido(ws), tr["texto"])


def descrever(num, texto, a):
    quando = mmss(a["s"]) if a["s"] == a["e"] else f"{mmss(a['s'])} a {mmss(a['e'])}"
    return f"trecho {num} ({texto[:40]!r}): {a['tipo']} “{a['texto']}” em {quando} do vídeo"


def sujeiras_do_video(P, ouvido):
    excecoes, saida = excecoes_da_parte(P), []
    for tr in trechos_no_video(P):
        if not tr["texto"].strip():
            continue
        saida += [descrever(tr["num"], tr["texto"], a) for a in sujeira.duros(do_trecho(ouvido, tr)) if not liberado(a, tr["num"], excecoes)]
    return saida


def conferir_take_limpo(c, ouvido):
    if c.parte is None:
        c.rel.sem_medida(GRUPO, NOME, "sem a parte (--parte) não sei o texto de cada trecho")
        return
    registrar = c.rel.trava_experimental if experimental() else c.rel.trava
    registrar(GRUPO, NOME, sujeiras_do_video(c.parte, ouvido), "toda palavra ouvida em cada trecho está no texto, uma vez só")


def etapa_do_video(c, ouvido):
    if c.parte is not None and c.quer(GRUPO):
        conferir_take_limpo(c, ouvido)
