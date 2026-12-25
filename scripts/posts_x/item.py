import hashlib
import json
from pathlib import Path

from scripts.coletor import segredo
from scripts.posts_x import fila, texto
from scripts.video.publicar import pacote as pacotes
from scripts.video.publicar.api import ErroDeEnvio

REDES = ("youtube", "facebook", "instagram", "tiktok", "linkedin")
ARQUIVO_DO_TEXTO = {"youtube": "shorts", "facebook": "shorts", "instagram": "instagram", "tiktok": "tiktok", "linkedin": "linkedin"}
MAIOR_TEXTO = {"youtube": 5000, "facebook": 2200, "instagram": 2200, "tiktok": 2200, "linkedin": 3000}
MAIOR_TITULO = 100
ARQUIVOS_DO_PACOTE = ("video", "miniatura", "legenda", "descricao")
CABECA = "=== {}.mp4 ==="
MARCA_DE_SHORT = " #Shorts"


def do_item(estado, numero):
    return [post for post in estado["posts"] if post.get("item") == numero]


def arquivo(post, pasta):
    return pasta / "anexos" / post["anexo"]


def _arquivos(post, pasta):
    if not post.get("pacote"):
        return [arquivo(post, pasta)]
    lido = pacotes.ler(post["pacote"])
    return [Path(post["pacote"]), *(lido.arquivo(campo) for campo in ARQUIVOS_DO_PACOTE)]


def selo(post, pasta):
    somas = [pacotes.sha256(caminho) for caminho in _arquivos(post, pasta)]
    conteudo = [post["rede"], post["titulo"], post["partes"], post["quando"], post["origem"], somas]
    return hashlib.sha256(json.dumps(conteudo, ensure_ascii=False).encode()).hexdigest()


def _escrito_do_pacote(lido):
    return {"titulo": texto.composto(lido.dados["titulo"]), "partes": [texto.composto(lido.descricao())]}


def _problemas_do_pacote(post):
    try:
        lido = pacotes.ler(post["pacote"])
        outro = any(post[campo] != valor for campo, valor in _escrito_do_pacote(lido).items())
        return (["o texto do pacote não é o da fila"] if outro else []) + pacotes.problemas(lido)
    except (ErroDeEnvio, OSError) as erro:
        return [f"o pacote não abriu: {type(erro).__name__}"]


def problemas(post):
    rede, titulo, escrito = post["rede"], post["titulo"], post["partes"][0]
    achados = [] if escrito.strip() else ["texto vazio"]
    if len(escrito.encode("utf-8") if rede == "youtube" else escrito) > MAIOR_TEXTO[rede]:
        achados.append(f"texto passa de {MAIOR_TEXTO[rede]}")
    if rede == "youtube" and not 0 < len(titulo) <= MAIOR_TITULO:
        achados.append(f"o título precisa ter de 1 a {MAIOR_TITULO} letras")
    if rede == "youtube" and set("<>") & set(titulo + escrito):
        achados.append("o YouTube não aceita < nem >")
    if segredo.sem_segredo(titulo + escrito) != titulo + escrito:
        achados.append("parece ter segredo")
    return achados + (_problemas_do_pacote(post) if post.get("pacote") else [])


def mostrar_de_novo(post, pasta):
    post.pop("selo", None)
    post.pop("midia", None)
    if post.get("pacote"):
        lido = pacotes.ler(post["pacote"])
        soma = _soma_do_video(lido)
        post["peca"] = soma if post["peca"] == post["soma"] else post["peca"]
        post.update(_escrito_do_pacote(lido), soma=soma)
    elif pacotes.sha256(arquivo(post, pasta))[:16] != post["soma"]:
        raise ValueError("o vídeo guardado na fila mudou, inclua de novo")
    post["mostrado"] = selo(post, pasta)


def _soma_do_video(lido):
    return pacotes.sha256(lido.arquivo("video"))[:16]


