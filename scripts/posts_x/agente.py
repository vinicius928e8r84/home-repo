import base64
import hashlib
import json
import re
import secrets
from datetime import datetime, timedelta

from scripts.coletor import guarda
from scripts.posts_x import api, fila, marcar, publicar, revisar

VISTO = "pc-visto.json"
LIGADO_HA = timedelta(minutes=3)
PRAZO = timedelta(minutes=10)
SEM_INSTALAR = "o agente do PC ainda não existe"


def visto(pasta):
    arquivo = pasta / VISTO
    return datetime.fromisoformat(json.loads(arquivo.read_text(encoding="utf-8"))["quando"]) if arquivo.exists() else None


def desligado(pasta):
    ultimo, agora = visto(pasta), marcar.agora_no_fuso(pasta)
    if not ultimo:
        return SEM_INSTALAR
    return "" if agora - ultimo < LIGADO_HA else f"seu PC não responde desde {ultimo.astimezone(agora.tzinfo):%d/%m %H:%M}"


def _na_fila(pasta, caminhos, passo):
    agora = marcar.agora_no_fuso(pasta)
    caminhos = (caminhos or {"api": api.Api()}) | {"pc": None}
    with guarda.tranca(pasta / "rodada"), publicar._com_a_fila(pasta, lambda: agora, caminhos) as rodada:
        rodada.avisos += rodada.quedas() + rodada.vencer()
        resposta = passo(rodada)
    return resposta | {"avisos": [a for a in rodada.avisos if a]}


def _nada(motivo):
    return {"ficha": "", "motivo": motivo}


def _impedido(rodada):
    if fila.com(rodada.estado, "duvida"):
        return "há um post em dúvida: nada sai até a gente conferir"
    return "já há um envio em andamento" if fila.com(rodada.estado, "enviando") else ""


def _partes(rodada, post):
    anexos = rodada.anexos(post)
    partes = []
    for indice in range(len(post["enviados"]), len(post["partes"])):
        imagem = anexos.get(indice)
        junto = {"imagem": base64.b64encode(imagem).decode(), "sha256": hashlib.sha256(imagem).hexdigest()} if imagem else {}
        partes.append({"texto": post["partes"][indice], **junto})
    return partes


def _entregar(rodada, post):
    motivo = rodada.barrado(post)
    aviso = publicar._parou(post, "parado", motivo) if motivo else rodada.ja_na_conta(post)
    if aviso:
        rodada.avisos.append(aviso)
        return _nada(aviso)
    ficha = secrets.token_hex(8)
    post.update(estado="enviando", pc={"ficha": ficha, "ate": (rodada.agora + PRAZO).isoformat()})
    return {"ficha": ficha, "id": post.get("revisao") or post["id"], "partes": _partes(rodada, post)}


def _pegar(rodada):
    motivo = _impedido(rodada)
    meus = [p for p in rodada.prontos() if p.get("toque") == "pc"]
    if motivo or not meus:
        return _nada(motivo or "nada na hora")
    return _entregar(rodada, meus[0])


def pegar(pasta, caminhos=None):
    guarda.trocar(pasta / VISTO, json.dumps({"quando": marcar.agora_no_fuso(pasta).isoformat()}))
    if (pasta / "PARAR").exists() or (pasta / "PARADO-pc").exists():
        return _nada("está parado") | {"avisos": []}
    return _na_fila(pasta, caminhos, _pegar)


def _da_ficha(estado, ficha):
    return next((p for p in fila.com(estado, "enviando") if p.get("pc", {}).get("ficha") == ficha), None)


def _abertas(estado, ficha):
    return [r for r in estado["registro"] if r.get("ficha") == ficha and r["situacao"] in ("tentando", "duvida")]


def _cedo(rodada, post):
    feitas = [datetime.fromisoformat(r["quando"]) for r in rodada.saidas()]
    if post["enviados"] or not feitas or rodada.agora - max(feitas) >= publicar.ESPACO:
        return ""
    return "outro post saiu há menos de 30 minutos"


def _clicar(rodada, ficha):
    post = _da_ficha(rodada.estado, ficha)
    if not post:
        return {"pode": False, "motivo": "essa ficha não vale mais"}
    if _abertas(rodada.estado, ficha):
        return {"pode": False, "motivo": "já respondi sim para esta parte: não clique de novo"}
    motivo = rodada.interrompido(post) or _cedo(rodada, post)
    if motivo:
        rodada.avisos.append(publicar._parou(post, "parado", motivo))
        return {"pode": False, "motivo": motivo}
    post["pc"]["ate"] = (rodada.agora + PRAZO).isoformat()
    rodada.anotar(post, "tentando", caminho="pc", ficha=ficha)
    return {"pode": True, "responder_a": post["enviados"][-1] if post["enviados"] else ""}


def clicar(pasta, ficha, caminhos=None):
    return _na_fila(pasta, caminhos, lambda rodada: _clicar(rodada, ficha))


def _fechar(rodada, post):
    if len(post["enviados"]) == len(post["partes"]):
        post.pop("pc", None)
        post.pop("aviso", None)
        rodada.publicado(post)
    elif post["estado"] == "duvida":
        rodada.avisos.append(publicar._parou(post, "parado", "o PC confirmou tarde: falta o resto"))


def _saiu(rodada, ficha, numero):
    abertas = _abertas(rodada.estado, ficha)
    post = fila.achar(rodada.estado, abertas[-1]["post"]) if abertas else {}
    if post.get("estado") not in ("enviando", "duvida"):
        return {"anotado": False, "motivo": "não há clique em aberto para essa ficha"}
    abertas[-1].update(situacao="saiu", id=numero)
    publicar._no_ar(post, numero)
    _fechar(rodada, post)
    return {"anotado": True, "falta": len(post["partes"]) - len(post["enviados"]), "links": post["links"]}


def saiu(pasta, ficha, numero, caminhos=None):
    if not re.fullmatch(r"\d{1,25}", numero):
        raise revisar.Recusa("o id do post no X é só número")
    return _na_fila(pasta, caminhos, lambda rodada: _saiu(rodada, ficha, numero))


def _desisti(rodada, ficha, porque):
    post = _da_ficha(rodada.estado, ficha)
    if not post:
        return {"estado": "", "motivo": "essa ficha não vale mais"}
    abertas = _abertas(rodada.estado, ficha)
    if abertas:
        abertas[-1]["situacao"] = "duvida"
    situacao = "duvida" if abertas else "parado"
    guarda.trocar(rodada.pasta / "PARADO-pc", porque[:200])
    rodada.avisos.append(publicar._parou(post, situacao, f"o PC desistiu: {porque[:200]}"))
    return {"estado": situacao}


def desisti(pasta, ficha, porque, caminhos=None):
    return _na_fila(pasta, caminhos, lambda rodada: _desisti(rodada, ficha, porque))
