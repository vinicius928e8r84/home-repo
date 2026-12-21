from scripts.video.montar.aceleracao import regra_aceleracao, texto_da_aceleracao
from scripts.video.montar.base import dizer, mmss
from scripts.video.montar.fala_final import regras_da_fala, texto_da_fala, total_da_fala
from scripts.video.montar.cauda import regra_cauda, texto_da_cauda
from scripts.video.montar import frases_prontas
from scripts.video.montar.frases import regra_frases
from scripts.video.montar.parado import regra_parado
from scripts.video.montar.pecas import regra_pecas
from scripts.video.montar.plano import emenda_solta, plano
from scripts.video.montar.ritmo import regra_ritmo, texto_do_ritmo
from scripts.video.montar.telas import regra_telas

CABECA_FOLGA = ["| # | Cena | Original | Antes da 1ª palavra | Fim da fala | Fim na lista (folga) | Fim usado (folga) | |", "|---|---|---|---|---|---|---|---|"]


def _como_continua(P, t, prox):
    if prox and prox["fonte"] == t["fonte"] and 0 <= prox["inicio"] - t["fim"] < 1.5:
        return f"a frase continua na mesma gravação {prox['inicio'] - t['fim']:.2f} s depois (a lista tira uma pausa do meio da frase)"
    if prox and prox["fonte"] == t["fonte"]:
        return f"a frase continua com outra tentativa da mesma gravação, em {mmss(prox['inicio'])}"
    return "a frase continua com outra gravação"


def _quem(P, t):
    return f"trecho {t['i'] + 1} (cena {t['cena']}, `{P.fontes[t['fonte']].video.name}` {mmss(t['inicio'])} – {mmss(t['fim'])}, “…{t['texto'].strip()[-42:]}”)"


def _comeco_curto(P, t, m, pri):
    pre, pedido = pri.get("pre"), P.pd.ritmo.pre
    if pre is None:
        return "borda da lista (emenda)", None
    if pre >= pedido - 0.005:
        return f"{pre:.2f} s", None
    colado = m["som_antes"] >= m["ini_som"] - 0.015
    como = ("a fala anterior vem colada, sem pausa: o corte fica na borda da lista" if colado else
            f"a gravação só tem {m['ini_som'] - m['som_antes']:.2f} s de silêncio ali (o som anterior acaba em {mmss(m['som_antes'])})")
    return f"**{pre:.2f} s**", f"{_quem(P, t)}: {pre:.2f} s antes da primeira palavra, em vez de {pedido:.2f} s; {como}"


def _recorte(P, t, m, medidas):
    _, fu, _, ult = medidas
    g = ult.get("tom", m["fim_som"]) - m["fim_som"]
    return "recorte por dentro", {"recorte": f"{_quem(P, t)}: sai “{t['recorte']}”, que vinha colado no fim da fala (a fala que fica acaba em {mmss(m['fim_som'])}); "
                                             f"ficam {g:.2f} s da gravação e o resto da folga, até {fu:.2f} s, é tom de sala do próprio original"}


def _avaliar_folga(P, t, m, medidas):
    fl, fu, usado, ult = medidas
    folga = P.pd.ritmo.folga
    quem = _quem(P, t)
    if t["recorte"] and fu >= folga - 0.005 and not (t["emenda"] == "," and not emenda_solta(P, t)):
        return _recorte(P, t, m, medidas)
    if t["emenda"] == "," and not emenda_solta(P, t):
        prox = P.trechos[t["i"] + 1] if t["i"] + 1 < len(P.trechos) else None
        como = _como_continua(P, t, prox)
        return "**emenda no meio da frase**", {"viol": f"{quem}: a lista corta no meio da frase (emenda `,`), {fl:+.2f} s em relação ao fim da última palavra; {como}; não há fim de frase onde pôr a folga"}
    if m["colada"]:
        return "**fala colada**", {"viol": f"{quem}: ele continua falando sem pausa depois do fim da lista; não há silêncio onde pôr a folga"}
    pedida = folga if t.get("folga") is None else float(t["folga"])
    piso = P.pd.ritmo.folga_minima if t.get("folga") is not None or "fim_ajuste" in ult else folga
    if fu < piso - 0.005:
        return f"**só {fu:.2f} s**", {"viol": f"{quem}: só há {fu:.2f} s depois da última palavra (borda fixa)"}
    if "tom" in ult and ult["gravado"] - 0.02 < pedida - 0.005:
        g = ult["tom"] - m["fim_som"]
        return f"tom de sala (gravados {g:.2f} s)", {"sala": f"{quem}: a gravação só tem {ult['gravado']:.2f} s de silêncio depois da última palavra (a fala seguinte começa em {mmss(m['som_depois'])}); "
                                                     f"ficam {g:.2f} s da gravação e o resto da folga, até {fu:.2f} s, é tom de sala do próprio original"}
    if fl < pedida - 0.005:
        return "borda estendida", {"aviso": f"{quem}: a lista terminava {fl:.2f} s depois da última palavra; a borda foi estendida de {mmss(t['fim'])} para {mmss(usado)} (folga {fu:.2f} s), na mesma tomada"}
    return "", {}


