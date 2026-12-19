from scripts.video import enfase
from scripts.video.limiares import LIMIARES

TOM = LIMIARES["faixa_de_tom"]
TEMPO = LIMIARES["pausas"]
PARES_MINIMOS = LIMIARES["alinhamento"]["palavras_minimas"]
OUVIDAS = ("clara", "fraca")
MEDIDAS = ("tom", "forca", "duracao")
LIMIARES_USADOS = {
    "tom_st": [TOM["amarela_st"], TOM["verde_st"]],
    "duracao_s": [TEMPO["entre_blocos_s"], TEMPO["dentro_do_bloco_s"]],
    "pares_minimos": PARES_MINIMOS,
    "forca": {c: LIMIARES["forte"][c] for c in ("altura_acima_da_linha_st", "energia_acima_db", "duracao_acima_vezes")},
}


def proeminencia(palavras, i):
    return {eixo: None if valor is None else round(float(valor), 2) for eixo, valor in enfase.proeminencias(palavras, i).items()}


def grau(diferenca, perto, longe):
    tamanho = abs(diferenca)
    return 2 if tamanho >= longe else 1 if tamanho >= perto else 0


def comparaveis(modelo, ditas):
    return [k for k, (m, v) in enumerate(zip(modelo, ditas)) if v.get("estado") in OUVIDAS and v.get("inicio") is not None and m]


def media(valores):
    return sum(valores) / len(valores)


def de_tom(modelo, ditas, indices):
    medidos = [k for k in indices if modelo[k].get("tom_st") is not None and ditas[k].get("tom_st") is not None]
    if len(medidos) < 2:
        return {}
    centro_m, centro_v = media([modelo[k]["tom_st"] for k in medidos]), media([ditas[k]["tom_st"] for k in medidos])
    achadas = {}
    for k in medidos:
        do_modelo, sua = modelo[k]["tom_st"] - centro_m, ditas[k]["tom_st"] - centro_v
        nivel = grau(sua - do_modelo, TOM["amarela_st"], TOM["verde_st"])
        if nivel:
            achadas[k] = {"d": round(sua - do_modelo, 1), "grau": nivel, "voce": round(sua, 1), "modelo": round(do_modelo, 1)}
    return achadas


def dura(palavra):
    return palavra["fim"] - palavra["inicio"]


def de_duracao(modelo, ditas, indices):
    soma_m, soma_v = sum(dura(modelo[k]) for k in indices), sum(dura(ditas[k]) for k in indices)
    if soma_m <= 0 or soma_v <= 0:
        return {}
    passo = soma_v / soma_m if len(indices) >= PARES_MINIMOS else 1.0
    achadas = {}
    for k in indices:
        esperada, sua = dura(modelo[k]) * passo, dura(ditas[k])
        nivel = grau(sua - esperada, TEMPO["entre_blocos_s"], TEMPO["dentro_do_bloco_s"])
        if nivel and esperada > 0:
            achadas[k] = {
                "d": round(sua - esperada, 2), "grau": nivel, "vezes": round(sua / esperada, 1),
                "voce": round(sua, 2), "modelo": round(esperada, 2),
            }
    return achadas


def altura(palavra):
    return (palavra.get("proeminencia") or {}).get("altura")


def forca_da_palavra(do_modelo, sua):
    esperada, dita = do_modelo.get("saiu_forte"), sua.get("forte")
    if esperada is None or dita is None or esperada == dita:
        return None
    alturas = (altura(sua), altura(do_modelo))
    diferenca = None if None in alturas else round(alturas[0] - alturas[1], 1)
    return {"tipo": "faltou" if esperada else "a_mais", "d": diferenca, "grau": 2}


def de_forca(modelo, ditas, indices):
    achadas = {k: forca_da_palavra(modelo[k], ditas[k]) for k in indices}
    return {k: marca for k, marca in achadas.items() if marca}


def marcar(modelo, ditas):
    indices = comparaveis(modelo, ditas)
    por_medida = {"tom": de_tom(modelo, ditas, indices), "forca": de_forca(modelo, ditas, indices), "duracao": de_duracao(modelo, ditas, indices)}
    return [{medida: por_medida[medida][k] for medida in MEDIDAS if k in por_medida[medida]} for k in range(len(ditas))]


def partes(tentativa):
    return tentativa["frases"] if tentativa.get("frases") else [tentativa]


def anexar(tentativa, frases):
    for parte in partes(tentativa):
        frase = frases.get(parte.get("frase"))
        if frase is None:
            continue
        modelo = frase["palavras"][parte["de"]:parte["ate"]]
        for palavra, marca in zip(parte["palavras"], marcar(modelo, parte["palavras"])):
            palavra["diverge"] = marca
    return tentativa
