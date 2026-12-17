import unicodedata
from collections import Counter

from scripts.video import voz_regras as regras
from scripts.video.voz_texto import Achado, palavras, tem_sequencia


def _sem_acento(texto):
    return "".join(c for c in unicodedata.normalize("NFD", texto) if not unicodedata.combining(c)).strip().lower()


def _lista_de_textos(valor):
    return [item for item in valor if isinstance(item, str) and item.strip()] if isinstance(valor, list) else []


def _fortes(entrada, todas):
    fortes = _lista_de_textos(entrada.get("forte"))
    if not fortes:
        return ["sem palavra forte"]
    return [f"palavra forte '{forte}' não está na frase" for forte in fortes if not tem_sequencia(todas, palavras(forte))]


def _blocos(entrada, todas):
    blocos = _lista_de_textos(entrada.get("blocos"))
    if not blocos:
        return ["sem blocos de pensamento"]
    if palavras(" ".join(blocos)) != todas:
        return ["os blocos não cobrem a frase inteira, na ordem em que ela é dita"]
    return []


def _entre(entrada, campo, validos, nome):
    valor = entrada.get(campo)
    if not isinstance(valor, str) or not valor.strip():
        return [f"sem {nome}"]
    if _sem_acento(valor) not in validos:
        return [f"{nome} '{valor}' fora de {sorted(validos)}"]
    return []


def _ligacoes(entrada, todas):
    problemas = []
    for par in entrada.get("ligacoes") or []:
        junto = [p for texto in par for p in palavras(texto)] if isinstance(par, list) else []
        if len(junto) != 2 or not tem_sequencia(todas, junto):
            problemas.append(f"ligação {par} não são duas palavras seguidas da frase")
    return problemas


def _marcas_de_palco(entrada, todas, completa):
    marcas = (
        ("forte", _fortes(entrada, todas)),
        ("blocos", _blocos(entrada, todas)),
        ("entonacao", _entre(entrada, "entonacao", regras.ENTONACOES, "entonação")),
        ("intencao", _entre(entrada, "intencao", regras.INTENCOES, "intenção")),
    )
    return [defeito for campo, defeitos in marcas if completa or entrada.get(campo) not in (None, "", []) for defeito in defeitos]


def defeitos_da_prosodia(entrada, frase, completa=False):
    todas = palavras(frase)
    return _marcas_de_palco(entrada, todas, completa) + _ligacoes(entrada, todas)


def chave(frase):
    return " ".join(frase.split())


def _por_frase(entradas):
    return {chave(e.get("frase") or ""): e for e in entradas if isinstance(e, dict)}


def prosodia_do_ponto(onde, frases, entradas, completa=False):
    por_frase = _por_frase(entradas)
    achados = []
    for frase in frases:
        entrada = por_frase.get(chave(frase))
        defeitos = (["sem mapa de prosódia"] if completa else []) if entrada is None else defeitos_da_prosodia(entrada, frase, completa)
        achados += [Achado(onde, "prosodia", f"{defeito}: {frase}") for defeito in defeitos]
    return achados


def prosodia_sobrando(onde, frases, entradas):
    validas = {chave(frase) for frase in frases}
    achados = [Achado(onde, "prosodia", f"entrada do mapa de prosódia que não é um objeto: {e!r}") for e in entradas if not isinstance(e, dict)]
    chaves = [chave(e.get("frase") or "") for e in entradas if isinstance(e, dict)]
    achados += [
        Achado(onde, "prosodia", f"mapa de prosódia de frase que não está no roteiro: {chave}")
        for chave in dict.fromkeys(chaves)
        if chave not in validas
    ]
    achados += [
        Achado(onde, "prosodia", f"duas entradas de prosódia para a mesma frase: {chave}")
        for chave, vezes in Counter(chaves).items()
        if vezes > 1
    ]
    return achados


def _defeitos_do_termo(termo):
    if not isinstance(termo, dict):
        return [f"termo que não é um objeto: {termo!r}"]
    palavra = str(termo.get("word") or "").strip()
    saida = str(termo.get("saida_segura") or "").strip()
    defeitos = []
    if not termo.get("respell"):
        defeitos.append(f"termo '{palavra}' sem dica de pronúncia")
    if not saida:
        defeitos.append(f"termo '{palavra}' sem saída segura")
    elif tem_sequencia(palavras(saida), palavras(palavra)):
        defeitos.append(f"a saída segura de '{palavra}' usa o próprio termo: {saida}")
    return defeitos


def termos_do_ponto(onde, ponto):
    termos = (ponto.get("en") or {}).get("say") or []
    return [Achado(onde, "termo", defeito) for termo in termos for defeito in _defeitos_do_termo(termo)]
