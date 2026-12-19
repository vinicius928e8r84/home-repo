import json
from statistics import median

from scripts.video import fala
from scripts.video.conferir.base import LIMITES
from scripts.video.montar.base import dizer

FOLGA_DO_ALVO = 5
PISO_DE_TUDO = 1.0
EPSILON = 1e-9


def cabe(ppm, velocidade, teto):
    return ppm * velocidade <= teto + EPSILON


def _grupo(P, t):
    return [{"palavra": w["w"], "inicio": w["s"], "fim": w["e"]} for w in P.palavras_do(t)]


def palavras_por_minuto_do_trecho(P, t):
    grupo = _grupo(P, t)
    segundos = fala.tempo_de_fala(grupo)
    return len(grupo) / (segundos / 60) if segundos > 0 else None


def palavras_por_minuto(P, velocidades=None):
    velocidades = velocidades or [t["velocidade"] for t in P.trechos]
    palavras, segundos = 0, 0.0
    for t, v in zip(P.trechos, velocidades):
        grupo = _grupo(P, t)
        palavras += len(grupo)
        segundos += fala.tempo_de_fala(grupo) / v
    return round(palavras / (segundos / 60)) if segundos > 0 else None


def _por_trecho(P, velocidades):
    saida = []
    for t, v in zip(P.trechos, velocidades):
        ppm = palavras_por_minuto_do_trecho(P, t)
        saida.append(None if ppm is None else ppm * v)
    return saida


def _acima_do_teto(P, vels):
    teto = LIMITES["fala"]["ppm_maximo"]
    return [(t, v, p) for t, v, p in zip(P.trechos, vels, _por_trecho(P, vels)) if p is not None and not p <= teto + EPSILON and not t.get("dono_pediu")]


def acima_do_teto_pedido(P, vels):
    teto = P.pd.regras.aceleracao_teto
    return [f"trecho {t['i'] + 1} (cena {t['cena']}): o dono pediu mais rápido, mas {v:.2f} passa do teto de {teto:.2f} vez a gravação" for t, v in zip(P.trechos, vels) if t.get("dono_pediu") and v > teto + EPSILON]


def _frase(t, v, p, teto):
    return f"trecho {t['i'] + 1} (cena {t['cena']}): a fala corre a {round(p)} palavras por minuto a {v:.2f} vez a gravação, teto {teto}"


def velocidades_minimas(P):
    base, teto = P.pd.ritmo.velocidade, LIMITES["fala"]["ppm_maximo"]
    return [_piso_do_trecho(palavras_por_minuto_do_trecho(P, t), base, teto) / 100 for t in P.trechos]


def _abaixo_do_piso(P, t, v, minima):
    base = P.pd.ritmo.velocidade
    quem = f"trecho {t['i'] + 1} (cena {t['cena']}): velocidade {v:.2f}"
    if v < PISO_DE_TUDO - 1e-9:
        return f"{quem}, abaixo de {PISO_DE_TUDO:.2f}: a fala nunca vai mais devagar que a gravação"
    if minima >= base - 1e-9:
        return f"{quem}, abaixo da base {base:.2f} sem motivo: a {base:.2f} a fala cabe em {LIMITES['fala']['ppm_maximo']} palavras por minuto"
    return f"{quem}, mais lenta que o necessário: a base {base:.2f} passaria de {LIMITES['fala']['ppm_maximo']} palavras por minuto e o mínimo que faz caber é {minima:.2f}"


def abaixo_do_piso(P, vels=None):
    vels = vels or [float(t.get("velocidade", P.pd.ritmo.velocidade)) for t in P.trechos]
    return [_abaixo_do_piso(P, t, v, m) for t, v, m in zip(P.trechos, vels, velocidades_minimas(P)) if v < m - 1e-9]


def motivo_da_descida(ppm, base):
    return f"a {base:.2f} a fala passaria de {LIMITES['fala']['ppm_maximo']} palavras por minuto ({round(ppm * base)}); desce só o bastante"


