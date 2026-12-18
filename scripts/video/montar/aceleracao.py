from statistics import median


def velocidades(P):
    base = P.pd.ritmo.velocidade
    return [(i + 1, t.get("cena"), float(t.get("velocidade", base))) for i, t in enumerate(P.trechos)]


def limites(P):
    return P.pd.regras.aceleracao_teto, P.pd.regras.aceleracao_mediana, P.pd.regras.aceleracao_degrau


def acima_do_teto(vels, teto):
    return [f"trecho {n} (cena {cena}): {v:.2f} vez a gravação, teto {teto:.2f}" for n, cena, v in vels if v > teto + 1e-9]


def mediana_alta(vels, mediana):
    if not vels:
        return []
    m = median(v for _, _, v in vels)
    if m <= mediana + 1e-9:
        return []
    return [f"a mediana dos {len(vels)} trechos é {m:.2f} vez a gravação; a base só pode ser um pouco mais rápida (até {mediana:.2f}), o teto vale só onde a fala cabe"]


def _degrau_permitido(a, b, degrau, piso):
    return degrau if piso is None else max(degrau, piso - min(a, b))


def degraus_altos(vels, degrau, piso=None):
    return [f"trechos {a[0]} e {b[0]} (cena {a[1]}): a velocidade pula de {a[2]:.2f} para {b[2]:.2f}, degrau de {abs(b[2] - a[2]):.2f}, máximo {_degrau_permitido(a[2], b[2], degrau, piso):.2f} dentro da cena"
            for a, b in zip(vels, vels[1:]) if a[1] == b[1] and abs(b[2] - a[2]) > _degrau_permitido(a[2], b[2], degrau, piso) + 1e-9]


def julgar(vels, teto, mediana, degrau=None):
    return acima_do_teto(vels, teto) + mediana_alta(vels, mediana) + ([] if degrau is None else degraus_altos(vels, degrau))


def julgar_a_parte(P, vels):
    teto, mediana, degrau = limites(P)
    return acima_do_teto(vels, teto) + mediana_alta(vels, mediana) + degraus_altos(vels, degrau, P.pd.ritmo.velocidade)


def resumo(vels):
    if not vels:
        return "sem trechos"
    v = [x[2] for x in vels]
    return f"{len(v)} trechos, de {min(v):.2f} a {max(v):.2f} vez a gravação, mediana {median(v):.2f}"


def regra_aceleracao(P):
    teto, mediana, degrau = limites(P)
    vels = velocidades(P)
    return julgar_a_parte(P, vels), resumo(vels), (teto, mediana, degrau)


def texto_da_aceleracao(achado):
    viol, linha, (teto, mediana, degrau) = achado
    txt = ["## Regra 6: aceleração por trecho", "",
           f"Nenhum trecho passa de {teto:.2f} vez a gravação, e a mediana dos trechos fica perto da base (até {mediana:.2f}): o teto vale só onde a fala cabe, não no vídeo todo. Entre dois trechos da mesma cena a velocidade muda até {degrau:.2f}, para não dar salto audível (salvo ao lado de um trecho que desceu abaixo da base só para não passar de 185 palavras por minuto). "
           "A velocidade de cada trecho é o campo `velocidade` da lista de cortes; sem ele vale `ritmo.velocidade` do padrão.", ""]
    txt += [f"- VIOLAÇÃO: {x}" for x in viol] or ["Nenhuma violação."]
    return txt + ["", f"Medido: {linha}.", ""]
