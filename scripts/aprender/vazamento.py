import json
import os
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
CORTE = "# ------------------------ >8"
DESLIGAR = "falso positivo? só este commit sem a trava: git -c aprender.travaVazamento=false commit"


def _git(*args):
    pedido = ["git", "-c", "core.quotepath=false", *args]
    return subprocess.run(pedido, capture_output=True, text=True, check=True, errors="replace").stdout


def _palavras(texto):
    return re.findall(r"\w+", filtro.dobrar(texto))


def _gramas(palavras, n):
    return (" ".join(palavras[i:i + n]) for i in range(len(palavras) - n + 1))


def _so_contagem(sequencia):
    return all(len(palavra) == 1 and palavra.isdigit() for palavra in sequencia.split())


def sequencias(linha):
    inteira = _gramas(_palavras(" ".join(t for t in linha.split() if "/" not in t)), SEQUENCIA)
    yield from (sequencia for sequencia in inteira if not _so_contagem(sequencia))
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
        try:
            registro = json.loads(linha)
        except ValueError:
            continue
        if isinstance(registro, dict) and (texto := registro.get("texto") or registro.get("resposta")):
            yield str(texto)


def mensagens(persona, mesa):
    for nome in BRUTOS:
        textos = list(_textos(persona / "bruto" / f"{nome}.jsonl"))
        if not textos:
            raise barrar.SemListas(f"falta bruto/{nome}.jsonl, ou não há mensagem nele")
        yield from textos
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
    com_editor = os.environ.get("GIT_EDITOR") != ":"
    for numero, linha in enumerate(arquivo.read_text(encoding="utf-8", errors="replace").split("\n"), 1):
        if com_editor and linha.startswith(CORTE):
            return
        if not (com_editor and linha.startswith("#")):
            yield MENSAGEM, numero, linha


def _proibidos(persona):
    barrar.carregar(persona)
    proprios = json.loads((persona / barrar.LISTAS).read_text(encoding="utf-8")).get("das_conversas")
    if not proprios:
        raise barrar.SemListas(f"{barrar.LISTAS} sem das_conversas")
    nomes = {" ".join(_palavras(nome)) for nome in fontes.nomes(persona)}
    if not any(nomes):
        raise barrar.SemListas("falta terceiros.txt, ou não há nome nele")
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
    reais = set()
    for texto in mensagens(persona, mesa):
        palavras = _palavras(texto)
        for tamanho in tamanhos:
            reais.update(grama for grama in _gramas(palavras, tamanho) if grama in procuradas)
    for sequencia in reais:
        yield from ((*onde, "frase de mensagem real") for onde in procuradas[sequencia])


def _lados():
    juntando = Path(_git("rev-parse", "--git-path", "MERGE_HEAD").strip()).exists()
    return ["HEAD", "MERGE_HEAD"] if juntando else ["HEAD"]


def _base_na_main(lados):
    try:
        return _git("merge-base", "origin/main", *lados).strip()
    except subprocess.CalledProcessError:
        print("vazamento: sem origin/main aqui, conferindo por garantia (git fetch origin main)", file=sys.stderr)
        return None


def _da_area(base):
    return base is None or bool(_git("diff", "--cached", "--name-only", base, "--", AREA).strip())


def _novas(lados, base):
    contra = [base] if base and len(lados) > 1 else lados
    return {linha for lado in contra for linha in acrescidas(lado)}


def _conferir(mensagem, persona, mesa):
    lados = _lados()
    base = _base_na_main(lados)
    if not _da_area(base):
        return []
    linhas = [*_novas(lados, base), *_da_mensagem(mensagem)]
    return sorted({*_nas_listas(linhas, persona), *_nas_mensagens(linhas, persona, mesa)})


def _recusar(motivo):
    print(f"commit recusado: {motivo}\n{DESLIGAR}", file=sys.stderr)
    return 1


def main(argumentos=None, persona=PERSONA, mesa=MESA):
    try:
        achados = _conferir(Path((argumentos or sys.argv[1:])[0]), persona, mesa)
    except barrar.SemListas as falta:
        return _recusar(f"não dá para conferir: {falta}")
    except Exception as erro:
        return _recusar(f"a conferência quebrou ({type(erro).__name__})")
    for arquivo, numero, tipo in achados:
        print(f"vazamento: {arquivo}:{numero}: {tipo}", file=sys.stderr)
    return _recusar("reescreva as linhas apontadas; o repositório é público") if achados else 0


if __name__ == "__main__":
    sys.exit(main())
