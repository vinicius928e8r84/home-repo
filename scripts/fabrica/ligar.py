import json
import sys
import tempfile
from datetime import datetime
from pathlib import Path

from scripts.fabrica import lista_local
from scripts.freios.de_fora import ler_lista
from scripts.freios.instalar import (
    Falha, chamadas_de_protecao, chamar, commitar, descrever, e_privado, preparar_pasta, protecao_atual, rodar,
)

CHAMADA = ".github/workflows/fabrica.yml"
MODELO = Path(__file__).with_name("chamada.yml")
CHECKS = ("Fábrica / Freios", "Fábrica / Auditoria de dependências")
PREFIXO = "fabrica/chamada-"
CORPO = (
    "## Summary\n\nLiga este repositório às travas do home-repo, pela etiqueta `{etiqueta}`. As travas não são copiadas: "
    "só este arquivo de chamada entra aqui.\n\n## Merge Danger\n\nAtenção: ALTA\n\nCategoria: freio\n\nSem issue\n"
)


def texto_da_chamada(etiqueta):
    return MODELO.read_text(encoding="utf-8").replace("@v0\n", f"@{etiqueta}\n")


def exigir_ligado(slug, lista):
    dados = lista["repos"].get(slug)
    if dados is None:
        raise Falha(f"{slug} não está em scripts/fabrica/lista.json: ponha-o lá, por PR, antes de ligar")
    if not dados["ligado"]:
        raise Falha(f"{slug} está desligado em scripts/fabrica/lista.json: mude \"ligado\" lá, por PR, antes de ligar")


def pr_aberta(slug, rodar_=rodar):
    prs = json.loads(rodar_(["gh", "pr", "list", "--repo", slug, "--state", "open", "--json", "headRefName,url"]) or "[]")
    return next((pr["url"] for pr in prs if pr["headRefName"].startswith(PREFIXO)), None)


def abrir_pr(slug, pasta, ramo, etiqueta):
    aberta = pr_aberta(slug)
    if aberta:
        return f"já há uma PR da fábrica aberta, nada foi empurrado: {aberta}"
    branch = PREFIXO + datetime.now().strftime("%Y%m%d%H%M%S")
    rodar(["git", "checkout", "-q", "-b", branch], cwd=pasta)
    commitar(pasta, f"Liga a fábrica do home-repo pela etiqueta {etiqueta}")
    rodar(["git", "push", "-q", "-u", "origin", branch], cwd=pasta)
    url = rodar(["gh", "pr", "create", "--repo", slug, "--base", ramo, "--head", branch, "--title",
                 "Liga a fábrica do home-repo", "--body", CORPO.format(etiqueta=etiqueta)], cwd=pasta)
    return (f"PR aberta: {url.strip()}. Se este repo exige o Registro da PR, faltam nela a seção Prova real e a revisão. "
            f"Rode de novo depois de mesclar, para proteger a {ramo}.")


def seguranca_ligada(slug, rodar_=rodar):
    dados = json.loads(rodar_(["gh", "api", f"repos/{slug}"])).get("security_and_analysis") or {}
    return all(dados.get(s, {}).get("status") == "enabled" for s in ("secret_scanning", "secret_scanning_push_protection"))


def protecao_que_falta(slug, ramo, rodar_=rodar):
    chamadas = chamadas_de_protecao(slug, ramo, protecao_atual(slug, ramo, rodar_), CHECKS)
    return chamadas[1:] if seguranca_ligada(slug, rodar_) else chamadas


def aviso_das_abertas(slug, rodar_=rodar):
    prs = json.loads(rodar_(["gh", "pr", "list", "--repo", slug, "--state", "open", "--limit", "100", "--json", "number"]) or "[]")
    if not prs:
        return ""
    numeros = ", ".join(str(pr["number"]) for pr in prs)
    return f"Aviso: estas PRs já abertas só rodam a fábrica depois de um commit novo ou de fechar e reabrir: {numeros}\n"


def proteger(slug, ramo, simular, saida):
    if e_privado(slug):
        saida.write(f"Aviso: {slug} é privado, e a conta Free não protege a {ramo} de repo privado: os checks só avisam.\n")
        return
    chamadas = protecao_que_falta(slug, ramo)
    if not chamadas:
        saida.write(f"em dia: a chamada e a proteção da {ramo} de {slug} já estão certas, nada mudou\n")
    for chamada in chamadas:
        if not simular:
            chamar(chamada)
        saida.write(("faria: " if simular else "feito: ") + descrever(chamada) + "\n")
    if chamadas:
        saida.write(aviso_das_abertas(slug))


def com_o_repo(slug, saida, fazer):
    publico = lista_local.achar(ler_lista()["repos"], slug)
    privado = None if publico else lista_local.achar(lista_local.ler()["repos"], slug)
    if publico is not None:
        exigir_ligado(slug, {"repos": {slug: publico}})
        return fazer(saida)
    if privado is None:
        raise Falha(f"esse repositório não está na lista pública nem na lista local ({lista_local.caminho()}): "
                    "se é privado, ponha-o só na lista local, nunca na pública")
    try:
        exigir_ligado(slug, {"repos": {slug: privado}})
        return fazer(lista_local.Mascarada(saida, slug))
    except Falha as erro:
        raise Falha(lista_local.esconder(str(erro), slug)) from None


def ligar(slug, etiqueta, simular=False, saida=sys.stdout):
    return com_o_repo(slug, saida, lambda saida_: _ligar(slug, etiqueta, simular, saida_))


def _ligar(slug, etiqueta, simular, saida):
    with tempfile.TemporaryDirectory() as temporaria:
        pasta = Path(temporaria) / "repo"
        ramo = preparar_pasta(slug, pasta, False)
        destino = pasta / CHAMADA
        novo = texto_da_chamada(etiqueta)
        if destino.exists() and destino.read_text(encoding="utf-8") == novo:
            return proteger(slug, ramo, simular, saida)
        if simular:
            saida.write(f"faria: uma PR em {slug} com {CHAMADA}\n")
            return None
        destino.parent.mkdir(parents=True, exist_ok=True)
        destino.write_text(novo, encoding="utf-8", newline="\n")
        saida.write(abrir_pr(slug, pasta, ramo, etiqueta) + "\n")
    return None