def _do_pacote(pedido):
    caminho = Path(pedido["pacote"]).resolve()
    lido = pacotes.ler(caminho)
    escrito = {"titulo": lido.dados["titulo"], "texto": lido.descricao()}
    return {"pacote": str(caminho)}, _soma_do_video(lido), {"youtube": escrito}


def _conteudo(pedido, pasta):
    if pedido.get("pacote"):
        return _do_pacote(pedido)
    nome, dados = fila._guardar_anexo(Path(pedido["anexo"]), pasta)
    if not fila.eh_video(dados):
        raise ValueError("para as redes de vídeo o anexo precisa ser .mp4")
    return {"anexo": nome}, Path(nome).stem, pedido["redes"]


def _conferir_pedido(pedido):
    if pedido.get("pacote") and set(pedido.get("redes") or ()) != {"youtube"}:
        raise ValueError("o vídeo inteiro com pacote só vai para o YouTube")
    if pedido.get("origem") not in fila.ORIGENS:
        raise ValueError(f"falta a origem do rascunho: {' ou '.join(fila.ORIGENS)}")
    if not pedido.get("redes") or set(pedido["redes"]) - set(REDES):
        raise ValueError(f"as redes são: {', '.join(REDES)}")
    if not pedido.get("quando"):
        raise ValueError("falta o horário: quando")


def incluir(estado, pedido, pasta, agora):
    _conferir_pedido(pedido)
    zona = fila.fuso(pasta)
    quando = fila.momento(pedido["quando"], zona).astimezone(zona).isoformat()
    onde, soma, redes = _conteudo(pedido, pasta)
    marca = hashlib.sha256(json.dumps([quando, soma, redes], ensure_ascii=False, sort_keys=True).encode()).hexdigest()[:8]
    numero = f"{quando[8:10]}-{quando[5:7]}-{marca}"
    if do_item(estado, numero):
        raise ValueError(f"{numero} já está na fila")
    posts = []
    for rede, escrito in redes.items():
        post = {"id": f"{numero}-{rede}", "item": numero, "rede": rede, "quando": quando, "estado": "rascunho", "enviados": []}
        post |= {"titulo": texto.composto(escrito.get("titulo", "")), "partes": [texto.composto(escrito["texto"])], **onde}
        post |= {"origem": pedido["origem"], "criado_em": agora.isoformat(), "peca": pedido.get("peca") or soma, "soma": soma}
        post["mostrado"] = selo(post, pasta)
        achados = problemas(post)
        if achados:
            raise ValueError(f"{rede}: {', '.join(achados)}")
        posts.append(post)
    estado["posts"] += posts
    return posts


def _texto_do_corte(saida, rede, corte):
    cabeca, blocos, atual = CABECA.format(corte), {}, None
    escrito = (saida / "textos" / f"{ARQUIVO_DO_TEXTO[rede]}.txt").read_text(encoding="utf-8")
    for linha in escrito.split("\n"):
        if linha.startswith("=== ") and linha.endswith(".mp4 ==="):
            atual = blocos.setdefault(linha, [])
        elif atual is not None:
            atual.append(linha)
    if cabeca not in blocos:
        raise ValueError(f"não há texto de {rede} para o {corte}")
    return "\n".join(blocos[cabeca]).strip()


def _escrito_do_corte(saida, rede, corte):
    escrito = _texto_do_corte(saida, rede, corte)
    if ARQUIVO_DO_TEXTO[rede] != "shorts":
        return {"texto": escrito}
    titulo, _, resto = escrito.partition("\n\n")
    if rede == "youtube":
        return {"titulo": titulo, "texto": resto}
    return {"texto": f"{titulo.removesuffix(MARCA_DE_SHORT)}\n\n{resto}"}


