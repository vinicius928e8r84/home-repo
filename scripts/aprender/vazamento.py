import json
import re
import subprocess
import sys
from itertools import count
from pathlib import Path

from scripts.aprender import barrar, fontes
from scripts.coletor import filtro

PERSONA = Path.home() / "video-dados/persona"
MESA = Path.home() / "home-repo/state/crew/_mesa"
AREA = "scripts/aprender/"
BRUTOS = ("whatsapp", "ia", "lavish")
ENTRE_ASPAS = re.compile(r"\"([^\"\n]+)\"|'([^'\n]+)'|`([^`\n]+)`")
CURTOS = (2, 3)
SEQUENCIA = 4
MENOR_TRECHO = 8
DE_CODIGO = frozenset("=()[]{}")
MENOR_NOME = 4
MENSAGEM = "mensagem do commit"


def _git(*args):
    pedido = ["git", "-c", "core.quotepath=false", *args]
    return subprocess.run(pedido, capture_output=True, text=True, check=True, errors="replace").stdout


def _palavras(texto):
    return re.findall(r"\w+", filtro.dobrar(texto))


def _gramas(palavras, n):
    return (" ".join(palavras[i:i + n]) for i in range(len(palavras) - n + 1))


def sequencias(linha):
    yield from _gramas(_palavras(" ".join(t for t in linha.split() if "/" not in t)), SEQUENCIA)
    corrido = [] if DE_CODIGO & set(linha) else [linha]
    for pedaco in [*corrido, *("".join(achado) for achado in ENTRE_ASPAS.findall(linha))]:
        palavras = _palavras(pedaco)
        junto = " ".join(palavras)
        if len(palavras) in CURTOS and len(junto) >= MENOR_TRECHO and len(pedaco.split()) > 1:
            yield junto


def _textos(arquivo):
    if not arquivo.exists():
        return
    for linha in arquivo.read_text(encoding="utf-8", errors="ignore").split("\n"):
        if linha:
            registro = json.loads(linha)
            yield str(registro.get("texto") or registro.get("resposta") or "")


def mensagens(persona, mesa):
    for nome in BRUTOS:
        yield from _textos(persona / "bruto" / f"{nome}.jsonl")
    for arquivo in sorted(mesa.glob("*-do-dono.jsonl")):
        yield from _textos(arquivo)


def acrescidas(base):
    arquivo, numeros, cabecalho = "", count(), True
    for linha in _git("diff", "--cached", "-U0", "--no-color", "--no-ext-diff", base).split("\n"):
        if linha.startswith("diff --git "):
            cabecalho = True
        elif linha.startswith("@@"):
            numeros, cabecalho = count(int(re.search(r"\+(\d+)", linha)[1])), False
        elif cabecalho and linha.startswith("+++ "):
            arquivo = linha[6:]
        elif not cabecalho and linha.startswith("+"):
            yield arquivo, next(numeros), linha[1:]


def _da_mensagem(arquivo):
    for numero, linha in enumerate(arquivo.read_text(encoding="utf-8").split("\n"), 1):
        if linha.startswith("# ------------------------ >8"):
            return
        if not linha.startswith("#"):
            yield MENSAGEM, numero, linha


def _proibidos(persona):
    barrar.carregar(persona)
    proprios = json.loads((persona / barrar.LISTAS).read_text(encoding="utf-8")).get("das_conversas")
    if not proprios:
        raise barrar.SemListas(f"{barrar.LISTAS} sem das_conversas")
    nomes = {" ".join(_palavras(nome)) for nome in fontes.nomes(persona)}
    return {
        "vocabulário das conversas": [re.compile(termo) for termo in proprios],
        "nome de terceiro": [re.compile(rf"\b{re.escape(nome)}\b") for nome in nomes if len(nome) >= MENOR_NOME],
    }


def _nas_listas(linhas, persona):
    proibidos = _proibidos(persona)
    for arquivo, numero, texto in linhas:
        dobrado = filtro.dobrar(texto)
        yield from ((arquivo, numero, tipo) for tipo, padroes in proibidos.items() if any(p.search(dobrado) for p in padroes))


def _nas_mensagens(linhas, persona, mesa):
    procuradas = {}
    for arquivo, numero, texto in linhas:
        for sequencia in sequencias(texto):
            procuradas.setdefault(sequencia, []).append((arquivo, numero))
    tamanhos = {sequencia.count(" ") + 1 for sequencia in procuradas}
    reais, lidas = set(), 0
    for texto in mensagens(persona, mesa):
        palavras, lidas = _palavras(texto), lidas + 1
        for tamanho in tamanhos:
            reais.update(grama for grama in _gramas(palavras, tamanho) if grama in procuradas)
    if not lidas:
        raise barrar.SemListas("nenhuma mensagem real para comparar")
    for sequencia in reais:
        yield from ((*onde, "frase de mensagem real") for onde in procuradas[sequencia])


def _da_area():
    base = _git("merge-base", "HEAD", "origin/main").strip()
    return bool(_git("diff", "--cached", "--name-only", base, "--", AREA).strip())


def _base():
    juntando = Path(_git("rev-parse", "--git-path", "MERGE_HEAD").strip()).exists()
    return "MERGE_HEAD" if juntando else "HEAD"


def main(argumentos=None, persona=PERSONA, mesa=MESA):
    mensagem = Path((argumentos or sys.argv[1:])[0])
    if not persona.exists():
        print("vazamento: sem a pasta privada nesta máquina; nada foi comparado", file=sys.stderr)
        return 0
    if not _da_area():
        return 0
    linhas = [*acrescidas(_base()), *_da_mensagem(mensagem)]
    achados = sorted({*_nas_mensagens(linhas, persona, mesa), *_nas_listas(linhas, persona)})
    for arquivo, numero, tipo in achados:
        print(f"vazamento: {arquivo}:{numero}: {tipo}", file=sys.stderr)
    if achados:
        print("commit recusado: reescreva as linhas apontadas; o repositório é público", file=sys.stderr)
    return 1 if achados else 0


if __name__ == "__main__":
    sys.exit(main())
