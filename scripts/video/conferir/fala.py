import difflib
import re
from functools import lru_cache
from itertools import accumulate

from scripts.video.conferir.base import LIMITES, mmss
from scripts.video.conferir.cortes import trechos_no_video
from scripts.video.conferir.uma_linha import forma_dos_blocos, margens_dos_estilos, tempo_dos_blocos
from scripts.video.montar import frases_prontas
from scripts.video.montar.frases import frases_do_roteiro, regra_frases
from scripts.video.montar.legenda import blocos as blocos_do_plano
from scripts.video.montar.texto import conteudo

TAG = re.compile(r"\{[^}]*\}")
DESTAQUE = re.compile(r"\{\\1c&H0038CCFA&\}(.*?)\{\\1c&H00FFFFFF&\}")


def tokens(texto):
    return re.findall(r"[a-z0-9']+", texto.lower().replace("’", "'"))


@lru_cache(maxsize=None)
def parecida(a, b):
    return a == b or difflib.SequenceMatcher(None, a, b).ratio() >= LIMITES["fala"]["parecida_minima"]


def melhor_trecho(alvo, fluxo, janela):
    acertos = [[any(parecida(t, o) for o in rs) for rs in fluxo] for t in alvo]
    somas = [[0, *accumulate(int(x) for x in linha)] for linha in acertos]
    melhor = (0.0, 0)
    for i in range(max(1, len(fluxo) - janela + 1)):
        cob = sum(1 for s in somas if s[min(i + janela, len(fluxo))] - s[i] > 0) / len(alvo)
        if cob > melhor[0]:
            melhor = (cob, i)
    return melhor


def janelas_cruas(P):
    por = {}
    for tr in trechos_no_video(P):
        a, z = por.get(tr["cena"], (tr["t0"], tr["t1"]))
        por[tr["cena"]] = (min(a, tr["t0"]), max(z, tr["t1"]))
    return por


def janelas_das_cenas(P):
    folga = LIMITES["fala"]["janela_cena_folga_s"]
    por = (frases_prontas.ler(P) or {}).get("janelas") or janelas_cruas(P)
    return {cena: (a - folga, z + folga) for cena, (a, z) in por.items()}


def sumidas_do_video(c, ouvido):
    P = c.parte
    janelas = janelas_das_cenas(P)
    minimo = float(P.cfg.get("cobertura_minima", P.pd.regras.cobertura_minima))
    achados, total = [], 0
    for cena, _, fr in frases_do_roteiro(P):
        alvo = list(dict.fromkeys(conteudo(fr)))
        if not alvo:
            continue
        total += 1
        a, z = janelas.get(cena, (0.0, -1.0))
        pal = [p for p in ouvido["palavras"] if a <= p["inicio"] <= z]
        jan = max(LIMITES["fala"]["janela_minima"], int(LIMITES["fala"]["janela_por_palavra"] * len(fr.split())))
        cob, i = melhor_trecho(alvo, [conteudo(p["palavra"]) for p in pal], jan) if pal else (0.0, 0)
        if cob < minimo:
            onde = mmss(pal[i]["inicio"]) if cob >= 0.5 else "—"
            achados.append((f"cena {cena}, “{fr}”", cob, f"só {cob:.0%} das palavras-chave ouvidas na cena dela no vídeo ({mmss(a)} a {mmss(z)}; melhor trecho perto de {onde})"))
    return achados, total, minimo


def avisadas_pelo_montar(P):
    avisos = (frases_prontas.ler(P) or {}).get("avisos")
    return {a.split(": no corte")[0]: int(re.search(r"no corte só (\d+)%", a).group(1)) / 100 for a in (regra_frases(P)[1] if avisos is None else avisos)}


def conferir_frases(c, ouvido):
    achados, total, minimo = sumidas_do_video(c, ouvido)
    avisadas, folga = avisadas_pelo_montar(c.parte), LIMITES["fala"]["sem_gravar_folga"]
    sumidas, sem_gravar = [], []
    for quem, cob, texto in achados:
        if quem in avisadas and cob >= avisadas[quem] - folga:
            sem_gravar.append(f"{quem}: {texto}; o montar já avisou que as gravações não têm a frase inteira")
        else:
            sumidas.append(f"{quem}: {texto}")
    f = ouvido.get("fonte")
    onde = f"achadas nas palavras das gravações pela lista de cortes: {f['casaram']} peças casaram com o som do vídeo, {f['whisper']} foram ao Whisper ({f['sem_medida']} sem medida)" if f else "achadas na transcrição dele"
    c.rel.aviso("regras", "2 nenhuma frase do roteiro some do vídeo", sumidas, f"as {total - len(sem_gravar)} frases com gravação estão no som do vídeo (mínimo {minimo:.0%} das palavras-chave, {onde})")
    c.rel.aviso("regras", "2 frase do roteiro que nunca foi gravada inteira", sem_gravar, "nenhuma frase do roteiro ficou sem gravação inteira")


def repetidos(ouvido):
    n, pal = LIMITES["fala"]["repeticao_palavras"], ouvido["palavras"]
    ws = [re.sub(r"[^\w']", "", p["palavra"].lower()) for p in pal]
    vistos, achados, i = {}, [], 0
    while i <= len(ws) - n:
        chave = tuple(ws[i:i + n])
        if "" not in chave and chave in vistos and i - vistos[chave] >= n:
            achados.append(f"“{' '.join(chave)}” dito em {mmss(pal[vistos[chave]]['inicio'])} e de novo em {mmss(pal[i]['inicio'])}")
            i += n
            continue
        vistos.setdefault(chave, i)
        i += 1
    return achados