def regra_ritmo(P):
    teto = LIMITES["fala"]["ppm_maximo"]
    vels = [t["velocidade"] for t in P.trechos]
    acima = _acima_do_teto(P, vels)
    viol = abaixo_do_piso(P, vels) + [_frase(t, v, p, teto) for t, v, p in acima if v > PISO_DE_TUDO + 1e-9] + acima_do_teto_pedido(P, vels)
    avisos = [_frase(t, v, p, teto) for t, v, p in acima if v <= PISO_DE_TUDO + 1e-9]
    return viol, palavras_por_minuto(P), {**propor(P), "avisos": avisos}


def _tabela(p):
    linhas = ["| Trecho | Cena | Palavras/min na gravação | Velocidade hoje | Velocidade proposta | Palavras/min no final | Motivo de ficar abaixo da base |", "|---|---|---|---|---|---|---|"]
    for r in p["trechos"]:
        linhas.append(f"| {r['trecho']} | {r['cena']} | {r['ppm_gravado'] or '-'} | {r['atual']:.2f} | {r['proposta']:.2f}{'' if r['proposta'] == r['atual'] else ' *'} | {r['ppm_final'] or '-'}{' !' if r['sem_saida'] else ''} | {r['motivo'] or ''} |")
    return linhas


def texto_do_ritmo(achado):
    viol, ppm, p = achado
    teto = LIMITES["fala"]["ppm_maximo"]
    txt = ["## Regra 7: ritmo da fala depois da velocidade", "",
           f"As palavras de cada trecho contra o tempo de fala dele (sem as pausas longas) dividido pela velocidade, com a mesma conta do `conferir` (`fala.tempo_de_fala`) e o mesmo teto de {teto} palavras por minuto, por trecho.", ""]
    txt += [f"- VIOLAÇÃO: {x}" for x in viol] or ["Nenhuma violação."]
    txt += [f"- AVISO: trecho {r['trecho']} (cena {r['cena']}): mesmo a {r['proposta']:.2f} vez a gravação a fala corre a {r['ppm_final']} palavras por minuto (! na tabela); não dá para ir mais devagar que a gravação: aperte as pausas ou avise o dono" for r in p["trechos"] if r["sem_saida"]]
    txt += [f"- AVISO: {x}; já está na velocidade da gravação (1.00), não dá para ir mais devagar: aperte as pausas ou avise o dono" for x in p["avisos"]]
    if viol:
        txt += ["", "`montar ritmo` propõe a velocidade de cada trecho."]
    txt += ["", f"Medido: {ppm if ppm is not None else 'sem fala'} palavras por minuto no vídeo todo.", ""]
    if p["trechos"]:
        txt += [f"Velocidade proposta para cada trecho (* = muda; a base {p['piso']:.2f} é o piso e o trecho lento vai mais rápido, até {p['teto_velocidade']:.2f}, com a mediana até {p['mediana_maxima']:.2f} e degrau de até {p['degrau']:.2f} entre vizinhos da mesma cena; "
                f"só desce abaixo da base o trecho que passaria de {p['teto']} palavras por minuto, e nunca abaixo de 1.00):", ""] + _tabela(p) + [""]
    return txt


def _centesimos(x):
    return int(x * 100 + 1e-6)


def _limitar_a_mediana(v, maxima, desejo):
    v = list(v)
    while v and median(v) > maxima + 1e-9:
        acima = [i for i, x in enumerate(v) if x > maxima + 1e-9]
        v[min(acima, key=lambda i: (v[i], desejo[i]))] = maxima
    return v


def _suavizar(v, cenas, degrau, pisos):
    v = list(v)
    for ordem in (range(1, len(v)), range(len(v) - 2, -1, -1)):
        vizinho = -1 if ordem.step == 1 else 1
        for i in ordem:
            if cenas[i] == cenas[i + vizinho]:
                v[i] = max(pisos[i], min(v[i], v[i + vizinho] + degrau))
    return v


def _maior_que_cabe(ppm, teto_ppm):
    n = int(teto_ppm / ppm * 100)
    while cabe(ppm, (n + 1) / 100, teto_ppm):
        n += 1
    while n > 0 and not cabe(ppm, n / 100, teto_ppm):
        n -= 1
    return n


