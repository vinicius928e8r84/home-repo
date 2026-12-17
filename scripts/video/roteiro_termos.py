import json
import re
from typing import NamedTuple

from scripts.video import roteiro_dados


class Achado(NamedTuple):
    onde: str
    regra: str
    detalhe: str


def tokens(texto):
    return re.findall(r"[a-z0-9]+", texto.lower().replace("’", "'").replace("'", ""))


def caule(token):
    return token[:-1] if len(token) > 3 and token.endswith("s") else token


def sequencia(texto):
    return tuple(caule(t) for t in tokens(texto))


def tem_sequencia(alvo, forma):
    return bool(forma) and any(alvo[i:i + len(forma)] == forma for i in range(len(alvo) - len(forma) + 1))


def contem(frase, formas):
    alvo = sequencia(frase)
    return any(tem_sequencia(alvo, sequencia(forma)) for forma in formas)


def frases_em_ordem(cenas):
    return [(cena.numero, ponto.onde, frase) for cena in cenas for ponto in cena.pontos for frase in ponto.frases]


def posicao_da_definicao(ordem, definicao):
    alvo = sequencia(definicao)
    return next((i for i, (_c, _o, frase) in enumerate(ordem) if sequencia(frase) == alvo), None)


def primeiro_uso(ordem, formas, definicoes_dos_outros=()):
    return next((i for i, (_c, _o, frase) in enumerate(ordem) if contem(frase, formas) and sequencia(frase) not in definicoes_dos_outros), None)


def definicoes_de(entradas, menos=None):
    return {sequencia(e["definicao"]) for e in entradas if isinstance(e.get("definicao"), str) and e is not menos}


def formas_do_termo(entrada):
    return [entrada["termo"], *entrada.get("formas", [])]


def ler_glossario(caminho):
    with open(caminho, encoding="utf-8") as arquivo:
        dados = json.load(arquivo)
    entradas = dados.get("termos") if isinstance(dados, dict) else None
    if not isinstance(entradas, list) or not all(isinstance(e, dict) and isinstance(e.get("termo"), str) for e in entradas):
        raise ValueError(f'{caminho} precisa ser {{"termos": [{{"termo": "...", "definicao": "a frase do roteiro"}}]}}')
    return entradas


def da_entrada(ordem, entrada, entradas=()):
    termo, formas = entrada["termo"], formas_do_termo(entrada)
    uso = primeiro_uso(ordem, formas, definicoes_de(entradas, entrada))
    if uso is None or entrada.get("ja_explicado") is True:
        return []
    definicao = entrada.get("definicao")
    posicao = posicao_da_definicao(ordem, definicao) if isinstance(definicao, str) else None
    if posicao is None:
        return [Achado(f"c{ordem[uso][0]}", "termo-sem-definicao", f"'{termo}' é usado em {ordem[uso][1]} e a frase que o define não está no roteiro")]
    if uso < posicao:
        return [Achado(f"c{ordem[uso][0]}", "termo-antes-da-definicao", f"'{termo}' aparece em {ordem[uso][1]} (cena {ordem[uso][0]}) antes da frase que o define, em {ordem[posicao][1]} (cena {ordem[posicao][0]})")]
    return []


def termos_fora_do_glossario(ordem, entradas):
    declarados = [forma for e in entradas for forma in formas_do_termo(e)]
    achados = []
    for nome in roteiro_dados.DADOS["nomes_do_curso"]:
        formas = nome["formas"]
        uso = primeiro_uso(ordem, formas)
        if uso is not None and not any(contem(f, declarados) for f in formas):
            achados.append(Achado(f"c{ordem[uso][0]}", "termo-fora-do-glossario", f"'{nome['termo']}' é usado em {ordem[uso][1]} (cena {ordem[uso][0]}) e não está no glossário da parte"))
    return achados


def conferir(cenas, entradas):
    ordem = frases_em_ordem(cenas)
    achados = [a for entrada in entradas for a in da_entrada(ordem, entrada, entradas)]
    return achados + termos_fora_do_glossario(ordem, entradas)
