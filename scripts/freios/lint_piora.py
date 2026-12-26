import json
import os
import subprocess
import tempfile
from pathlib import Path

from scripts.freios.git import git, ponto_de_comparacao

SEM_REGRA = "(erro de sintaxe)"
CODIGOS_DE_AVISO = (0, 1)


class NaoMedi(Exception):
    pass


def _relativo(caminho, raiz):
    try:
        return Path(caminho).resolve().relative_to(Path(raiz).resolve()).as_posix()
    except ValueError:
        return Path(caminho).as_posix()


def _itens(nome, dados):
    if nome == "eslint":
        return [(i["filePath"], m.get("ruleId") or SEM_REGRA, m["line"], m["message"]) for i in dados for m in i["messages"]]
    return [(i["filename"], i.get("code") or SEM_REGRA, i["location"]["row"], i["message"]) for i in dados]


def contar(ferramenta, saida, raiz):
    try:
        itens = _itens(ferramenta["nome"], json.loads(saida))
    except (ValueError, KeyError, TypeError) as erro:
        raise NaoMedi(f"a saída de {ferramenta['nome']} não veio em JSON ({type(erro).__name__})") from erro
    avisos = {}
    for arquivo, regra, linha, mensagem in itens:
        avisos.setdefault((_relativo(arquivo, raiz), regra), []).append((linha, mensagem))
    return avisos


def renomes_desde(raiz, ponto):
    saida = git(raiz, "diff", "-M", "--name-status", ponto).decode("utf-8", errors="replace")
    partes = [linha.split("\t") for linha in saida.splitlines()]
    return {p[2]: p[1] for p in partes if p[0].startswith("R") and len(p) == 3}


def _alvos_da_base(ctx, ponto, alvos, renomes):
    if alvos == ["."] or not alvos:
        return alvos
    existentes = set(git(ctx.raiz, "ls-tree", "-r", "--name-only", ponto).decode("utf-8", errors="replace").splitlines())
    return [a for a in (renomes.get(alvo, alvo) for alvo in alvos) if a in existentes]


def _extrair(raiz, ponto, destino):
    arquivo = subprocess.run(["git", "archive", ponto], cwd=raiz, capture_output=True, check=False)
    pronto = subprocess.run(["tar", "-x", "-C", destino], input=arquivo.stdout, capture_output=True, check=False)
    if arquivo.returncode != 0 or pronto.returncode != 0:
        raise NaoMedi(f"não consegui extrair {ponto[:7]}")


def ambiente_de(ferramenta):
    return {**os.environ, **ferramenta.get("ambiente", {})}


def medir_a_base(ctx, ferramenta, rodada):
    comando_base, alvos = rodada
    ponto = ponto_de_comparacao(ctx.raiz, ctx.base)
    if ponto is None:
        raise NaoMedi(f"{ctx.base} não existe aqui")
    alvos_da_base = _alvos_da_base(ctx, ponto, alvos, renomes_desde(ctx.raiz, ponto))
    if not alvos_da_base:
        return {}
    with tempfile.TemporaryDirectory(prefix="lint-base-") as pasta:
        _extrair(ctx.raiz, ponto, pasta)
        modulos = ferramenta.get("instalado_em")
        if modulos and not os.path.isabs(modulos) and (Path(ctx.raiz) / modulos).exists():
            (Path(pasta) / modulos).parent.mkdir(parents=True, exist_ok=True)
            (Path(pasta) / modulos).symlink_to((Path(ctx.raiz) / modulos).resolve())
        resposta = subprocess.run([*comando_base, *alvos_da_base], cwd=pasta, env=ambiente_de(ferramenta),
                                  capture_output=True, check=False)
        if resposta.returncode not in CODIGOS_DE_AVISO:
            raise NaoMedi(f"{ferramenta['nome']} não rodou na main ({ponto[:7]}), código {resposta.returncode}")
        return contar(ferramenta, resposta.stdout, pasta) if resposta.stdout.strip() else {}


def novos(ctx, ferramenta, rodada, atuais):
    ponto = ponto_de_comparacao(ctx.raiz, ctx.base)
    base = medir_a_base(ctx, ferramenta, rodada)
    renomes = renomes_desde(ctx.raiz, ponto)
    achados = []
    sobra = 0
    for (arquivo, regra), itens in sorted(atuais.items()):
        antes = len(base.get((renomes.get(arquivo, arquivo), regra), []))
        sobra += max(0, len(itens) - antes)
        if len(itens) > antes:
            linha, mensagem = itens[0]
            detalhe = f"{ferramenta['nome']}: {len(itens)} de {regra}, a main tinha {antes}: {mensagem}"
            achados.append((arquivo, linha, detalhe))
    return achados, sum(len(v) for v in atuais.values()) - sobra
