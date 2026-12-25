import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path, PurePosixPath

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.coletor import filtro  # noqa: E402
from scripts.freios import segredo  # noqa: E402
from scripts.freios.contexto import carregar_json, casa, parece_binario  # noqa: E402

MIDIA = {".mp4", ".mov", ".mkv", ".webm", ".avi", ".mp3", ".m4a", ".wav", ".ogg", ".opus", ".aac", ".flac", ".jsonl"}
CAMINHO_VETADO = re.compile(
    r"senha|password|token|cookie|login|secret|credenc|terceiros|whatsapp|conversa|chat|bruto|filtrad"
    r"|autoconhecimento|sa[uú]de|fam[ií]lia|relacionamento|dinheiro|cliente",
    re.I,
)
SO_PONTEIRO = {"conversas/LEIA-ME.md"}
TETO_DE_BYTES = 2_000_000
CONFIG = "config.json"
LIBERADOS = "liberados.txt"


class Barrado(Exception):
    pass


def git(base, *args):
    feito = subprocess.run(["git", "-C", str(base), "-c", "core.quotepath=off", *args], capture_output=True, check=False)
    if feito.returncode != 0:
        raise Barrado(f"git {args[0]}: {feito.stderr.decode('utf-8', errors='replace').strip()}")
    return feito.stdout


def lista_de_terceiros(base):
    try:
        apontada = json.loads((base / CONFIG).read_text(encoding="utf-8"))["terceiros"]
        nomes = Path(apontada).expanduser().read_text(encoding="utf-8").splitlines()
    except (OSError, ValueError, KeyError) as erro:
        raise Barrado(f"sem a lista de terceiros ({CONFIG} -> terceiros) não há como conferir: {erro}") from erro
    if not any(nome.strip() for nome in nomes):
        raise Barrado("a lista de terceiros está vazia: não há como conferir")
    return nomes


def liberados(base):
    arquivo = base / LIBERADOS
    linhas = arquivo.read_text(encoding="utf-8").splitlines() if arquivo.is_file() else []
    return {tuple(linha.split("#")[0].split()) for linha in linhas if linha.split("#")[0].strip()}


def marca(linha):
    return hashlib.sha256(linha.strip().encode("utf-8")).hexdigest()[:16]


def pelo_caminho(caminho, dados):
    alvo = PurePosixPath(caminho)
    proibidos = carregar_json("limites.json")["segredo"]["arquivos_proibidos"]
    if any(casa(glob, caminho) for glob in proibidos):
        return "arquivo de segredo, chave ou sessão"
    if alvo.suffix.lower() in MIDIA:
        return "vídeo, áudio ou dado bruto"
    if caminho not in SO_PONTEIRO and CAMINHO_VETADO.search(caminho):
        return "caminho de assunto que não entra"
    return f"mais de {TETO_DE_BYTES} bytes" if len(dados) > TETO_DE_BYTES else None


def pelo_conteudo(caminho, dados, trocar, liberadas):
    if parece_binario(dados):
        return [f"{caminho}: {a.detalhe}" for a in segredo._achados_do_binario(caminho, dados)]
    achados = []
    for numero, linha in enumerate(dados.decode("utf-8", errors="replace").split("\n"), 1):
        if segredo.achar_na_linha(linha):
            achados.append(f"{caminho}:{numero}: parece segredo")
        elif trocar(linha) != linha and (caminho, marca(linha)) not in liberadas:
            achados.append(f"{caminho}:{numero}: nome de terceiro, telefone ou e-mail (marca {marca(linha)})")
    return achados


def conferir(base, itens):
    trocar = filtro.trocador(lista_de_terceiros(base))
    liberadas = liberados(base)
    achados = []
    for caminho, dados in itens:
        motivo = pelo_caminho(caminho, dados)
        achados += [f"{caminho}: {motivo}"] if motivo else pelo_conteudo(caminho, dados, trocar, liberadas)
    return achados


def do_commit(base):
    nomes = git(base, "diff", "--cached", "--name-only", "--diff-filter=ACMR", "-z").decode().split("\0")
    return [(nome, git(base, "cat-file", "blob", f":{nome}")) for nome in filter(None, nomes)]


def do_push(base):
    objetos = git(base, "rev-list", "--objects", "HEAD", "--not", "--remotes").decode().splitlines()
    itens = []
    for linha in objetos:
        sha, _, nome = linha.partition(" ")
        if nome and git(base, "cat-file", "-t", sha).strip() == b"blob":
            itens.append((nome, git(base, "cat-file", "blob", sha)))
    return itens


def e_privado(base):
    url = git(base, "remote", "get-url", "origin").decode().strip()
    achado = re.search(r"github\.com[:/]([^/]+)/(.+?)(?:\.git)?/?$", url)
    if not achado:
        return False
    feito = subprocess.run(["gh", "api", f"repos/{achado[1]}/{achado[2]}", "--jq", ".private"], capture_output=True, text=True, check=False)
    return feito.returncode == 0 and feito.stdout.strip() == "true"


def exigir_limpo(base, modo):
    if modo == "push" and not e_privado(base):
        raise Barrado("a API não confirmou que o remoto é privado: nada foi enviado")
    achados = conferir(base, do_commit(base) if modo == "commit" else do_push(base))
    if achados:
        raise Barrado("\n".join(["a trava do pessoal barrou:", *achados]))


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if len(argv) != 2 or argv[0] not in ("--commit", "--push"):
        print("uso: pessoal_trava.py --commit|--push <clone>", file=sys.stderr)
        return 2
    try:
        exigir_limpo(Path(argv[1]), argv[0][2:])
    except Barrado as erro:
        print(erro, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
