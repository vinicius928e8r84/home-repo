import os
import subprocess
import tempfile
from collections import Counter
from dataclasses import replace
from pathlib import Path

from scripts.freios.catraca import agrupar
from scripts.freios.contexto import Configuracao, Contexto, Selecao
from scripts.freios.git import entradas_da_ref, leitor_do_indice, ponto_de_comparacao
from scripts.freios.lint_piora import renomes_desde

POR_ARQUIVO = ("funcoes", "segredo", "binario")
DO_REPOSITORIO = ("skills", "links", "orcamento")
COM_MEDIDA = ("funcoes", "orcamento")
COBRADAS = POR_ARQUIVO + DO_REPOSITORIO


def vale_para(ctx, verificacao):
    return bool(ctx.limites.get("so_erro_novo")) and verificacao.ID in COBRADAS


def extrair(raiz, ponto, destino):
    pasta = Path(destino) / "arvore"
    pasta.mkdir()
    ambiente = {**os.environ, "GIT_INDEX_FILE": str(Path(destino) / "indice")}
    for comando in (["read-tree", ponto], ["checkout-index", "-a", "-f", f"--prefix={pasta}/"]):
        subprocess.run(["git", *comando], cwd=raiz, env=ambiente, capture_output=True, check=True)
    return pasta


def contexto_do_ponto(ctx, universo, alvos, pasta):
    configuracao = Configuracao(ctx.limites, ctx.excecoes, ctx.base, ctx.execucao)
    contexto = Contexto(ctx.raiz, Selecao(universo, alvos), leitor_do_indice(ctx.raiz), configuracao)
    contexto.raiz = pasta
    return contexto


def achados_antigos(ctx, verificacao, ponto):
    universo = entradas_da_ref(ctx.raiz, ponto)
    if verificacao.ID in POR_ARQUIVO:
        agora = {(e.caminho, e.sha) for e in ctx.universo}
        alvos = [e for e in universo if (e.caminho, e.sha) not in agora]
        base = contexto_do_ponto(ctx, universo, alvos, None)
        return base, verificacao.verificar(base)
    with tempfile.TemporaryDirectory() as temporaria:
        base = contexto_do_ponto(ctx, universo, universo, extrair(ctx.raiz, ponto, temporaria))
        return base, verificacao.verificar(base)


def linha_do_achado(ctx, achado):
    entrada = ctx.arquivos.get(achado.arquivo)
    texto = ctx.texto(entrada) if entrada and achado.linha else None
    return texto.split("\n")[achado.linha - 1].strip() if texto else ""


def identidade(ctx, verificacao, achado, renomes):
    arquivo = renomes.get(achado.arquivo, achado.arquivo)
    if verificacao.ID == "segredo":
        return arquivo, achado.detalhe, linha_do_achado(ctx, achado) or ctx.arquivos[achado.arquivo].sha
    return arquivo, achado.detalhe


def _sobram(novos, antigos):
    saldo = Counter(antigos)
    falhas = []
    for chave, achado in novos:
        if saldo[chave] > 0:
            saldo[chave] -= 1
        else:
            falhas.append(achado)
    return falhas


def _medidas(item):
    return sorted((a.medida for a in item["achados"]), reverse=True)


def _julgar(item, antigas, ponto):
    if len(item["achados"]) > len(antigas):
        return item["achados"]
    piores = [(agora, antes) for agora, antes in zip(_medidas(item), antigas, strict=False) if agora > antes]
    if not piores:
        return []
    primeiro = item["achados"][0]
    detalhe = f"{primeiro.detalhe}; piorou: {piores[0][0]} contra {piores[0][1]} na main ({ponto})"
    return [replace(primeiro, detalhe=detalhe)]


def _medida_piorou(achados, antigos, renomes, ponto):
    tetos = {chave: _medidas(item) for chave, item in agrupar(antigos).items()}
    falhas = []
    for chave, item in agrupar(achados).items():
        arquivo = item["achados"][0].arquivo
        antiga = chave.replace(arquivo, renomes.get(arquivo, arquivo), 1)
        falhas += _julgar(item, tetos.get(antiga, []), ponto[:7])
    return falhas


def aplicar(ctx, verificacao, achados):
    ponto = ponto_de_comparacao(ctx.raiz, ctx.base)
    if ponto is None:
        ctx.avisos.append(f"{ctx.base} não existe aqui: sem comparar com a main, todo achado reprova")
        return achados, 0
    mexidos = achados
    if verificacao.ID in POR_ARQUIVO:
        na_base = {(e.caminho, e.sha) for e in entradas_da_ref(ctx.raiz, ponto)}
        mexidos = [a for a in achados if (a.arquivo, ctx.arquivos[a.arquivo].sha) not in na_base]
    if not mexidos:
        return [], len(achados)
    base, antigos = achados_antigos(ctx, verificacao, ponto)
    renomes = renomes_desde(ctx.raiz, ponto)
    if verificacao.ID in COM_MEDIDA:
        falhas = _medida_piorou(mexidos, antigos, renomes, ponto)
    else:
        falhas = _sobram([(identidade(ctx, verificacao, a, renomes), a) for a in mexidos],
                         [identidade(base, verificacao, a, {}) for a in antigos])
    return falhas, len(achados) - len(falhas)