def _piso_do_trecho(ppm, base, teto_ppm):
    if ppm is None or cabe(ppm, base, teto_ppm):
        return _centesimos(base)
    return max(_centesimos(PISO_DE_TUDO), _maior_que_cabe(ppm, teto_ppm))


def velocidades_propostas(P):
    pd, alvo = P.pd, LIMITES["fala"]["ppm_maximo"] - FOLGA_DO_ALVO
    teto, mediana, degrau, base = pd.regras.aceleracao_teto, pd.regras.aceleracao_mediana, pd.regras.aceleracao_degrau, pd.ritmo.velocidade
    ppms = [palavras_por_minuto_do_trecho(P, t) for t in P.trechos]
    pisos = [_piso_do_trecho(p, base, LIMITES["fala"]["ppm_maximo"]) for p in ppms]
    desejo = [pisos[i] / 100 if p is None else alvo / p for i, p in enumerate(ppms)]
    brutas = [max(pisos[i] / 100, min(teto, d)) for i, d in enumerate(desejo)]
    em_centesimos = [max(pisos[i], _centesimos(x)) for i, x in enumerate(_limitar_a_mediana(brutas, mediana, desejo))]
    suaves = _suavizar(em_centesimos, [t["cena"] for t in P.trechos], _centesimos(degrau), pisos)
    return [x / 100 for x in suaves], alvo


def propor(P):
    novas, alvo = velocidades_propostas(P)
    atuais = [t["velocidade"] for t in P.trechos]
    novas = [v if t.get("dono_pediu") else n for t, v, n in zip(P.trechos, atuais, novas)]
    ppm_hoje, ppm_novo = _por_trecho(P, atuais), _por_trecho(P, novas)
    base = P.pd.ritmo.velocidade
    linhas = [{"trecho": t["i"] + 1, "cena": t["cena"], "inicio": t["inicio"], "ppm_gravado": None if a is None else round(a / v), "atual": v, "proposta": n, "ppm_final": None if b is None else round(b), "sem_saida": b is not None and b > LIMITES["fala"]["ppm_maximo"] + 1e-9 and not t.get("dono_pediu"),
               "motivo": "o dono pediu mais rápido: passa do teto de palavras" if t.get("dono_pediu") else motivo_da_descida(a / v, base) if a is not None and n < base - 1e-9 else None}
              for t, v, n, a, b in zip(P.trechos, atuais, novas, ppm_hoje, ppm_novo)]
    ajustes = [{"trecho": r["trecho"], "inicio": r["inicio"], "muda": {"velocidade": r["proposta"]}} for r in linhas if abs(r["proposta"] - r["atual"]) >= 0.005]
    return {"alvo": alvo, "teto": LIMITES["fala"]["ppm_maximo"], "piso": P.pd.ritmo.velocidade, "teto_velocidade": P.pd.regras.aceleracao_teto, "mediana_maxima": P.pd.regras.aceleracao_mediana, "degrau": P.pd.regras.aceleracao_degrau,
            "ppm_antes": palavras_por_minuto(P), "ppm_depois": palavras_por_minuto(P, novas), "velocidade_minima": min(novas, default=None), "velocidade_maxima": max(novas, default=None),
            "mediana": median(novas) if novas else None, "trechos": linhas, "ajustes": ajustes}


def ritmo(P):
    p = propor(P)
    P.trab.mkdir(parents=True, exist_ok=True)
    (P.trab / "ritmo.json").write_text(json.dumps(p, ensure_ascii=False, indent=1), encoding="utf-8")
    dizer(f"ritmo: {p['ppm_antes']} palavras por minuto hoje, {p['ppm_depois']} com {len(p['ajustes'])} velocidades novas (de {p['velocidade_minima']} a {p['velocidade_maxima']} vez a gravação, "
          f"mediana {p['mediana']}; alvo {p['alvo']}, teto {p['teto']}) -> {P.trab / 'ritmo.json'}; cole `ajustes` na lista de cortes")
    return 0