def conferir_denso(c, ouvido):
    c.rel.trava("estilo", "7 sem trecho repetido na fala", repetidos(ouvido), "nenhuma sequência de 7 palavras dita duas vezes")
    ditas, ficaram = ouvido["ditas"], len(ouvido["palavras"])
    c.rel.trava("regras", "nenhum anúncio de tomada sobrou", [f"{ditas - ficaram} palavra(s) de anúncio de tomada na fala"] if ditas != ficaram else [], "nenhum “take N” dito no vídeo")


def blocos_da_legenda(caminho):
    saida = []
    for linha in caminho.read_text(encoding="utf-8").splitlines():
        if not linha.startswith("Dialogue:"):
            continue
        p = linha.split(",", 9)
        h, m, s = p[1].split(":")
        h2, m2, s2 = p[2].split(":")
        novo = {"ini": int(h) * 3600 + int(m) * 60 + float(s), "fim": int(h2) * 3600 + int(m2) * 60 + float(s2), "estilo": p[3], "texto": p[9], "puro": TAG.sub("", p[9])}
        ant = saida[-1] if saida else None
        if ant and ant["estilo"].startswith("Fala") and ant["estilo"] == novo["estilo"]:
            if ant["puro"] == novo["puro"] and abs(ant["fim"] - novo["ini"]) < 0.011:
                ant["fim"] = novo["fim"]
                continue
            if abs(ant["fim"] - novo["fim"]) < 0.011 and novo["ini"] >= ant["ini"]:
                ant["puro"] = f"{ant['puro']} {novo['puro']}"
                ant["texto"] = f"{ant['texto']} {novo['texto']}"
                continue
        saida.append(novo)
    return saida


def cor_forte_do_modo(parte):
    lg = getattr(getattr(parte, "pd", None), "legenda", None)
    return lg.cor_forte if lg is not None and getattr(lg, "modo", "") == "palavra" else None


def _marcados(texto, cor_forte=None):
    if not cor_forte:
        return {t for d in DESTAQUE.findall(texto) for t in tokens(d)}
    padrao = re.compile(r"\\1c" + re.escape(cor_forte) + r"&[^}]*\}([^\{]+)", re.I)
    return {t for d in padrao.findall(texto) for t in tokens(d)}


def falas_e_destaques(caminho, cor_forte=None):
    blocos = sorted((b for b in blocos_da_legenda(caminho) if b["estilo"].startswith("Fala")), key=lambda b: b["ini"])
    destaque = []
    for b in blocos:
        puro = b["puro"]
        marcados = _marcados(b["texto"], cor_forte)
        sem = [t for t in tokens(puro) if re.search(r"\d", t) and t not in marcados]
        destaque += [f"bloco de {mmss(b['ini'])}: o número “{t}” sem destaque" for t in sem]
    return blocos, destaque


def conferir_legenda(c, caminho):
    lim = LIMITES["fala"]
    pd = c.parte.pd
    blocos, destaque = falas_e_destaques(caminho, cor_forte_do_modo(c.parte))
    forma = forma_dos_blocos(blocos, margens_dos_estilos(caminho), pd)
    c.rel.trava("estilo", "5 legenda em uma linha só, dentro da largura livre", forma, f"{len(blocos)} blocos, todos em uma linha e dentro da largura livre")
    c.rel.trava("estilo", "5 legenda com 1,1 s na tela, ou 0,8 s sem pausa depois", tempo_dos_blocos(blocos), f"{len(blocos)} blocos, nenhum abaixo de {lim['legenda_piso_sem_pausa_s']} s e nenhum abaixo de {lim['legenda_bloco_minimo_s']} s com pausa depois")
    c.rel.trava("estilo", "5 número em destaque na legenda", destaque, "todo número tem a cor de destaque")
    return blocos


def legenda_do_plano(c, blocos):
    pedidos = blocos_do_plano(c.parte)
    achados = []
    if len(pedidos) != len(blocos):
        achados.append(f"o plano pede {len(pedidos)} blocos de legenda e o arquivo tem {len(blocos)}")
    for pedido, feito in zip(pedidos, blocos):
        quer, tem = tokens(pedido["puro"].replace(" / ", " ")), tokens(TAG.sub("", feito["texto"]).replace("\\N", " "))
        if quer != tem or abs(pedido["ini"] - feito["ini"]) > LIMITES["fala"]["legenda_tempo_s"]:
            achados.append(f"bloco de {mmss(feito['ini'])}: a legenda diz “{' '.join(tem)}” e o plano pede “{' '.join(quer)}” em {mmss(pedido['ini'])}")
    c.rel.trava("estilo", "legenda igual ao texto que o plano pede, bloco a bloco", achados, f"{len(blocos)} blocos, o texto e o tempo de cada um iguais aos do plano")


def destaque_do_mapa(c, ouvido, blocos, mapa):
    cor = cor_forte_do_modo(getattr(c, "parte", None))
    falta = []
    for fr in ouvido["frases"]:
        entrada = next((e for e in mapa if e.get("frase") == fr["frase"]), None)
        if not entrada or not entrada.get("forte"):
            continue
        marcados = {t for b in blocos if b["ini"] < fr["fim"] and b["fim"] > fr["inicio"] for t in _marcados(b["texto"], cor)}
        falta += [f"“{fr['frase']}”: a palavra forte “{f}” sem destaque na legenda" for f in entrada["forte"] if not set(tokens(f)) & marcados]
    return falta
