import base64
import binascii
import hashlib
import json
import re
import tempfile
from datetime import datetime
from pathlib import Path

from scripts.coletor import guarda
from scripts.posts_x import caminho, fila, midia, saiu, texto

PAGINA = Path(__file__).with_name("revisar.html")
MAIOR_IMAGEM = 5 * 1024 * 1024
MAIOR_PEDIDO = 8 * 1024 * 1024
PNG = b"\x89PNG"
NOME = re.compile(r"[0-9a-f]{12}\.(?:png|mp4)")


class Recusa(Exception):
    pass


def _arquivo(pasta):
    return pasta / "revisar/posts.json"


def ler(pasta):
    arquivo = _arquivo(pasta)
    return json.loads(arquivo.read_text(encoding="utf-8")) if arquivo.exists() else {"posts": []}


def gravar(pasta, dados):
    guarda.trocar(_arquivo(pasta), json.dumps(dados, ensure_ascii=False, indent=1))


def _guardar_video(pasta, conteudo):
    destino = guarda.pasta_privada(pasta / "revisar/img") / (hashlib.sha256(conteudo).hexdigest()[:12] + midia.VIDEO)
    with tempfile.TemporaryDirectory(dir=destino.parent) as rascunho:
        novo = Path(rascunho) / destino.name
        novo.write_bytes(conteudo)
        falha = midia.falha(novo)
        if falha:
            raise Recusa(f"o vídeo não serve para o X: {falha}")
        novo.chmod(0o600)
        novo.replace(destino)
    return destino.name


def guardar_imagem(pasta, conteudo):
    if caminho.eh_video(conteudo):
        return _guardar_video(pasta, conteudo)
    if not conteudo.startswith(PNG) or len(conteudo) > MAIOR_IMAGEM:
        raise Recusa("a imagem precisa ser PNG de até 5 MB, ou vídeo MP4")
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
    notas = _notas_da_barra(pasta)
    for post in dados["posts"]:
        _somar_notas(post, notas)
    fonte = b"".join(arquivo.read_bytes() for arquivo in (PAGINA, PAGINA.with_suffix(".js")) if arquivo.exists())
    return dados | {"pagina": hashlib.sha256(fonte).hexdigest()[:12]}


def _barra(pasta):
    try:
        return json.loads((pasta / "barra.json").read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}


def com_barra(pasta, pagina):
    script = _barra(pasta).get("script")
    if not script:
        return pagina
    return pagina.replace(b"</body>", f'<script src="{script}" defer></script>\n</body>'.encode())


def _notas_da_barra(pasta):
    try:
        linhas = Path(_barra(pasta)["notas"]).read_text(encoding="utf-8").splitlines()
    except (KeyError, FileNotFoundError):
        return []
    ultimas = {}
    for linha in linhas:
        nota = json.loads(linha)
        ultimas[nota.get("evento")] = nota
    return [nota for nota in ultimas.values() if nota.get("tipo") == "nota"]


def selo_da_barra(pasta, numero):
    minhas = []
    for nota in _notas_da_barra(pasta):
        if str((nota.get("ponto") or {}).get("versao", "")).partition("@")[0] == numero:
            minhas.append(json.dumps([nota.get("evento"), nota.get("texto")], ensure_ascii=False))
    return hashlib.sha256("\n".join(sorted(minhas)).encode()).hexdigest()


def _somar_notas(post, notas):
    for nota in notas:
        ponto = nota.get("ponto") or {}
        onde, _, versao = str(ponto.get("versao", "")).partition("@")
        if onde == post["id"] and versao.isdigit():
            trecho = ponto.get("imagem") or ponto.get("trecho")
            item = {"versao": int(versao), "alvo": "barra", "trecho": trecho, "comentario": nota.get("texto")}
            post["comentarios"].append(item | {"quando": nota.get("hora")})


def registrar(pasta, **fato):
    arquivo = guarda.pasta_privada(pasta / "revisar") / "registro.jsonl"
    linha = {"quando": _agora().isoformat(timespec="seconds")} | {k: str(v)[:200] for k, v in fato.items()}
    with open(arquivo, "a", encoding="utf-8") as saida:
        saida.write(json.dumps(linha, ensure_ascii=False) + "\n")
    arquivo.chmod(0o600)


