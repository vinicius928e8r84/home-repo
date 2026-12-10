import argparse
import contextlib
import io
import os
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass, field
from pathlib import Path

from scripts.freios import registrar_na_pr, saida_utf8
from scripts.freios.github_api import Cliente, ErroDoGitHub

PASSOU = "passou"
FALHOU = "falhou"
PROXIMO = "próximo lote"
PC = "PC: próximo lote"
SAIDA_DO_PC = 3
RECUSA = "Nada foi publicado"
ROTEIROS = Path("scripts/prova/roteiros")
LINHAS_DA_SAIDA = 30
TENTATIVAS = 3
ESPERA = 20
DESCRICAO = (
    "Prova em lote: cria um branch a partir da origin/main, mescla o head exato de cada PR (o que o GitHub diz "
    "agora), roda numa só árvore o trecho de prova de cada uma (<roteiros>/<PR>.sh, com bash, na raiz do lote) "
    "e publica o resultado por PR, no head exato, pelo registrador (python -m scripts.freios.registrar_na_pr): "
    f"{registrar_na_pr.FRASE} para o trecho que saiu com 0, BLOQUEADA com o motivo para o que falhou. "
    f"Saída {SAIDA_DO_PC} do trecho quer dizer que só o PC prova (a última linha diz o que falta). "
    "A PR que conflita com o lote, ou cujo head muda no meio, fica para o próximo lote. "
    "Sem --publicar é um ensaio."
)


@dataclass
class Item:
    pr: str
    head: str = ""
    resultado: str = ""
    motivo: str = ""
    saida: str = ""
    segundos: int = 0
    publicacao: str = ""


@dataclass
class Lote:
    raiz: Path
    pasta: Path
    branch: str
    base: str = ""
    itens: list = field(default_factory=list)

    @property
    def arvore(self):
        return self.pasta / "arvore"


def numeros(texto):
    partes = [parte.strip().lstrip("#") for parte in texto.split(",") if parte.strip()]
    if not partes or not all(parte.isdigit() for parte in partes):
        raise argparse.ArgumentTypeError(f"--prs pede números separados por vírgula (144,132); veio \"{texto}\"")
    return list(dict.fromkeys(partes))


def ler_argumentos(argv):
    analisador = argparse.ArgumentParser(prog="python -m scripts.prova_em_lote", description=DESCRICAO)
    analisador.add_argument("--prs", required=True, type=numeros, help="as PRs do lote, na ordem do merge: 144,132")
    analisador.add_argument("--roteiros", help=f"pasta dos trechos <PR>.sh; padrão: {ROTEIROS} da árvore do lote")
    analisador.add_argument("--pasta", help="onde montar o lote (a árvore e os logs); padrão: uma pasta temporária")
    analisador.add_argument("--tempo", type=int, default=1800, help="segundos de cada trecho; padrão: 1800")
    analisador.add_argument("--repo", help="<dono/repo>; padrão: GITHUB_REPOSITORY ou o origin")
    analisador.add_argument("--publicar", action="store_true", help="escreve a prova no corpo de cada PR")
    return analisador.parse_args(argv)


def git(pasta, *args):
    return subprocess.run(["git", "-C", str(pasta), *args], capture_output=True, text=True, check=False)


def git_ou_erro(pasta, *args):
    feito = git(pasta, *args)
    if feito.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)} falhou: {(feito.stderr or feito.stdout).strip()}")
    return feito.stdout.strip()


def para_o_proximo(item, motivo):
    item.resultado, item.motivo = PROXIMO, motivo


def buscar_heads(cliente, raiz, itens):
    git_ou_erro(raiz, "fetch", "-q", "origin", "+refs/heads/main:refs/remotes/origin/main")
    for item in itens:
        item.head = cliente.pedir("GET", f"pulls/{item.pr}")["head"]["sha"].lower()
        ref = f"refs/lote-prova/{item.pr}"
        git_ou_erro(raiz, "fetch", "-q", "origin", f"+refs/pull/{item.pr}/head:{ref}")
        no_git = git_ou_erro(raiz, "rev-parse", ref)
        if no_git != item.head:
            para_o_proximo(item, f"o head no git ({no_git}) não é o da PR no GitHub ({item.head}): um commit chegou no meio")


