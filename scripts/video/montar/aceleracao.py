from statistics import median


def velocidades(P):
    base = P.pd.ritmo.velocidade
    return [(i + 1, t.get("cena"), float(t.get("velocidade", base))) for i, t in enumerate(P.trechos)]


def limites(P):
    return P.pd.regras.aceleracao_teto, P.pd.regras.aceleracao_mediana


def acima_do_teto(vels, teto):
    return [f"trecho {n} (cena {cena}): {v:.2f} vez a gravação, teto {teto:.2f}" for n, cena, v in vels if v > teto + 1e-9]


def mediana_alta(vels, mediana):
    if not vels:
        return []
    m = median(v for _, _, v in vels)
    if m <= mediana + 1e-9:
        return []
    return [f"a mediana dos {len(vels)} trechos é {m:.2f} vez a gravação; a base só pode ser um pouco mais rápida (até {mediana:.2f}), o teto vale só onde a fala cabe"]


def julgar(vels, teto, mediana):
    return acima_do_teto(vels, teto) + mediana_alta(vels, mediana)


def resumo(vels):
    if not vels:
        return "sem trechos"
    v = [x[2] for x in vels]
    return f"{len(v)} trechos, de {min(v):.2f} a {max(v):.2f} vez a gravação, mediana {median(v):.2f}"


def regra_aceleracao(P):
    teto, mediana = limites(P)
    vels = velocidades(P)
    return julgar(vels, teto, mediana), resumo(vels), (teto, mediana)


def texto_da_aceleracao(achado):
    viol, linha, (teto, mediana) = achado
    txt = ["## Regra 6: aceleração por trecho", "",
           f"Nenhum trecho passa de {teto:.2f} vez a gravação, e a mediana dos trechos fica perto da base (até {mediana:.2f}): o teto vale só onde a fala cabe, não no vídeo todo. "
           "A velocidade de cada trecho é o campo `velocidade` da lista de cortes; sem ele vale `ritmo.velocidade` do padrão.", ""]
    txt += [f"- VIOLAÇÃO: {x}" for x in viol] or ["Nenhuma violação."]
    return txt + ["", f"Medido: {linha}.", ""]