def _achar(dados, numero):
    for post in dados["posts"]:
        if post["id"] == numero:
            return post
    raise Recusa("não achei este post")


def ainda_aprovado(pasta, numero, versao):
    post = next((p for p in ler(pasta)["posts"] if p["id"] == numero), None)
    return bool(post) and post["estado"] == "aprovado" and post["versoes"][-1]["n"] == versao


def aviso_texto(versao):
    return "" if versao.get("checado") else "texto antigo, ainda sem revisão"


def nova_versao(post, frase, imagem, mudou):
    n = post["versoes"][-1]["n"] + 1 if post["versoes"] else 1
    post["versoes"].append({"n": n, "texto": frase, "imagem": imagem, "mudou": mudou})
    post["estado"] = "para revisar"
    return n


def _ja_recebido(itens, uid):
    return next((item for item in itens if uid and item.get("uid") == uid), None)


def _segurar(pasta, post):
    atual = _na_pagina_de_postar(pasta)
    if atual and atual.get("revisao") == post["id"]:
        guarda.trocar(pasta / "na-mao.json", json.dumps(atual | {"segurado": True}, ensure_ascii=False))


def _largar_agenda(pasta, numero):
    estado = fila.ler(pasta)
    marcados = [p for p in estado["posts"] if p.get("revisao") == numero and p["estado"] == "aprovado"]
    for item in marcados:
        fila.largar(estado, item)
        fila.gravar(estado, pasta)
    return bool(marcados)


def conferir_que_nao_saiu(pasta, post):
    antigas = [p for p in fila.ler(pasta)["posts"] if p.get("revisao") == post["id"]]
    pela_metade = antigas and 0 < len(antigas[-1]["enviados"]) < len(antigas[-1]["partes"])
    if not pela_metade and _saiu(pasta, post):
        raise Recusa("este post já saiu")
    return bool(pela_metade)


def _conferir_vivo(post):
    if post["estado"] == "recusado":
        raise Recusa("este post está recusado: toque em Recuperar antes")


def _comentar(pasta, post, pedido):
    if _ja_recebido(post["comentarios"], pedido.get("uid")):
        return {}, None
    _conferir_vivo(post)
    frase = str(pedido.get("comentario", "")).strip()[:2000]
    if not frase:
        raise Recusa("o comentário está vazio")
    _segurar(pasta, post)
    nota = {chave: pedido.get(chave) for chave in ("versao", "alvo", "trecho", "x", "y", "uid")}
    post["comentarios"].append(nota | {"comentario": frase, "quando": _agora().isoformat(timespec="seconds")})
    post["estado"] = "mudando"
    onde = f"{post['id']} versão {pedido.get('versao')} ({pedido.get('alvo')})"
    return {}, f"x-posts: o dono PEDIU MUDANÇA em {onde}: {frase}"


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
    conhecidas = ["", *post["opcoes"]["imagens"], *(v["imagem"] for v in post["versoes"])]
    if pedido.get("imagem") not in conhecidas:
        raise Recusa("imagem desconhecida")
    return pedido["imagem"]


def _resposta(base, pedido):
    antiga = base.get("resposta")
    if not antiga:
        return {}
    frase = str(pedido.get("texto2", antiga["texto"])).replace("\r", "").strip()
    if not frase or len(frase) > 1000:
        raise Recusa("o texto da resposta está vazio ou grande demais")
    return {"resposta": antiga | {"texto": frase}}


def _nome_da_midia(nova, antiga):
    return "vídeo" if midia.eh_video(nova or antiga) else "imagem"


