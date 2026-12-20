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


def _degrau_permitido(a, b, degrau, folgas):
    return max(degrau, folgas.get(a[0], 0.0), folgas.get(b[0], 0.0))


def degraus_altos(vels, degrau, piso=None, desceram=()):
    folgas = {} if piso is None else {n: piso - v for n, _, v in vels if n in desceram}
    return [f"trechos {a[0]} e {b[0]} (cena {a[1]}): a velocidade pula de {a[2]:.2f} para {b[2]:.2f}, degrau de {abs(b[2] - a[2]):.2f}, máximo {_degrau_permitido(a, b, degrau, folgas):.2f} dentro da cena"
            for a, b in zip(vels, vels[1:]) if a[1] == b[1] and abs(b[2] - a[2]) > _degrau_permitido(a, b, degrau, folgas) + 1e-9]


def desceram_com_motivo(P, vels):
    from scripts.video.montar import ritmo
    base = P.pd.ritmo.velocidade
    return {n for (n, _, v), m in zip(vels, ritmo.velocidades_minimas(P)) if m < base - 1e-9 and m - 1e-9 <= v < base - 1e-9}


def julgar(vels, teto, mediana, degrau=None):
    return acima_do_teto(vels, teto) + mediana_alta(vels, mediana) + ([] if degrau is None else degraus_altos(vels, degrau))


def julgar_a_parte(P, vels):
    from scripts.video.montar import ritmo
    teto, mediana, degrau = limites(P)
    return (acima_do_teto(vels, teto) + ritmo.abaixo_do_piso(P, [v for _, _, v in vels]) + mediana_alta(vels, mediana)
            + degraus_altos(vels, degrau, P.pd.ritmo.velocidade, desceram_com_motivo(P, vels)))


def resumo(vels):
    if not vels:
        return "sem trechos"
    v = [x[2] for x in vels]
    return f"{len(v)} trechos, de {min(v):.2f} a {max(v):.2f} vez a gravação, mediana {median(v):.2f}"


def regra_aceleracao(P):
    from scripts.video.montar import ritmo
    teto, mediana, degrau = limites(P)
    vels = velocidades(P)
    base, desceram = P.pd.ritmo.velocidade, desceram_com_motivo(P, vels)
    motivos = [f"trecho {n} (cena {cena}): {v:.2f}, abaixo da base {base:.2f}: {ritmo.motivo_da_descida(ritmo.palavras_por_minuto_do_trecho(P, P.trechos[n - 1]), base, ritmo.teto_de_palavras(P.pd))}" for n, cena, v in vels if n in desceram]
    return julgar_a_parte(P, vels), resumo(vels), (teto, mediana, degrau), motivos


def texto_da_aceleracao(achado):
    viol, linha, (teto, mediana, degrau), motivos = achado
    txt = ["## Regra 6: aceleração por trecho", "",
           f"Nenhum trecho passa de {teto:.2f} vez a gravação, e a mediana dos trechos fica perto da base (até {mediana:.2f}): o teto vale só onde a fala cabe, não no vídeo todo. Entre dois trechos da mesma cena a velocidade muda até {degrau:.2f}, para não dar salto audível (salvo ao lado de um trecho que desceu abaixo da base só para não passar de 185 palavras por minuto). "
           "A velocidade de cada trecho é o campo `velocidade` da lista de cortes; sem ele vale `ritmo.velocidade` do padrão. "
           "Nenhum trecho fica abaixo de 1.00 nem abaixo da base, a não ser o que a base faria passar de 185 palavras por minuto: esse desce só o bastante e o motivo vem escrito abaixo.", ""]
    txt += [f"- VIOLAÇÃO: {x}" for x in viol] or ["Nenhuma violação."]
    txt += [f"- Abaixo da base, com motivo: {x}" for x in motivos]
    return txt + ["", f"Medido: {linha}.", ""]
