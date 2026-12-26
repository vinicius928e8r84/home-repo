from collections import Counter
from typing import NamedTuple

from scripts.video import voz_regras as limites
from scripts.video.escrita import leitura, medidas, tabela

TIPOS = ("roteiro", "post", "pagina")


class Aviso(NamedTuple):
    onde: str
    regra: str
    detalhe: str
    frase: str
    porque: str
    melhor: str


class Resultado(NamedTuple):
    avisos: list
    aceitos: list
    n_frases: int
    idioma: str
    nivel: float | None


def _ligadas(regras, todas):
    return [r for r in regras if todas or not r.desligada]


def _da_frase(frase, idioma, regras):
    for regra in regras:
        if not regra.do_texto:
            for detalhe, melhor in regra.acusar(frase.texto, idioma):
                yield Aviso(frase.onde, regra.id, detalhe, frase.texto, regra.porque, melhor)


def _do_texto(frases, idioma, regras):
    textos = [f.texto for f in frases]
    for regra in regras:
        if regra.do_texto and textos:
            for n, detalhe, melhor in regra.acusar(frases if regra.ve_a_linha else textos, idioma):
                yield Aviso(frases[n].onde, regra.id, detalhe, textos[n], regra.porque, melhor)


def _excecao_errada(frase, conhecidas):
    for excecao in frase.excecoes:
        if excecao.solta:
            yield Aviso(excecao.onde, "excecao", "exceção fora da linha da frase", f"escrita-ok {excecao.regra}", "a exceção só vale na linha da frase que ela aceita", "ponha o comentário na mesma linha da frase")
        elif excecao.regra not in conhecidas:
            yield Aviso(excecao.onde, "excecao", f"a regra “{excecao.regra}” não existe", frase.texto, "exceção com nome errado não vale", f"use uma destas: {', '.join(sorted(conhecidas))}")
        elif not excecao.motivo:
            yield Aviso(excecao.onde, "excecao", "exceção sem motivo", frase.texto, "sem o motivo ninguém sabe se ainda vale", f"escrita-ok {excecao.regra}: o motivo")


def _motivo(aviso, frases):
    excecoes = [e for f in frases if (f.onde, f.texto) == (aviso.onde, aviso.frase) for e in f.excecoes]
    return next((e.motivo for e in excecoes if e.regra == aviso.regra and e.motivo and not e.solta), None)


def conferir(frases, idioma=None, regras=None, todas=False):
    frases, regras = list(frases), tabela.do_tipo("pagina") if regras is None else regras
    idioma = idioma or medidas.idioma_do_texto(" ".join(f.texto for f in frases))
    ligadas = _ligadas(regras, todas)
    achados = [a for f in frases for a in _da_frase(f, idioma, ligadas)] + list(_do_texto(frases, idioma, ligadas))
    com_motivo = [(a, _motivo(a, frases)) for a in achados]
    conhecidas = {r.id for r in regras}
    erradas = {(e.onde, e.detalhe): e for f in frases for e in _excecao_errada(f, conhecidas)}
    textos = [f.texto for f in frases]
    mede = sum(len(medidas.palavras(t)) for t in textos) >= limites.ESCRITA_LEITURA_A_PARTIR_DE
    return Resultado(
        [a for a, motivo in com_motivo if not motivo] + list(erradas.values()),
        [(a, motivo) for a, motivo in com_motivo if motivo],
        len(frases), idioma, medidas.nivel(textos, idioma) if mede else None,
    )


def linhas(resultado, titulo="escrita"):
    contagem = ", ".join(f"{regra} {n}" for regra, n in Counter(a.regra for a in resultado.avisos).most_common())
    saida = [
        f"{titulo}: {len(resultado.avisos)} avisos em {resultado.n_frases} frases ({resultado.idioma})" + (f": {contagem}" if contagem else "")
        + ("" if resultado.nivel is None else f"; leitura: {resultado.nivel:.1f} anos de escola") + "; só avisa, não barra",
    ]
    for aviso in resultado.avisos:
        saida += [f"  {aviso.onde}: [{aviso.regra}] {aviso.detalhe}", f"    frase: {aviso.frase}", f"    por quê: {aviso.porque}", f"    melhor: {aviso.melhor}"]
    return saida + [f"  {a.onde}: [{a.regra}] aceito pela exceção: {motivo}" for a, motivo in resultado.aceitos]


def do_texto(texto, tipo, onde=None, fora=()):
    frases = leitura.do_texto(texto, tipo=tipo)
    return conferir([f._replace(onde=f"{onde}, {f.onde}") for f in frases] if onde else frases, regras=[r._replace(desligada="não vale aqui") if r.id in fora else r for r in tabela.do_tipo(tipo)])
