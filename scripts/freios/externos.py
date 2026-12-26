import shutil
import subprocess
from pathlib import Path

from scripts.freios import lint_piora
from scripts.freios.contexto import Achado

ID = "externos"
TITULO = "As ferramentas de lint do repo (ruff, ESLint) passam quando estão configuradas"
CONSERTO = "Conserte o que a ferramenta aponta; a configuração dela fica no repositório."
LINHAS_DA_SAIDA = 25


def _configurada(ctx, ferramenta):
    return any((Path(ctx.raiz) / caminho).exists() for caminho in ferramenta["quando_existe"])


def _instalada(ctx, ferramenta):
    pasta = ferramenta.get("instalado_em")
    return pasta is None or (Path(ctx.raiz) / pasta).exists()


def _alvos(ctx, ferramenta):
    if ctx.execucao not in ("commit", "push"):
        return list(ferramenta["alvo_tudo"])
    extensoes = set(ferramenta["extensoes"])
    return [e.caminho for e in ctx.alvos if Path(e.caminho).suffix.lower() in extensoes]


def _texto_da_falha(ferramenta, resposta):
    saida = (resposta.stdout + b"\n" + resposta.stderr).decode("utf-8", errors="replace")
    linhas = [linha for linha in saida.splitlines() if linha.strip()]
    detalhe = "\n".join(linhas[:LINHAS_DA_SAIDA])
    if len(linhas) > LINHAS_DA_SAIDA:
        detalhe += f"\n... e mais {len(linhas) - LINHAS_DA_SAIDA} linhas (rode {ferramenta['nome']} para ver tudo)"
    return [Achado(ID, "", f"{ferramenta['nome']} falhou:\n{detalhe}")]


def _so_o_que_piorou(ctx, ferramenta, rodada, resposta):
    try:
        atuais = lint_piora.contar(ferramenta, resposta.stdout, ctx.raiz)
        achados, antigos = lint_piora.novos(ctx, ferramenta, rodada, atuais)
    except lint_piora.NaoMedi as erro:
        ctx.avisos.append(f"{ferramenta['nome']}: não medi a main ({erro}); sem isso nenhum aviso antigo pode ser perdoado")
        return _texto_da_falha(ferramenta, resposta)
    if antigos:
        ctx.avisos.append(f"{ferramenta['nome']}: {antigos} aviso(s) antigo(s) que a main já tinha, não cobrados")
    return [Achado(ID, arquivo, detalhe, linha) for arquivo, linha, detalhe in achados]


def _rodar(ctx, ferramenta, executavel, alvos):
    formato = ferramenta.get("formato_json", [])
    comando = [executavel, *ferramenta["comando"][1:], *formato]
    resposta = subprocess.run([*comando, *alvos], cwd=ctx.raiz, env=lint_piora.ambiente_de(ferramenta),
                              capture_output=True, check=False)
    if resposta.returncode == 0:
        return []
    if formato and resposta.returncode == 1:
        return _so_o_que_piorou(ctx, ferramenta, (comando, alvos), resposta)
    return _texto_da_falha(ferramenta, resposta)


def _verificar_ferramenta(ctx, ferramenta):
    if not _configurada(ctx, ferramenta):
        ctx.avisos.append(f"{ferramenta['nome']}: ainda sem configuração no repositório, pulado")
        return []
    if not _instalada(ctx, ferramenta):
        if ctx.execucao == "push" and _alvos(ctx, ferramenta):
            return [Achado(ID, "", f"{ferramenta['nome']} não está instalado nesta worktree; rode: {ferramenta['instalar']}")]
        ctx.avisos.append(f"{ferramenta['nome']}: dependências não instaladas, pulado (rode {ferramenta['instalar']})")
        return []
    alvos = _alvos(ctx, ferramenta)
    if not alvos:
        return []
    executavel = shutil.which(ferramenta["comando"][0])
    if executavel is None:
        detalhe = f"{ferramenta['nome']} está configurado mas o comando {ferramenta['comando'][0]} não foi encontrado"
        return [Achado(ID, "", detalhe)]
    return _rodar(ctx, ferramenta, executavel, alvos)


def verificar(ctx):
    achados = []
    for ferramenta in ctx.limites["ferramentas"]:
        achados += _verificar_ferramenta(ctx, ferramenta)
    return achados