def regra_folga(P):
    segs, _ = plano(P)
    fps = P.pd.quadro.fps
    achados = {"viol": [], "aviso": [], "sala": [], "curto": [], "recorte": [], "ajuste": [], "dono": []}
    linhas = list(CABECA_FOLGA)
    for t in P.trechos:
        m = P.medida(t)
        meus = [p for p in segs if p["k"] == t["i"]]
        usado = (meus[-1]["f0"] + meus[-1]["n"]) / fps
        fl, fu = t["fim"] - m["fim_som"], usado - m["fim_som"]
        antes, curto = _comeco_curto(P, t, m, meus[0])
        nota, achado = _avaliar_folga(P, t, m, (fl, fu, usado, meus[-1]))
        if "fim_ajuste" in meus[-1]:
            achados["ajuste"].append(f"{_quem(P, t)}: a pausa medida passaria de {meus[-1]['fim_ajuste'][0]:.2f} s (alvo {float(t['folga'] if t.get('folga') is not None else P.pd.ritmo.folga):.2f} s); o fim perdeu um quadro e ficou em {fu:.2f} s")
        if t.get("folga") is not None:
            achados["dono"].append(f"{_quem(P, t)}: folga de {float(t['folga']):.2f} s pedida na lista, mantida; pausa medida {fu:.2f} s")
        if curto:
            achados["curto"].append(curto)
        for tipo, texto in achado.items():
            achados[tipo].append(texto)
        if t["emenda"] == "," and emenda_solta(P, t) and t["i"] + 1 < len(P.trechos):
            nota = (nota + "; " if nota else "") + "emenda entre tentativas, com folga"
        linhas.append(f"| {t['i'] + 1} | {t['cena']} | `{P.fontes[t['fonte']].video.name[6:-4]}` | {antes} | {mmss(m['fim_som'])} | {mmss(t['fim'])} ({fl:+.2f}) | {mmss(usado)} ({fu:+.2f}) | {nota} |")
    return achados, linhas, len([p for p in segs if p["fim"][:1] == "f"])


def _texto_das_regras(P, achados):
    (v1, l1), (v2, a2, l2), (a3_, l3, dentro) = achados
    v3, a3, s3, c3 = (a3_[k] for k in ("viol", "aviso", "sala", "curto"))
    folga, pre = P.pd.ritmo.folga, P.pd.ritmo.pre
    minimo = P.cfg.get("cobertura_minima", P.pd.regras.cobertura_minima)
    txt = [f"# {P.cfg.get('titulo', P.nome)}: as regras do dono", "",
           f"Gerado por `python -m scripts.video montar {P.arq_curto} regras`. Violações: regra 1, {len(v1)}; regra 2, {len(v2)}; regra 3, {len(v3)}.", "",
           "## Regra 1: nunca trocar de tela se o roteiro não pede", ""]
    txt += [f"- VIOLAÇÃO: {x}" for x in v1] or ["Nenhuma violação."]
    txt += ["", *l1, "", "## Regra 2: nenhuma frase gravada do roteiro pode sumir", "",
            f"Cada frase do roteiro é procurada no corte pelas palavras de conteúdo (o dono fala do jeito dele; conta como dita com {minimo:.0%} "
            "ou mais das palavras). O que falta é procurado em todas as gravações da mesma cena.", ""]
    txt += [f"- VIOLAÇÃO (gravada e fora do corte): {x}" for x in v2] or ["Nenhuma frase gravada ficou fora do corte."]
    txt += [""] + [f"- Sem trecho igual e sem gravação igual: {x}" for x in a2]
    txt += ["", *l2, "", f"## Regra 3: nunca cortar antes do fim da frase ({folga:.2f} s depois da última palavra, {pre:.2f} s antes da primeira)", "",
            f"O começo e o fim da fala são medidos no nível do microfone, não na transcrição. Dentro das tomadas, os {dentro} cortes de pausa depois de fim de "
            f"frase também deixam {folga:.2f} s depois da última palavra e {pre:.2f} s antes da seguinte.", ""]
    txt += [f"- VIOLAÇÃO: {x}" for x in v3] or ["Nenhuma violação."]
    txt += [""] + [f"- Recorte por dentro do take: {x}" for x in a3_["recorte"]]
    txt += [""] + [f"- Folga completada com tom de sala: {x}" for x in s3]
    txt += [""] + [f"- Folga ajustada pelo montar: {x}" for x in a3_.get("ajuste", [])]
    txt += [""] + [f"- Folga escolhida pelo dono na lista (intacta): {x}" for x in a3_.get("dono", [])]
    txt += [""] + [f"- Começo curto: {x}" for x in c3]
    txt += [""] + [f"- Corrigido: {x}" for x in a3] + ["", *l3, ""]
    return txt


