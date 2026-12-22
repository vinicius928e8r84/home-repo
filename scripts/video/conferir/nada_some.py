import math
from dataclasses import dataclass, field
from typing import Callable

from scripts.video import regras
from scripts.video.conferir.base import LIMITES, mmss
from scripts.video.roteiro import formas_do_texto

GRUPO = "aprovado"
TRAVA = "nada-some"
NOME_DO_LEITOR = "aprovado.json: toda entrada tem fonte que existe e as falas da edição aprovada estão congeladas"
NOME_DAS_FALAS = "nada some: toda fala da edição aprovada está no vídeo, ou foi removida pelo dono"
NOME_DAS_SOLTAS = "nada some: toda fala solta aprovada está no vídeo, ou foi removida pelo dono"


@dataclass
class Fluxo:
    formas: list
    inicios: list
    indice: dict

    @classmethod
    def do_ouvido(cls, ouvido):
        pares = [(forma, p["inicio"]) for p in ouvido["palavras"] for forma in formas_do_texto(p["palavra"])]
        formas = [f for f, _ in pares]
        return cls(formas, [t for _, t in pares], indice_dos_trios(formas))


@dataclass
class Lista:
    entradas: list
    nome: str
    rotulo: Callable
    ouvidas: dict = field(default_factory=dict)


def trios(formas):
    return [tuple(formas[i:i + 3]) for i in range(len(formas) - 2)]


def indice_dos_trios(fluxo):
    achados = {}
    for posicao, trio in enumerate(trios(fluxo)):
        achados.setdefault(trio, []).append(posicao)
    return achados


def sequencia_inteira(alvo, fluxo):
    n = len(alvo)
    for i in range(len(fluxo) - n + 1):
        if fluxo[i:i + n] == alvo:
            return 1.0, i
    return 0.0, None


def melhor_janela(alvo, indice, largura):
    pedidos = list(dict.fromkeys(trios(alvo)))
    posicoes = sorted((i, t) for t in pedidos for i in indice.get(t, ()))
    melhor = (0.0, None)
    for k, (inicio, _) in enumerate(posicoes):
        dentro = {t for i, t in posicoes[k:] if i < inicio + largura}
        fracao = len(dentro) / len(pedidos)
        if fracao > melhor[0]:
            melhor = (fracao, inicio)
    return melhor


def presenca(alvo, fluxo):
    lim = LIMITES["nada_some"]
    if len(alvo) <= lim["palavras_curtas"]:
        return sequencia_inteira(alvo, fluxo.formas)
    largura = max(lim["janela_minima"], math.ceil(lim["janela_vezes"] * len(alvo)))
    return melhor_janela(alvo, fluxo.indice, largura)


def presenca_da_entrada(lista, entrada, alvo, fluxo):
    primeira = presenca(alvo, fluxo)
    ouvida = formas_do_texto(str((lista.ouvidas.get(str(entrada.get("id"))) or {}).get("texto") or ""))
    segunda = presenca(ouvida, fluxo) if ouvida else (0.0, None)
    return segunda if segunda[0] > primeira[0] else primeira


def onde_na_edicao(fala):
    return f"{mmss(fala['de'])} no corte aprovado" if isinstance(fala.get("de"), (int, float)) else "sem tempo no corte aprovado"


def onde_da_solta(solta):
    original = solta.get("original") or {}
    return f"{mmss(original['de'])} no original" if isinstance(original.get("de"), (int, float)) else "sem tempo no original"


def rotulo_da_fala(fala):
    return f"fala {fala.get('n')} ({onde_na_edicao(fala)})"


def rotulo_da_solta(solta):
    return f"solta {solta.get('id')} (cena {solta.get('cena')}, {onde_da_solta(solta)})"


def chave_da_entrada(lista, entrada):
    return f"{lista}/{entrada.get('n') if lista == 'falas' else entrada.get('id')}"


def achado_de_ausente(entrada, rotulo, resultado):
    fracao, perto = resultado
    minimo = LIMITES["nada_some"]["trios_minimos"]
    return f"{rotulo}: “{entrada['texto']}” — só {fracao:.0%} dos trios no vídeo (mínimo {minimo:.0%}){perto}"


def ausentes(lista, removidos, fluxo):
    minimo = LIMITES["nada_some"]["trios_minimos"]
    achados, conferidas, removidas = [], 0, 0
    for entrada in lista.entradas:
        alvo = formas_do_texto(str(entrada.get("texto") or ""))
        if not alvo:
            continue
        fracao, onde = presenca_da_entrada(lista, entrada, alvo, fluxo)
        if fracao >= minimo:
            conferidas += 1
        elif chave_da_entrada(lista.nome, entrada) in removidos:
            removidas += 1
        else:
            perto = f"; o mais parecido está perto de {mmss(fluxo.inicios[onde])}" if onde is not None else ""
            achados.append(achado_de_ausente(entrada, lista.rotulo(entrada), (fracao, perto)))
    return achados, conferidas, removidas


def texto_do_ok(conferidas, removidas, de_onde):
    sobra = f", {removidas} removida(s) pelo dono em remocoes" if removidas else ""
    minimo = LIMITES["nada_some"]["trios_minimos"]
    return f"as {conferidas} falas {de_onde} estão no vídeo (mínimo {minimo:.0%} dos trios){sobra}"


def experimental():
    return regras.experimental(TRAVA)


def conferir_lista(c, lista, removidos, fluxo):
    achados, conferidas, removidas = ausentes(lista, removidos, fluxo)
    nome = NOME_DAS_FALAS if lista.nome == "falas" else NOME_DAS_SOLTAS
    de_onde = "da edição aprovada" if lista.nome == "falas" else "soltas aprovadas"
    registrar = c.rel.trava_experimental if experimental() else c.rel.trava
    registrar(GRUPO, nome, achados, texto_do_ok(conferidas, removidas, de_onde))


def conferir_leitor(c, aprovado):
    c.rel.trava(GRUPO, NOME_DO_LEITOR, aprovado.problemas, "toda entrada do aprovado.json tem fonte que existe, e as falas da edição aprovada estão congeladas")


def conferir_nada_some(c, ouvido, aprovado):
    conferir_leitor(c, aprovado)
    conferir_listas(c, ouvido, aprovado)


def conferir_listas(c, ouvido, aprovado):
    fluxo, removidos = Fluxo.do_ouvido(ouvido), aprovado.removidos()
    if aprovado.falas:
        conferir_lista(c, Lista(aprovado.falas, "falas", rotulo_da_fala), removidos, fluxo)
    else:
        c.rel.sem_medida(GRUPO, NOME_DAS_FALAS, "as falas da edição aprovada ainda não estão congeladas (conferir --congelar)")
    conferir_lista(c, Lista(aprovado.soltas, "soltas", rotulo_da_solta, aprovado.ouvidas), removidos, fluxo)
