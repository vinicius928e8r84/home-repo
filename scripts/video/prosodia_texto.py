from scripts.video.limiares import LIMIARES

SIM = {0: "ok", 1: "no limite", 2: "fora"}


def texto_da_forte(forte):
    return f"palavra forte saiu em {forte['ok']} de {forte['de']} (precisa de todas; no limite com metade)"


def texto_das_pausas(pausas):
    cor = LIMIARES["pausas_na_cor"]
    return f"pausas no lugar {pausas['no_lugar']} de {pausas['n']} (verde a partir de {cor['verde_pct']}%, amarela de {cor['amarela_pct']}%)"


def texto_do_contorno(contorno):
    return f"fim da frase {contorno['dito']}, o mapa marca {contorno['esperado']}"


def texto_da_faixa(faixa):
    cor = LIMIARES["faixa_de_tom"]
    return f"faixa de tom {faixa} st (verde a partir de {cor['verde_st']}, amarela de {cor['amarela_st']})"


def texto_do_ritmo(ppm):
    cor = LIMIARES["ritmo"]
    verde, amarelo = cor["verde_ppm"], cor["amarelo_ppm"]
    return f"ritmo {ppm} palavras por minuto (verde de {verde[0]} a {verde[1]}, amarela de {amarelo[0]} a {amarelo[1]})"


TEXTOS = {
    "forte": texto_da_forte, "pausas": texto_das_pausas, "contorno": texto_do_contorno,
    "tom_faixa_st": texto_da_faixa, "ppm": texto_do_ritmo,
}


def descrever(frase):
    linhas = [
        f"    {SIM[nota]}: {TEXTOS[campo](frase[campo])}"
        for campo, nota in frase["pontos_por_medida"].items() if nota
    ]
    faltas = [f"    sem medida de {campo}: {motivo}" for campo, motivo in frase["notas"].items()]
    cabeca = f"{frase['cor'] or 'sem medida'}: {frase['frase']} ({frase['pontos']} pontos)"
    return "\n".join([cabeca, *linhas, *faltas])


def linhas_das_frases(resultado):
    frases = [f for a in resultado["arquivos"] for f in a["frases"] if f["cor"] != "verde"]
    return [descrever(f) for f in frases]