def _texto_do_parado(P, achado):
    v4, l4 = achado
    txt = [f"## Regra 4: sem imagem parada e sem o dono por mais de {P.pd.regras.parado_sem_dono:.0f} s", "",
           "Conta cada trecho em que o dono não aparece (mapa em tela cheia, painel de motion por cima da câmera ou do terminal). Dentro dele, "
           "a imagem tem de mudar (peça que entra, sai, pulsa, ou vídeo rodando) antes de o limite passar. O limite é `regras.parado_sem_dono`.", ""]
    txt += [f"- VIOLAÇÃO: {x}" for x in v4] or ["Nenhuma violação."]
    return txt + ["", *l4, ""]


def _texto_das_pecas(achado):
    v5, l5 = achado
    txt = ["## Regra 5: o ritmo das peças (mapa, motion)", "",
           "Com o dono no canto, o mapa não fica mais que o limite sem peça nova (revelação ou motion; a troca de cena conta). "
           "A última peça de cada motion fica o mínimo em tela, e o motion em tela cheia não passa do teto da cena.", ""]
    txt += [f"- VIOLAÇÃO: {x}" for x in v5] or ["Nenhuma violação."]
    return txt + ["", *l5, ""]


def regras(P):
    achados = (regra_telas(P), regra_frases(P), regra_folga(P))
    parado, pecas, acel, fala = regra_parado(P), regra_pecas(P), regra_aceleracao(P), regras_da_fala(P)
    ritmo, cauda = regra_ritmo(P), regra_cauda(P)
    txt = _texto_das_regras(P, achados) + _texto_do_parado(P, parado) + _texto_das_pecas(pecas) + texto_da_aceleracao(acel) + texto_do_ritmo(ritmo) + texto_da_cauda(cauda) + texto_da_fala(fala)
    P.trab.mkdir(parents=True, exist_ok=True)
    (P.trab / "regras.md").write_text("\n".join(txt), encoding="utf-8")
    (v1, _), (v2, a2, _), (a3_, _, _) = achados
    frases_prontas.guardar(P, a2)
    v3, a3, s3, c3 = (a3_[k] for k in ("viol", "aviso", "sala", "curto"))
    dizer(f"regras: regra 1 (telas) {len(v1)} violacoes; regra 2 (frases) {len(v2)} violacoes e {len(a2)} frases sem gravacao; "
          f"regra 3 (folga) {len(v3)} violacoes, {len(s3)} folgas completadas com tom de sala, {len(a3_['recorte'])} recortes por dentro, {len(c3)} comecos curtos e {len(a3)} bordas estendidas, {len(a3_['ajuste'])} folgas ajustadas pelo montar e {len(a3_['dono'])} folgas escolhidas pelo dono na lista "
          f"; regra 4 (tela parada sem o dono) {len(parado[0])} violacoes; regra 5 (ritmo das pecas) {len(pecas[0])} violacoes; regra 6 (aceleracao por trecho) {len(acel[0])} violacoes; regra 7 (palavras por minuto) {len(ritmo[0])} violacoes; regra 8 (ultima palavra inteira) {len(cauda[0])} violacoes; "
          f"regras 9 a 13 (fala final) {total_da_fala(fala)} violacoes ({', '.join(f'{k} {len(v[0] if isinstance(v, tuple) else v)}' for k, v in fala.items())}) -> {P.trab / 'regras.md'}")
    return len(v1) + len(v2) + len(v3) + len(parado[0]) + len(pecas[0]) + len(acel[0]) + len(ritmo[0]) + len(cauda[0]) + total_da_fala(fala)
