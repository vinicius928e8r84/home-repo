import base64
import binascii
import hashlib
import json
import re
from datetime import datetime
from pathlib import Path

from scripts.coletor import guarda
from scripts.posts_x import saiu, texto

PAGINA = Path(__file__).with_name("revisar.html")
MAIOR_IMAGEM = 5 * 1024 * 1024
MAIOR_PEDIDO = 8 * 1024 * 1024
PNG = b"\x89PNG"
NOME = re.compile(r"[0-9a-f]{12}\.png")


class Recusa(Exception):
    pass


def _arquivo(pasta):
    return pasta / "revisar/posts.json"


def ler(pasta):
    arquivo = _arquivo(pasta)
    return json.loads(arquivo.read_text(encoding="utf-8")) if arquivo.exists() else {"posts": []}


def gravar(pasta, dados):
    guarda.trocar(_arquivo(pasta), json.dumps(dados, ensure_ascii=False, indent=1))


def guardar_imagem(pasta, conteudo):
    if not conteudo.startswith(PNG) or len(conteudo) > MAIOR_IMAGEM:
        raise Recusa("a imagem precisa ser PNG de até 5 MB")
    nome = hashlib.sha256(conteudo).hexdigest()[:12] + ".png"
    destino = guarda.pasta_privada(pasta / "revisar/img") / nome
    destino.write_bytes(conteudo)
    destino.chmod(0o600)
    return nome


def _agora():
    return datetime.now().astimezone()


def _saiu(pasta, post):
    chaves = [texto.igual(v["texto"]) for v in post["versoes"]]
    return saiu.repetido(pasta, _agora(), chaves, post.get("peca"))


def mostrar(pasta):
    dados = ler(pasta)
    for post in dados["posts"]:
        if _saiu(pasta, post):
            post["estado"] = "postado"
    return dados


def _achar(dados, numero):
    for post in dados["posts"]:
        if post["id"] == numero:
            return post
    raise Recusa("não achei este post")


def nova_versao(post, frase, imagem, mudou):
    n = post["versoes"][-1]["n"] + 1 if post["versoes"] else 1
    post["versoes"].append({"n": n, "texto": frase, "imagem": imagem, "mudou": mudou})
    post["estado"] = "para revisar"
    return n


def _comentar(pasta, post, pedido):
    frase = str(pedido.get("comentario", "")).strip()[:2000]
    if not frase:
        raise Recusa("o comentário está vazio")
    nota = {chave: pedido.get(chave) for chave in ("versao", "alvo", "trecho", "x", "y")}
    post["comentarios"].append(nota | {"comentario": frase, "quando": _agora().isoformat(timespec="seconds")})
    avisar = post["estado"] != "mudando"
    post["estado"] = "mudando"
    return {}, f"x-posts: o dono COMENTOU na página de revisar ({post['id']})" if avisar else None


def _conferir_base(post, pedido):
    if pedido.get("versao") != post["versoes"][-1]["n"]:
        raise Recusa("chegou uma versão nova. Recarregue a página")
    return post["versoes"][-1]


def _imagem_do_pedido(pasta, post, pedido):
    if pedido.get("imagem_nova"):
        try:
            conteudo = base64.b64decode(str(pedido["imagem_nova"]), validate=True)
        except binascii.Error as erro:
            raise Recusa("imagem ilegível") from erro
        return guardar_imagem(pasta, conteudo)
    conhecidas = [v["imagem"] for v in post["versoes"]] + post["opcoes"]["imagens"]
    if pedido.get("imagem") not in conhecidas:
        raise Recusa("imagem desconhecida")
    return pedido["imagem"]


def _salvar(pasta, post, pedido):
    base = _conferir_base(post, pedido)
    frase = str(pedido.get("texto", base["texto"])).replace("\r", "").strip()
    if not frase or len(frase) > 1000:
        raise Recusa("o texto está vazio ou grande demais")
    imagem = _imagem_do_pedido(pasta, post, pedido) if "imagem" in pedido or "imagem_nova" in pedido else base["imagem"]
    trocas = [nome for nome, mudou in (("texto", frase != base["texto"]), ("imagem", imagem != base["imagem"])) if mudou]
    if not trocas:
        raise Recusa("nada mudou")
    return {"n": nova_versao(post, frase, imagem, "você trocou: " + " e ".join(trocas))}, None


def _na_pagina_de_postar(pasta):
    arquivo = pasta / "na-mao.json"
    return json.loads(arquivo.read_text(encoding="utf-8")) if arquivo.exists() else None


def _ocupada(pasta, post):
    atual = _na_pagina_de_postar(pasta)
    if not atual or atual.get("revisao") in (None, post["id"]):
        return False
    return not saiu.repetido(pasta, _agora(), [texto.igual(atual["texto"])], atual.get("peca"))


def _aprovar(pasta, post, pedido):
    versao = _conferir_base(post, pedido)
    if texto.tamanho(versao["texto"]) > texto.LIMITE:
        raise Recusa(f"tem {texto.tamanho(versao['texto'])} caracteres e o X só aceita {texto.LIMITE}")
    post["estado"] = "aprovado"
    na_fila = _ocupada(pasta, post)
    if not na_fila:
        novo = {"texto": versao["texto"], "imagem": "revisar/img/" + versao["imagem"], "peca": post.get("peca")}
        guarda.trocar(pasta / "na-mao.json", json.dumps(novo | {"revisao": post["id"]}, ensure_ascii=False))
    return {"na_fila": na_fila}, f"x-posts: o dono APROVOU a versão {versao['n']} de {post['id']} (nada publicado)"


ACOES = {"comentar": _comentar, "salvar": _salvar, "aprovar": _aprovar}


def agir(pasta, acao, pedido):
    if acao not in ACOES:
        raise Recusa("não existe")
    with guarda.tranca(pasta):
        dados = ler(pasta)
        post = _achar(dados, pedido.get("id"))
        resposta = ACOES[acao](pasta, post, pedido)
        gravar(pasta, dados)
    return resposta