def mesclar(lote, item):
    feito = git(lote.arvore, "merge", "--no-ff", "--no-edit", "-m", f"lote: #{item.pr} no head {item.head}", item.head)
    if feito.returncode == 0:
        return
    conflitos = git(lote.arvore, "diff", "--name-only", "--diff-filter=U").stdout.split()
    git(lote.arvore, "merge", "--abort")
    para_o_proximo(item, "conflita com o lote em " + (", ".join(conflitos) or (feito.stdout + feito.stderr).strip()))


def montar(lote):
    git_ou_erro(lote.raiz, "worktree", "add", "-q", "-b", lote.branch, str(lote.arvore), "origin/main")
    lote.base = git_ou_erro(lote.arvore, "rev-parse", "HEAD")
    for item in lote.itens:
        if not item.resultado:
            mesclar(lote, item)


def roteiro_de(args, lote, item):
    pasta = Path(args.roteiros).resolve() if args.roteiros else lote.arvore / ROTEIROS
    return pasta / f"{item.pr}.sh"


def classificar(item, codigo, ultima):
    if codigo == 0:
        item.resultado, item.motivo = PASSOU, ""
    elif codigo == SAIDA_DO_PC:
        item.resultado, item.motivo = PC, ultima or "o trecho diz que só o PC prova"
    else:
        item.resultado, item.motivo = FALHOU, f"saída {codigo}: {ultima}" if ultima else f"saída {codigo}"


def executar_trecho(args, lote, item, roteiro):
    env = {**os.environ, "LOTE_PR": item.pr, "LOTE_HEAD": item.head, "LOTE_BASE": lote.base}
    inicio = time.monotonic()
    try:
        feito = subprocess.run(["bash", str(roteiro)], cwd=lote.arvore, env=env, capture_output=True, text=True, timeout=args.tempo)
        codigo, texto = feito.returncode, feito.stdout + feito.stderr
    except subprocess.TimeoutExpired as erro:
        codigo, texto = 124, f"{erro.stdout or ''}\npassou de {args.tempo} s"
    item.segundos = round(time.monotonic() - inicio)
    (lote.pasta / f"{item.pr}.log").write_text(texto, encoding="utf-8")
    return codigo, [linha for linha in texto.splitlines() if linha.strip()]


def rodar_trecho(args, lote, item):
    roteiro = roteiro_de(args, lote, item)
    if not roteiro.is_file():
        item.resultado, item.motivo = FALHOU, f"sem roteiro em {roteiro}"
        return
    print(f"== #{item.pr}: bash {roteiro}", flush=True)
    codigo, linhas = executar_trecho(args, lote, item, roteiro)
    item.saida = "\n".join(linhas[-LINHAS_DA_SAIDA:])
    classificar(item, codigo, linhas[-1].strip() if linhas else "")
    print(f"   {item.resultado} em {item.segundos} s {item.motivo}".rstrip(), flush=True)


def descricao_do_lote(lote):
    mesclados = " + ".join(f"#{item.pr} {item.head}" for item in lote.itens if item.resultado != PROXIMO)
    return f"Lote `{lote.branch}`: origin/main {lote.base} + {mesclados}."


def nota_de(lote, item, roteiro):
    cabeca = {PASSOU: [], FALHOU: [f"BLOQUEADA: {item.motivo}", ""], PC: [f"{PC}: {item.motivo}", ""]}[item.resultado]
    linhas = [
        *cabeca,
        "Prova em lote, uma corrida só para todas as PRs (python -m scripts.prova_em_lote).",
        descricao_do_lote(lote),
        f"Trecho desta PR: `bash {roteiro}` na árvore do lote, {item.segundos} s.",
    ]
    if item.saida:
        linhas += ["", "Últimas linhas do trecho:", "", *("    " + linha for linha in item.saida.splitlines())]
    return "\n".join(linhas)


