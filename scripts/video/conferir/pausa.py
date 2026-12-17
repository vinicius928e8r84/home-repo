import numpy as np

from scripts.video.conferir.base import LIMITES, PASSO_S, indice, limiar_de_fala, mmss
from scripts.video.conferir.fala import janelas_das_cenas, parecida, tokens
from scripts.video.montar.frases import marcas_do_roteiro

NOME = "6 pausa de 0,5 s depois da frase âncora e da piada"


def sustentada(fala, n):
    if len(fala) < n:
        return np.zeros(len(fala), bool)
    cheios = np.convolve(fala.astype(np.int8), np.ones(n, np.int8), "valid") == n
    return np.convolve(cheios.astype(np.int8), np.ones(n, np.int8)) > 0


def palavra_final(alvo, palavras):
    lim = LIMITES["pausa"]
    n = min(lim["ultimas_palavras"], len(alvo))
    fim = alvo[-n:]
    ouvidas = ["".join(tokens(p["palavra"])) for p in palavras]
    melhor = (0, None)
    for j in range(n - 1, len(ouvidas)):
        nota = sum(parecida(a, b) for a, b in zip(fim, ouvidas[j - n + 1:j + 1]))
        if nota > melhor[0] and parecida(fim[-1], ouvidas[j]):
            melhor = (nota, j)
    return melhor[1] if melhor[0] / n >= lim["cobertura_minima"] else None


def pausa_depois(fala, palavra):
    lim = LIMITES["pausa"]
    meio = indice((palavra["inicio"] + palavra["fim"]) / 2)
    ate = min(len(fala), indice(palavra["fim"] + lim["procura_s"]))
    com = np.flatnonzero(fala[meio:ate])
    if not len(com):
        return None
    fim = meio + int(com[-1])
    volta = np.flatnonzero(fala[fim + 1:])
    quadros = int(volta[0]) if len(volta) else len(fala) - fim - 1
    return quadros * PASSO_S, fim * PASSO_S


def marcas_da_parte(P):
    valem, soltas = [], []
    for cena, tipo, texto in marcas_do_roteiro(P):
        alvo = tokens(texto)
        if alvo:
            valem.append((cena, tipo, texto, alvo))
        else:
            soltas.append(f"cena {cena}, {tipo} “{texto}”: não tem palavra para procurar no vídeo")
    return valem, soltas


def medir_marcas(c, ouvido, valem):
    db = c.db()
    fala = sustentada(db >= limiar_de_fala(db), max(1, indice(LIMITES["pausa"]["confirma_s"])))
    janelas, minimo = janelas_das_cenas(c.parte), LIMITES["pausa"]["minima_s"]
    achados, medidas = [], []
    for cena, tipo, texto, alvo in valem:
        a, z = janelas.get(cena, (0.0, -1.0))
        palavras = [p for p in ouvido["palavras"] if a <= p["inicio"] <= z]
        j = palavra_final(alvo, palavras)
        medida = pausa_depois(fala, palavras[j]) if j is not None else None
        if medida is None:
            achados.append(f"cena {cena}, {tipo} “{texto}”: não achei o fim dela no som do vídeo ({mmss(a)} a {mmss(z)})")
            continue
        medidas.append(medida[0])
        if medida[0] < minimo - PASSO_S / 2:
            achados.append(f"cena {cena}, {tipo} “{texto}”, em {mmss(medida[1])}: pausa de {medida[0]:.2f} s depois dela (o mínimo é {minimo:g} s)")
    return achados, medidas


def conferir_pausa(c, ouvido):
    if c.parte is None:
        c.rel.sem_medida("estilo", NOME, "sem a lista de cortes (--parte) não sei onde ficam as cenas")
        return
    valem, soltas = marcas_da_parte(c.parte)
    if not valem and not soltas:
        c.rel.sem_medida("estilo", NOME, "o roteiro não marca nenhuma âncora nem piada: ponha `ancoras` e `piadas` nas falas (docs/video/processo.md)")
        return
    achados, medidas = medir_marcas(c, ouvido, valem)
    menor = f"a menor mede {min(medidas):.2f} s" if medidas else "nenhuma medida"
    c.rel.trava("estilo", NOME, soltas + achados, f"{len(medidas)} pausas medidas no som do vídeo, {menor} (o mínimo é {LIMITES['pausa']['minima_s']:g} s)")
