from scripts.video.montar.base import dizer, mmss
from scripts.video.montar.frases import regra_frases
from scripts.video.montar.plano import plano
from scripts.video.montar.telas import regra_telas

CABECA_FOLGA = ["| # | Cena | Original | Fim da fala | Fim na lista (folga) | Fim usado (folga) | |", "|---|---|---|---|---|---|---|"]


def _como_continua(P, t, prox):
    if prox and prox["fonte"] == t["fonte"] and 0 <= prox["inicio"] - t["fim"] < 1.5:
        return f"a frase continua na mesma gravação {prox['inicio'] - t['fim']:.2f} s depois (a lista tira uma pausa do meio da frase)"
    if prox and prox["fonte"] == t["fonte"]:
        return f"a frase continua com outra tentativa da mesma gravação, em {mmss(prox['inicio'])}"
    return "a frase continua com outra gravação"


def _quem(P, t):
    return f"trecho {t['i'] + 1} (cena {t['cena']}, `{P.fontes[t['fonte']].video.name}` {mmss(t['inicio'])} – {mmss(t['fim'])}, “…{t['texto'][-42:]}”)"


def _avaliar_folga(P, t, m, medidas):
    fl, fu, usado = medidas
    folga = P.pd.ritmo.folga
    quem = _quem(P, t)
    if t["emenda"] == ",":
        prox = P.trechos[t["i"] + 1] if t["i"] + 1 < len(P.trechos) else None
        como = _como_continua(P, t, prox)
        return "**emenda no meio da frase**", f"{quem}: a lista corta no meio da frase (emenda `,`), {fl:+.2f} s em relação ao fim da última palavra; {como}; não há fim de frase onde pôr a folga", None
    if m["colada"]:
        return "**fala colada**", f"{quem}: ele continua falando sem pausa depois do fim da lista; não há silêncio onde pôr a folga", None
    if fu < folga - 0.005:
        return f"**só {fu:.2f} s**", f"{quem}: só há {fu:.2f} s de silêncio depois da última palavra (a fala seguinte começa em {mmss(m['som_depois'])})", None
    if fl < folga - 0.005:
        return "borda estendida", None, f"{quem}: a lista terminava {fl:.2f} s depois da última palavra; a borda foi estendida de {mmss(t['fim'])} para {mmss(usado)} (folga {fu:.2f} s), na mesma tomada"
    return "", None, None


def regra_folga(P):
    segs, _ = plano(P)
    fps = P.pd.quadro.fps
    viol, avisos, linhas = [], [], list(CABECA_FOLGA)
    for t in P.trechos:
        m = P.medida(t)
        ult = [p for p in segs if p["k"] == t["i"]][-1]
        usado = (ult["f0"] + ult["n"]) / fps
        fl, fu = t["fim"] - m["fim_som"], usado - m["fim_som"]
        nota, v, a = _avaliar_folga(P, t, m, (fl, fu, usado))
        viol += [v] if v else []
        avisos += [a] if a else []
        linhas.append(f"| {t['i'] + 1} | {t['cena']} | `{P.fontes[t['fonte']].video.name[6:-4]}` | {mmss(m['fim_som'])} | {mmss(t['fim'])} ({fl:+.2f}) | {mmss(usado)} ({fu:+.2f}) | {nota} |")
    return viol, avisos, linhas, len([p for p in segs if p["fim"] == "f"])


def _texto_das_regras(P, achados):
    (v1, l1), (v2, a2, l2), (v3, a3, l3, dentro) = achados
    folga = P.pd.ritmo.folga
    minimo = P.cfg.get("cobertura_minima", 0.6)
    txt = [f"# {P.cfg.get('titulo', P.nome)}: as três regras do dono", "",
           f"Gerado por `python -m scripts.video montar {P.arq_curto} regras`. Violações: regra 1, {len(v1)}; regra 2, {len(v2)}; regra 3, {len(v3)}.", "",
           "## Regra 1: nunca trocar de tela se o roteiro não pede", ""]
    txt += [f"- VIOLAÇÃO: {x}" for x in v1] or ["Nenhuma violação."]
    txt += ["", *l1, "", "## Regra 2: nenhuma frase gravada do roteiro pode sumir", "",
            f"Cada frase do roteiro é procurada no corte pelas palavras de conteúdo (o dono fala do jeito dele; conta como dita com {minimo:.0%} "
            "ou mais das palavras). O que falta é procurado em todas as gravações da mesma cena.", ""]
    txt += [f"- VIOLAÇÃO (gravada e fora do corte): {x}" for x in v2] or ["Nenhuma frase gravada ficou fora do corte."]
    txt += [""] + [f"- Sem trecho igual e sem gravação igual: {x}" for x in a2]
    txt += ["", *l2, "", f"## Regra 3: nunca cortar antes do fim da frase ({folga:.2f} s de folga)", "",
            f"O fim da fala é medido no nível do microfone, não na transcrição. Dentro das tomadas, os {dentro} cortes de pausa depois de fim de frase "
            f"também deixam {folga:.2f} s depois da última palavra.", ""]
    txt += [f"- VIOLAÇÃO: {x}" for x in v3] or ["Nenhuma violação."]
    txt += [""] + [f"- Corrigido: {x}" for x in a3] + ["", *l3, ""]
    return txt


def regras(P):
    achados = (regra_telas(P), regra_frases(P), regra_folga(P))
    txt = _texto_das_regras(P, achados)
    P.trab.mkdir(parents=True, exist_ok=True)
    (P.trab / "regras.md").write_text("\n".join(txt), encoding="utf-8")
    (v1, _), (v2, a2, _), (v3, a3, _, _) = achados
    dizer(f"regras: regra 1 (telas) {len(v1)} violacoes; regra 2 (frases) {len(v2)} violacoes e {len(a2)} frases sem gravacao; "
          f"regra 3 (folga) {len(v3)} violacoes e {len(a3)} bordas estendidas -> {P.trab / 'regras.md'}")
    return len(v1) + len(v2) + len(v3)
