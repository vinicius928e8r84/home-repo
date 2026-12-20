from pathlib import Path

from scripts.video.revisar import notas_md
from scripts.video.revisar.entrada import ErroDeRevisao, ler_json

TIPOS = ("fix", "taste", "praise")
CAIXA = ("x", "y", "w", "h")
VEREDITOS = ("feito", "errado", "ok")


def numero(valor):
    return isinstance(valor, (int, float)) and not isinstance(valor, bool)


def erro_do_tempo(nota, duracao):
    for campo in ("t", "end"):
        valor = nota.get(campo)
        if valor is not None and (not numero(valor) or not 0 <= valor <= duracao):
            return f"o tempo {campo}={valor!r} está fora do vídeo (0 a {duracao:.1f} s)"
    if nota.get("end") is not None and (nota.get("t") is None or nota["end"] < nota["t"]):
        return f"o fim {nota['end']!r} vem antes do início {nota.get('t')!r}"
    return None


def erro_da_caixa(nota):
    caixa = nota.get("box")
    if caixa is None:
        return None
    if not isinstance(caixa, list) or len(caixa) != 4 or not all(numero(v) and 0 <= v <= 1 for v in caixa):
        return f"a caixa {caixa!r} não é [x, y, largura, altura] em frações de 0 a 1 do quadro"
    if caixa[0] + caixa[2] > 1.0001 or caixa[1] + caixa[3] > 1.0001:
        return f"a caixa {caixa!r} sai do quadro"
    return None


def erro_das_palavras(nota):
    palavras = nota.get("words")
    if palavras is None:
        return None
    if not isinstance(palavras, dict) or not numero(palavras.get("start")) or not numero(palavras.get("end")) or palavras["end"] < palavras["start"]:
        return f"as palavras {palavras!r} não são {{start, end, text}} em segundos"
    return None


def erros_da_nota(nota, duracao):
    if not isinstance(nota, dict):
        return ["a nota não é um objeto"]
    erros = [erro_do_tempo(nota, duracao), erro_da_caixa(nota), erro_das_palavras(nota)]
    if nota.get("kind") not in TIPOS:
        erros.append(f"o tipo {nota.get('kind')!r} está fora de {', '.join(TIPOS)}")
    if not isinstance(nota.get("text"), str) or not nota["text"].strip():
        erros.append("a nota não tem texto")
    return [e for e in erros if e]


def da_exportada(nota):
    if not isinstance(nota, dict):
        return nota
    nota = dict(nota)
    if "t" not in nota and "time" in nota:
        nota["t"] = nota["time"]
    caixa = nota.get("box")
    if isinstance(caixa, dict):
        nota["box"] = [caixa.get(c) for c in CAIXA]
    return nota


def palavras_normais(palavras):
    if not palavras:
        return None
    return {"start": round(float(palavras["start"]), 2), "end": round(float(palavras["end"]), 2), "text": str(palavras.get("text") or "")}


def normal(nota, ordem):
    return {
        "id": str(nota.get("id") or f"n{ordem:02d}"),
        "t": None if nota.get("t") is None else round(float(nota["t"]), 3),
        "end": None if nota.get("end") is None else round(float(nota["end"]), 3),
        "kind": nota["kind"],
        "text": nota["text"].strip(),
        "box": nota.get("box"),
        "words": palavras_normais(nota.get("words")),
        "video": "old" if nota.get("video") == "old" else "new",
        "de": nota["de"] if isinstance(nota.get("de"), str) and nota["de"] else None,
        "antes": None if nota.get("antes") is None else round(float(nota["antes"]), 3),
        "ia": bool(nota.get("ia")),
        "veredito": nota["veredito"] if nota.get("veredito") in VEREDITOS else None,
    }


def conferir(brutas, duracao):
    if not isinstance(brutas, list):
        raise ErroDeRevisao("as notas não são uma lista")
    brutas = [da_exportada(nota) for nota in brutas]
    erros = [f"nota {n}: {erro}" for n, nota in enumerate(brutas, 1) for erro in erros_da_nota(nota, duracao)]
    if erros:
        raise ErroDeRevisao("notas recusadas:\n  " + "\n  ".join(erros))
    notas = [normal(nota, n) for n, nota in enumerate(brutas, 1)]
    if len({n["id"] for n in notas}) != len(notas):
        raise ErroDeRevisao("notas recusadas: dois id iguais")
    return notas


def brutas_do_markdown(caminho, palavras, cenas):
    try:
        texto = Path(caminho).read_text(encoding="utf-8")
    except OSError as erro:
        raise ErroDeRevisao(f"não consegui ler {caminho}: {erro}") from erro
    brutas = notas_md.do_markdown(texto, palavras, cenas)
    if not brutas:
        raise ErroDeRevisao(f"{caminho} não tem nenhuma nota (itens numerados: '1. 0:18 texto')")
    return brutas


def ler(caminho, duracao, palavras=(), cenas=()):
    if str(caminho).lower().endswith(".json"):
        dados = ler_json(caminho)
        brutas = dados.get("notes") if isinstance(dados, dict) else dados
    else:
        brutas = brutas_do_markdown(caminho, palavras, cenas)
    return conferir(brutas, duracao)
