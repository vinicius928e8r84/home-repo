import re
import statistics

from scripts.video import voz_perfil_dados
from scripts.video.roteiro_cenas import frases_de
from scripts.video.voz_texto import Achado, palavras


def formas_da_lista(valor):
    return [valor] if isinstance(valor, str) else list(valor)


def padrao_da_forma(forma):
    return re.compile(r"(?<![a-z'])" + r"\s+".join(re.escape(parte) for parte in forma.lower().split()) + r"(?![a-z'])")


def trocas(onde, frase, perfil=None):
    perfil = perfil or voz_perfil_dados.PERFIL
    achados = []
    for troca in perfil["trocas"]:
        achou = next((f for f in sorted(formas_da_lista(troca["nao"]), key=len, reverse=True) if padrao_da_forma(f).search(frase.lower())), None)
        if achou:
            achados.append(Achado(onde, "termo-fixo", f"'{achou}' em vez de '{troca['sim']}', o termo que ele escolheu: {frase}"))
    return achados


def sem_apostrofo(texto):
    return texto.lower().replace("’", "'")


def achou_proibido(proibido, texto):
    texto = sem_apostrofo(texto)
    return next((f for f in sorted(proibido["nao"], key=len, reverse=True) if re.search(r"(?<![a-z'])" + re.escape(f.lower()) + r"(?![a-z'])", texto)), None)


def exemplos_recusados(cenas, perfil=None):
    perfil = perfil or voz_perfil_dados.PERFIL
    achados = []
    for ponto in (p for cena in cenas for p in cena.pontos):
        ondes = ponto.ids or (ponto.onde,) * len(ponto.frases)
        for proibido in perfil.get("termos_proibidos", []):
            for n, texto in enumerate(ponto.frases):
                if not any(c in sem_apostrofo(texto) for c in proibido["contexto"]):
                    continue
                for m in (n, n + 1):
                    achou = achou_proibido(proibido, ponto.frases[m]) if m < len(ponto.frases) else None
                    if achou:
                        achados.append(Achado(ondes[m], "exemplo-recusado", f"'{achou}' como exemplo de algo que não se roda num teste: {proibido['motivo']}. Use um destes: {', '.join(proibido['sim'])}: {ponto.frases[m]}"))
    return achados


def e_pergunta(frase):
    return frase.rstrip("\"')").endswith("?")


def medidas(cenas, perfil=None):
    perfil = perfil or voz_perfil_dados.PERFIL
    tamanhos = [len(palavras(frase)) for _onde, frase in frases_de(cenas)]
    if not tamanhos:
        return {"frases": 0, "mediana": 0, "longas": 0.0, "perguntas": 0.0, "sem_apoio": []}
    longa = perfil["fala"]["frase"]["p90"]
    apoio = set(perfil["parte"]["apoio"])
    todas = [frase for _onde, frase in frases_de(cenas)]
    return {
        "frases": len(tamanhos),
        "mediana": statistics.median(tamanhos),
        "longas": sum(1 for t in tamanhos if t > longa) / len(tamanhos),
        "perguntas": sum(1 for f in todas if e_pergunta(f)) / len(todas),
        "sem_apoio": [c.numero for c in cenas if not apoio & {w for p in c.pontos for f in p.frases for w in palavras(f)}],
    }


def percentual(valor):
    return f"{100 * valor:.0f}%"


def conferir_parte(cenas, perfil=None):
    perfil = perfil or voz_perfil_dados.PERFIL
    medida = medidas(cenas, perfil)
    if not medida["frases"]:
        return []
    frase, parte = perfil["fala"]["frase"], perfil["parte"]
    achados = []
    if not frase["p25"] <= medida["mediana"] <= frase["p75"]:
        achados.append(Achado("parte", "perfil-mediana", f"mediana de {medida['mediana']:g} palavras por frase, fora da faixa dele de {frase['p25']} a {frase['p75']}"))
    if medida["longas"] > parte["longa_parte_max"]:
        achados.append(Achado("parte", "perfil-longas", f"{percentual(medida['longas'])} das frases acima de {frase['p90']} palavras (a fala dele tem 10%); o máximo de partida é {percentual(parte['longa_parte_max'])}"))
    if medida["perguntas"] < parte["pergunta_min"]:
        achados.append(Achado("parte", "perfil-pergunta", f"{percentual(medida['perguntas'])} das frases em pergunta, abaixo dos {percentual(parte['pergunta_min'])} de partida"))
    for numero in medida["sem_apoio"]:
        achados.append(Achado(f"c{numero}", "perfil-apoio", f"cena sem nenhuma palavra de apoio ({', '.join(parte['apoio'])})"))
    return achados


def vocabulario_fora(cenas, perfil=None):
    perfil = perfil or voz_perfil_dados.PERFIL
    conhecidas = set(perfil["vocabulario"])
    usadas = {w for _onde, frase in frases_de(cenas) for w in palavras(frase)}
    return sorted(w for w in usadas if w not in conhecidas and not w.isdigit())


def conferir_frases(cenas, perfil=None):
    return [a for onde, frase in frases_de(cenas) for a in trocas(onde, frase, perfil)] + exemplos_recusados(cenas, perfil)