def _salvar(pasta, post, pedido):
    repetido = _ja_recebido(post["versoes"], pedido.get("uid"))
    if repetido:
        return {"n": repetido["n"]}, None
    _conferir_vivo(post)
    base = post["versoes"][-1] if pedido.get("mesmo_assim") is True else _conferir_base(post, pedido)
    frase = str(pedido.get("texto", base["texto"])).replace("\r", "").strip()
    if not frase or len(frase) > 1000:
        raise Recusa("o texto está vazio ou grande demais")
    imagem = _imagem_do_pedido(pasta, post, pedido) if "imagem" in pedido or "imagem_nova" in pedido else base["imagem"]
    resposta = _resposta(base, pedido)
    mudancas = (("texto", frase != base["texto"]), (_nome_da_midia(imagem, base["imagem"]), imagem != base["imagem"]))
    mudancas += (("resposta", resposta.get("resposta") != base.get("resposta")),)
    trocas = [nome for nome, mudou in mudancas if mudou]
    if not trocas:
        raise Recusa("nada mudou")
    _segurar(pasta, post)
    n = nova_versao(post, frase, imagem, "você trocou: " + " e ".join(trocas))
    post["versoes"][-1] |= resposta | {"uid": pedido.get("uid")}
    return {"n": n}, f"x-posts: o dono SALVOU {' e '.join(trocas)} na versão {n} de {post['id']} (página de revisar)"


def _na_pagina_de_postar(pasta):
    arquivo = pasta / "na-mao.json"
    return json.loads(arquivo.read_text(encoding="utf-8")) if arquivo.exists() else None


def _ocupada(pasta, post):
    atual = _na_pagina_de_postar(pasta)
    if not atual or atual.get("revisao") in (None, post["id"]):
        return False
    return not saiu.repetido(pasta, _agora(), [texto.igual(atual["texto"])], atual.get("peca"))


def _para_postar(parte):
    return {"texto": parte["texto"], "imagem": parte["imagem"] and "revisar/img/" + parte["imagem"]}


def _aprovar(pasta, post, pedido):
    _conferir_vivo(post)
    pela_metade = conferir_que_nao_saiu(pasta, post)
    versao = _conferir_base(post, pedido)
    for parte in (versao, versao.get("resposta")):
        if parte and texto.tamanho(parte["texto"]) > texto.LIMITE:
            raise Recusa(f"tem {texto.tamanho(parte['texto'])} caracteres e o X só aceita {texto.LIMITE}")
    saiu_da_agenda = post["estado"] != "aprovado" and _largar_agenda(pasta, post["id"])
    post["estado"] = "aprovado"
    na_fila = _ocupada(pasta, post)
    if not na_fila and not pela_metade:
        novo = _para_postar(versao) | {"peca": post.get("peca")}
        if versao.get("resposta"):
            novo["resposta"] = _para_postar(versao["resposta"])
        guarda.trocar(pasta / "na-mao.json", json.dumps(novo | {"revisao": post["id"]}, ensure_ascii=False))
    resposta = {"na_fila": na_fila} | ({"tirado_da_agenda": True} if saiu_da_agenda else {})
    agenda = ", SAIU DA AGENDA: marcar de novo" if saiu_da_agenda else ""
    return resposta, f"x-posts: o dono APROVOU a versão {versao['n']} de {post['id']} (nada publicado{agenda})"


def _recusar(pasta, post, pedido):
    _conferir_base(post, pedido)
    if _saiu(pasta, post):
        raise Recusa("este post já saiu")
    _segurar(pasta, post)
    post["estado"] = "recusado"
    return {}, f"x-posts: o dono RECUSOU {post['id']}"


def _recuperar(pasta, post, pedido):
    if post["estado"] != "recusado":
        raise Recusa("este post não está recusado")
    post["estado"] = "para revisar"
    return {}, f"x-posts: o dono RECUPEROU {post['id']}"


ACOES = {"comentar": _comentar, "salvar": _salvar, "aprovar": _aprovar, "recusar": _recusar, "recuperar": _recuperar}


def agir(pasta, acao, pedido):
    if acao not in ACOES:
        raise Recusa("não existe")
    with guarda.tranca(pasta):
        dados = ler(pasta)
        post = _achar(dados, pedido.get("id"))
        resposta = ACOES[acao](pasta, post, pedido)
        gravar(pasta, dados)
    return resposta