def do_corte(saida, corte, quando, redes):
    saida = Path(saida)
    escolha = json.loads((saida / "escolha.json").read_text(encoding="utf-8"))
    achado = next((c for c in escolha["cortes"] if c["nome"] == corte), None)
    if not achado or not achado.get("textos_revisados"):
        raise ValueError(f"o {corte} não existe na escolha.json ou os textos dele ainda não foram revisados")
    textos = {rede: _escrito_do_corte(saida, rede, corte) for rede in redes}
    return {"origem": "aberta", "anexo": str(saida / f"{corte}.mp4"), "quando": quando, "redes": textos}


def _reprovar(posts, motivo):
    for post in posts:
        post["estado"] = "rascunho"
        post.pop("selo", None)
    return f"{posts[0]['item']}: não aprovado ({motivo})"


def _o_que_mudou(posts, pasta):
    achados = []
    for post in posts:
        try:
            if selo(post, pasta) == post.get("mostrado"):
                continue
            mostrar_de_novo(post, pasta)
            achados.append(f"{post['rede']}: o conteúdo mudou depois de ir para a fila, mostre o de agora")
        except (ErroDeEnvio, OSError, ValueError, KeyError) as erro:
            achados.append(f"{post['rede']}: {erro if type(erro) is ValueError else type(erro).__name__}")
    return achados


def _aprovar(posts, pasta, agora):
    mudou = _o_que_mudou(posts, pasta)
    if mudou:
        for post in posts:
            fila._gastar_o_pedido(post)
        novo = fila.nome_do_pedido(posts[0] | {"id": posts[0]["item"]})
        return _reprovar(posts, f"{', '.join(mudou)}; o novo sim é para {novo}")
    achados = [f"{post['rede']}: {achado}" for post in posts for achado in problemas(post)]
    if achados:
        return _reprovar(posts, ", ".join(achados))
    for post in posts:
        if fila.momento(post["quando"]) < agora:
            post["quando"] = agora.isoformat()
        post["mostrado"] = selo(post, pasta)
        post.update(estado="aprovado", aprovado_em=agora.isoformat(), selo=post["mostrado"])
        post.pop("aviso", None)
        fila._gastar_o_pedido(post)
    return ""


def _votar(posts, linhas, pasta, agora):
    abertos = [post for post in posts if post["estado"] in fila.VOTAVEIS]
    if not abertos:
        return f"{posts[0]['item']}: nenhuma rede espera voto ({', '.join(p['rede'] + ' ' + p['estado'] for p in posts)})"
    pedido = max(post.get("pedido", 1) for post in posts)
    for post in abertos:
        post["pedido"] = pedido
    deste = abertos[0] | {"id": posts[0]["item"]}
    try:
        partes = fila._entender(deste, fila._sem_os_vencidos(deste, linhas))
    except fila.PedidoAntigo:
        return f"{deste['id']}: esse voto é de um pedido antigo, o de agora se chama {fila.nome_do_pedido(deste)}"
    except ValueError as erro:
        return _reprovar(abertos, erro)
    if partes is None:
        for post in abertos:
            post["estado"] = "recusado"
        return ""
    if partes != deste["partes"]:
        return _reprovar(abertos, "o texto muda por rede: inclua de novo com o texto novo")
    return _aprovar(abertos, pasta, agora)


def aplicar_votos(estado, votos, pasta, agora):
    itens, do_x = {}, []
    for linha in filter(None, map(str.strip, votos.splitlines())):
        numeros = [n.lower() for n in fila.NUMERO.findall(fila._sem_o_texto(linha))]
        meus = [numero for numero in numeros if do_item(estado, numero)]
        for numero in meus:
            itens.setdefault(numero, set()).add(linha)
        if not meus or len(meus) < len(numeros):
            do_x.append(linha)
    avisos = [_votar(do_item(estado, numero), linhas, pasta, agora) for numero, linhas in itens.items()]
    return [aviso for aviso in avisos if aviso] + fila.aplicar_votos(estado, "\n".join(do_x), pasta, agora)
