import re

from scripts.video.revisar import notas
from scripts.video.revisar.entrada import ErroDeRevisao, ler_json

GRAVIDADE = {"alta": 0, "media": 1, "baixa": 2}
TOPO = 20
HORA = re.compile(r"^(?:(\d+):)?(\d+):(\d+(?:\.\d+)?)$")


def segundos(marca):
    achou = HORA.match(str(marca).strip())
    if not achou:
        raise ErroDeRevisao(f"a hora {marca!r} da nota da IA não é MM:SS.s")
    horas, minutos, resto = achou.groups()
    return int(horas or 0) * 3600 + int(minutos) * 60 + float(resto)


def texto_da(nota):
    corpo = str(nota.get("o_que") or "").strip()
    conserto = str(nota.get("conserto") or "").strip()
    rotulo = ", ".join(str(nota[c]) for c in ("tipo", "gravidade") if nota.get(c))
    return " ".join(p for p in (f"[{rotulo}]" if rotulo else "", corpo, f"Fix: {conserto}" if conserto else "") if p)


def ler(caminho, duracao):
    dados = ler_json(caminho)
    if not isinstance(dados, list) or not all(isinstance(n, dict) for n in dados):
        raise ErroDeRevisao(f"{caminho} não é a lista de notas do revisor (t, o_que, conserto, gravidade, tipo)")
    ordem = sorted(range(len(dados)), key=lambda i: (GRAVIDADE.get(dados[i].get("gravidade"), len(GRAVIDADE)), i))[:TOPO]
    brutas = [{"id": f"ia{n:02d}", "t": min(segundos(dados[i].get("t")), duracao), "kind": "fix", "text": texto_da(dados[i]), "ia": True} for n, i in enumerate(sorted(ordem), 1)]
    return notas.conferir(brutas, duracao)
