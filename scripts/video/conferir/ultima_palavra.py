import numpy as np

from scripts.video.conferir.base import LIMITES, mmss

NOME = "3 última palavra inteira (a cauda da frase não ficou fora do corte)"


def quadros(segundos):
    return int(round(segundos / LIMITES["ultima_palavra"]["passo_s"]))


def segundos(n):
    return n * LIMITES["ultima_palavra"]["passo_s"]


def mascara_do_trecho(db, ini, fim, cauda):
    u = LIMITES["ultima_palavra"]
    de, ate = quadros(ini), quadros(fim)
    nivel = float(np.percentile(db[de:ate], u["percentil"]))
    return db[de:ate + cauda] > nivel - u["abaixo_do_trecho_db"]


def primeiro_com_fala(fala, de, ate, n):
    ate = min(ate, len(fala))
    for i in range(de, ate):
        if fala[i:i + n].all():
            return i
    return ate


def fim_da_fala(fala, de, ate, n):
    j = ate
    while j > de and not fala[max(j - n, 0):j].all():
        j -= 1
    return j


def fim_da_rajada(fala, de, ate, calada):
    ate = min(ate, len(fala))
    for i in range(de, ate):
        if not fala[i:i + calada].any():
            return i
    return ate


def medir_cauda(db, ini, fim):
    u = LIMITES["ultima_palavra"]
    n, procura, rajada = quadros(u["confirma_s"]), quadros(u["procura_s"]), quadros(u["rajada_maxima_s"])
    de, ate = quadros(ini), quadros(fim)
    if ate - de < 1 or ate > len(db):
        return None
    fala = mascara_do_trecho(db, ini, fim, procura + 2 * rajada)
    corte = ate - de
    fim_fala = fim_da_fala(fala, 0, corte, n)
    volta = primeiro_com_fala(fala, fim_fala, fim_fala + procura, n)
    fim_raj = fim_da_rajada(fala, volta, volta + rajada, quadros(u["silencio_da_rajada_s"]))
    pausa_fim = primeiro_com_fala(fala, fim_raj, fim_raj + rajada, n)
    return {"volta": volta - fim_fala, "rajada": fim_raj - volta, "pausa": pausa_fim - fim_raj, "ate": de + fim_raj}


def e_cauda(m):
    u = LIMITES["ultima_palavra"]
    return m["volta"] < quadros(u["volta_antes_de_s"]) and m["rajada"] <= quadros(u["rajada_ate_s"]) and m["pausa"] >= quadros(u["pausa_de_s"])


def achado(tr, m):
    return (f"trecho {tr['num']} (cena {tr['cena']}, fim em {mmss(tr['fim'])} do original): a fala volta {segundos(m['volta']):.2f} s depois do fim da fala, "
            f"fala por {segundos(m['rajada']):.2f} s e fica {segundos(m['pausa']):.2f} s calada. É a cauda da frase. Conserto: leve o fim do trecho para depois de {mmss(segundos(m['ate']))}")


def trechos_do_original(P):
    return [{"num": i + 1, "cena": t["cena"], "fonte": t["fonte"], "ini": t["inicio"], "fim": t["fim"]} for i, t in enumerate(P.trechos)]


def cauda_do_trecho(P, tr):
    return medir_cauda(P.fontes[tr["fonte"]].db, tr["ini"], tr["fim"])


def procurar(P):
    achados, sem = [], []
    for tr in trechos_do_original(P):
        try:
            m = cauda_do_trecho(P, tr)
        except OSError as erro:
            return [], [f"o som do original de {tr['fonte']} não está preparado ({erro.filename or erro}); rode o montar preparar"]
        if m is None:
            sem.append(f"trecho {tr['num']}: o fim {mmss(tr['fim'])} passa do som do original")
        elif e_cauda(m):
            achados.append(achado(tr, m))
    return achados, sem


def conferir_ultima_palavra(c):
    if c.parte is None:
        c.rel.sem_medida("regras", NOME, "sem a lista de cortes (--parte) não sei onde cada trecho termina no original")
        return
    achados, sem = procurar(c.parte)
    if sem and not achados:
        c.rel.sem_medida("regras", NOME, sem[0])
        return
    c.rel.trava("regras", NOME, achados, f"{len(c.parte.trechos)} fins de trecho medidos no som do microfone do original, nenhum deixa a cauda da frase de fora")
