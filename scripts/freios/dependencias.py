import argparse
import hashlib
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

PASTA = Path("scripts/freios")
LISTAS = ("package.json", "package-lock.json")
IGNORAR = "/scripts/freios/node_modules"
PRAZO_SEGUNDOS = 300
NPM = ("npm", "ci", "--ignore-scripts", "--no-audit", "--no-fund")


class NaoInstalou(Exception):
    pass


def rodar(comando, cwd):
    try:
        resposta = subprocess.run(comando, cwd=cwd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=PRAZO_SEGUNDOS, check=False)
    except subprocess.TimeoutExpired as erro:
        raise NaoInstalou(f"{' '.join(comando[:2])} passou de {PRAZO_SEGUNDOS} s e foi parado") from erro
    except OSError as erro:
        raise NaoInstalou(f"{comando[0]}: {erro}") from erro
    if resposta.returncode:
        raise NaoInstalou(f"{' '.join(comando[:2])} falhou: {(resposta.stderr or resposta.stdout).strip()[-400:]}")
    return resposta.stdout


def pasta_comum(arvore):
    return Path(rodar(["git", "rev-parse", "--path-format=absolute", "--git-common-dir"], arvore).strip())


def ignorar(comum):
    arquivo = comum / "info" / "exclude"
    arquivo.parent.mkdir(exist_ok=True)
    texto = arquivo.read_text(encoding="utf-8") if arquivo.exists() else ""
    if IGNORAR not in texto.splitlines():
        with arquivo.open("a", encoding="utf-8") as f:
            f.write(("" if not texto or texto.endswith("\n") else "\n") + IGNORAR + "\n")


def permitir(pasta, modo):
    for atual, _, _ in os.walk(pasta):
        os.chmod(atual, modo)


def apagar(rascunho):
    if rascunho.is_dir():
        permitir(rascunho, 0o755)
        shutil.rmtree(rascunho, ignore_errors=True)


def instalar(origem, comum, npm):
    marca = hashlib.sha256(b"\0".join((origem / nome).read_bytes() for nome in LISTAS)).hexdigest()[:16]
    destino = comum / "freios-dependencias" / marca
    if destino.is_dir():
        return destino / "node_modules"
    destino.parent.mkdir(exist_ok=True)
    rascunho = Path(tempfile.mkdtemp(prefix="instalando-", dir=destino.parent))
    try:
        for nome in LISTAS:
            shutil.copy(origem / nome, rascunho / nome)
        rodar(list(npm), rascunho)
        if not (rascunho / "node_modules").is_dir():
            raise NaoInstalou("o npm terminou sem criar node_modules")
        permitir(rascunho / "node_modules", 0o555)
        try:
            rascunho.rename(destino)
        except OSError:
            if not destino.is_dir():
                raise
    finally:
        apagar(rascunho)
    return destino / "node_modules"


def ligar(arvore, npm=NPM):
    origem = Path(arvore) / PASTA
    if not all((origem / nome).is_file() for nome in LISTAS):
        return "não usa os freios"
    atalho = origem / "node_modules"
    if atalho.is_dir() and not atalho.is_symlink():
        return "já tinha a própria instalação"
    comum = pasta_comum(arvore)
    instalado = instalar(origem, comum, npm)
    ignorar(comum)
    if atalho.is_symlink() and Path(os.readlink(atalho)) == instalado:
        return "já estava ligada"
    novo = origem / f".node_modules-{os.getpid()}"
    novo.symlink_to(instalado, target_is_directory=True)
    try:
        novo.replace(atalho)
    finally:
        novo.unlink(missing_ok=True)
    return "ligada"


def ligar_ou_avisar(arvore, npm=NPM):
    try:
        return True, ligar(arvore, npm)
    except (NaoInstalou, OSError) as erro:
        return False, f"FALHOU: {erro} (sem atalho nesta máquina, rode npm ci --prefix scripts/freios)"


def arvores(raiz):
    linhas = rodar(["git", "worktree", "list", "--porcelain"], raiz).splitlines()
    caminhos = [linha.removeprefix("worktree ") for linha in linhas if linha.startswith("worktree ")]
    return [caminho for caminho in caminhos if Path(caminho).is_dir()]


def main(argv=None):
    parser = argparse.ArgumentParser(description="Liga esta worktree à instalação única do ESLint dos freios, que é só leitura: um npm ci pelo atalho apagaria a de todas.")
    parser.add_argument("--todas", action="store_true", help="liga todas as worktrees deste clone; não mexe em quem já tem")
    args = parser.parse_args(argv)
    raiz = Path(__file__).resolve().parents[2]
    certo = True
    for arvore in arvores(raiz) if args.todas else [raiz]:
        deu, texto = ligar_ou_avisar(arvore)
        certo = certo and deu
        print(f"{Path(arvore).name}: {texto}")
    return 0 if certo else 1


if __name__ == "__main__":
    sys.exit(main())