def registrar(cliente, pedidos, nota):
    falhas = ""
    for tentativa in range(1, TENTATIVAS + 1):
        saida = io.StringIO()
        try:
            with contextlib.redirect_stdout(saida):
                registrar_na_pr.executar(cliente, pedidos, nota)
            return falhas + saida.getvalue(), RECUSA not in saida.getvalue()
        except ErroDoGitHub as erro:
            falhas += f"{saida.getvalue()}✗ {erro} (tentativa {tentativa} de {TENTATIVAS})\n"
            time.sleep(ESPERA * tentativa if tentativa < TENTATIVAS else 0)
    return falhas, False


def publicar(cliente, args, lote, item):
    cobertura = "total" if item.resultado == PASSOU else "parcial"
    argv = ["prova", "--pr", item.pr, "--head", item.head, "--cobertura", cobertura]
    pedidos = registrar_na_pr.ler_argumentos(argv + (["--publicar"] if args.publicar else []))
    nota = nota_de(lote, item, roteiro_de(args, lote, item).name)
    texto, aceita = registrar(cliente, pedidos, nota)
    print(texto, flush=True)
    item.publicacao = "recusada" if not aceita else ("publicada" if args.publicar else "ensaio")


def tabela(itens):
    linhas = ["| PR | head | resultado | motivo | publicação |", "| --- | --- | --- | --- | --- |"]
    linhas += [f"| #{item.pr} | {item.head} | {item.resultado} | {item.motivo} | {item.publicacao or '-'} |" for item in itens]
    return "\n".join(linhas)


def novo_lote(args, raiz):
    pasta = Path(args.pasta).resolve() if args.pasta else Path(tempfile.mkdtemp(prefix="lote-prova-"))
    pasta.mkdir(parents=True, exist_ok=True)
    branch = f"lote/prova-{'-'.join(args.prs)}-{time.strftime('%Y%m%dT%H%M%S')}"
    return Lote(Path(raiz).resolve(), pasta, branch, itens=[Item(pr) for pr in args.prs])


def executar_lote(cliente, args, raiz):
    lote = novo_lote(args, raiz)
    itens = lote.itens
    buscar_heads(cliente, lote.raiz, itens)
    montar(lote)
    print(descricao_do_lote(lote), flush=True)
    para_rodar = [item for item in itens if item.resultado != PROXIMO]
    for item in para_rodar:
        rodar_trecho(args, lote, item)
    for item in para_rodar:
        publicar(cliente, args, lote, item)
    print(f"Árvore do lote: {lote.arvore} (logs em {lote.pasta}); para apagar: "
          f"git worktree remove --force {lote.arvore} && git branch -D {lote.branch}\n\n{tabela(itens)}")
    tudo_certo = all(item.resultado == PASSOU and item.publicacao != "recusada" for item in itens)
    return (0 if tudo_certo else 1), itens


def main(argv, env):
    args = ler_argumentos(argv)
    repo = args.repo or env.get("GITHUB_REPOSITORY") or registrar_na_pr.repositorio_do_origin()
    if not repo:
        print("não sei qual é o repositório: passe --repo <dono/repo> ou defina GITHUB_REPOSITORY")
        return 2
    try:
        codigo, _ = executar_lote(Cliente({**env, "GITHUB_REPOSITORY": repo}), args, Path.cwd())
    except (ErroDoGitHub, RuntimeError, OSError) as erro:
        print(f"✗ {erro}")
        return 2
    return codigo


if __name__ == "__main__":
    saida_utf8.configurar()
    sys.exit(main(sys.argv[1:], dict(os.environ)))
