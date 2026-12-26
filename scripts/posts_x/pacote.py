import hashlib
import json
from datetime import datetime

from scripts.coletor import guarda
from scripts.posts_x import fila, item, publicar, redes, texto
from scripts.posts_x.revisar import Recusa
from scripts.video.publicar import pacote as pacotes
from scripts.video.publicar.api import ErroDeEnvio

JA, MARCADO, DESLIGADA = "ja", "marcado", "desligada"
FALTA, APROVADO = "falta", "aprovado"
ANEXOS = ("anexo", "anexo_resposta")
SEMANA = ("seg", "ter", "qua", "qui", "sex", "sáb", "dom")
NOMES = {"x": "X", "youtube": "YouTube", "facebook": "Facebook", "instagram": "Instagram", "tiktok": "TikTok", "linkedin": "LinkedIn"}
QUEM_VE = {
    "x": "Qualquer pessoa",
    "youtube": "Qualquer pessoa. Antes da hora, só quem tem o link",
    "facebook": "Qualquer pessoa, na sua Página",
    "instagram": "Qualquer pessoa, no Reels e no perfil",
    "tiktok": "Qualquer pessoa, se a sua conta estiver pública",
    "linkedin": "Público do LinkedIn, no seu perfil",
}
FICOU = {
    "publicado": "já saiu", "enviando": "está saindo", "confirmando": "está saindo",
    "duvida": "pode ter saído", "parado": "tinha parado e não sai", "recusado": "não ia sair",
}
ERROS = (ErroDeEnvio, OSError, ValueError, KeyError)
_selos = {}


def _digesto(conteudo):
    return hashlib.sha256(json.dumps(conteudo, ensure_ascii=False, sort_keys=True).encode()).hexdigest()


def _do_x(post):
    return fila.rede_de(post) == fila.DO_X


def _na_tela(post):
    if _do_x(post):
        return not post.get("revisao") and post.get("enviados") == [] and post["estado"] in ("rascunho", "aprovado")
    return post["estado"] in fila.VOTAVEIS


def _arquivos(post, pasta):
    if _do_x(post):
        return [pasta / "anexos" / post[campo] for campo in ANEXOS if post.get(campo)]
    return item._arquivos(post, pasta)


def _selo(post, pasta):
    return fila.selo_do_post(post, post["partes"], pasta) if _do_x(post) else item.selo(post, pasta)


def _selo_guardado(post, pasta):
    fichas = [(str(caminho), caminho.stat().st_mtime_ns, caminho.stat().st_size) for caminho in _arquivos(post, pasta)]
    marca = _digesto([post["id"], post.get("titulo"), post["partes"], post["quando"], post["origem"], fichas, post.get("escolha")])
    if marca not in _selos:
        _selos[marca] = _selo(post, pasta)
    return _selos[marca]


def _visto(post, selo):
    return _digesto([post["id"], fila.rede_de(post), post["quando"], selo, post.get("pedido", 1), post.get("sins", 0)])


def _ligada(estado, post, pasta):
    if (pasta / "PARAR").exists():
        return False
    if not _do_x(post):
        return redes.ligada(pasta, post["rede"])
    caminho = publicar.caminho_de(estado, post)
    return (pasta / f"LIGADO-{caminho}").exists() and not (pasta / f"PARADO-{caminho}").exists()


def situacao(estado, post, pasta, agora):
    if not _ligada(estado, post, pasta):
        return DESLIGADA
    return JA if fila.momento(post["quando"]) <= agora else MARCADO


def _problemas(post):
    if post.get("pacote"):
        return []
    if not _do_x(post):
        return item.problemas(post)
    tem_link = any(map(texto.tem_link, post["partes"])) and not post.get("link_liberado")
    return fila._achados(post, post["partes"]) + (["tem link e falta liberar o link antes"] if tem_link else [])


def _trocou(post, pasta):
    if _do_x(post) or not _na_tela(post) or post["estado"] == "aprovado":
        return False
    try:
        if _selo_guardado(post, pasta) == post.get("mostrado"):
            return False
        item.mostrar_de_novo(post, pasta)
    except ERROS:
        return False
    fila._gastar_o_pedido(post)
    return True


def _trocar_o_que_mudou(pasta):
    with guarda.tranca(pasta):
        estado = fila.ler(pasta)
        if [post["id"] for post in estado["posts"] if _trocou(post, pasta)]:
            fila.gravar(estado, pasta)
    return estado


def _dia(quando, agora):
    dias = (quando.date() - agora.date()).days
    return {0: "hoje", 1: "amanhã"}.get(dias, f"{SEMANA[quando.weekday()]} {quando.day}")


def _midias(post):
    if post.get("pacote"):
        return [{"arquivo": "video", "video": True, "parte": 0}]
    campos = [(parte, campo) for parte, campo in enumerate(ANEXOS) if post.get(campo)]
    return [{"arquivo": campo, "video": post[campo].endswith(".mp4"), "parte": parte} for parte, campo in campos]


def _legenda(post):
    return pacotes.ler(post["pacote"]).arquivo("legenda").read_text(encoding="utf-8") if post.get("pacote") else ""


def _cartao(estado, post, pasta, agora):
    quando = fila.momento(post["quando"]).astimezone(agora.tzinfo)
    rede = fila.rede_de(post)
    prazo = fila.VALIDADE if rede == fila.DO_X else publicar.ATRASO_MAXIMO_DO_MARCADO
    limite = quando + prazo
    cartao = {
        "id": post["id"], "rede": rede, "nome": NOMES[rede], "quem_ve": QUEM_VE[rede],
        "estado": APROVADO if post["estado"] == "aprovado" else FALTA,
        "situacao": situacao(estado, post, pasta, agora), "passou": quando <= agora, "prazo_h": prazo.total_seconds() // 3600,
        "limite": f"{_dia(limite, agora)} às {limite:%H:%M}",
        "dia": _dia(quando, agora), "numero": quando.day, "hora": f"{quando:%H:%M}",
        "titulo": post.get("titulo", "") if rede == "youtube" else "", "partes": post["partes"],
        "midias": _midias(post), "aviso": post.get("aviso", ""),
        "capa": bool(post.get("pacote")), "legenda": "", "visto": "",
    }
    try:
        cartao |= {"visto": _visto(post, _selo_guardado(post, pasta)), "legenda": _legenda(post)}
        return cartao | {"problema": ", ".join(_problemas(post))}
    except ERROS as erro:
        return cartao | {"problema": f"não consegui abrir o conteúdo ({type(erro).__name__})"}


def _agora(pasta, agora):
    return (agora or datetime.now().astimezone()).astimezone(fila.fuso(pasta))


def montar(pasta, agora=None):
    agora, estado = _agora(pasta, agora), _trocar_o_que_mudou(pasta)
    posts = sorted(filter(_na_tela, estado["posts"]), key=lambda post: fila.momento(post["quando"]))
    cartoes = [_cartao(estado, post, pasta, agora) for post in posts]
    return {"itens": cartoes, "parado": (pasta / "PARAR").exists(), "lido": f"{agora:%H:%M}"}


def arquivo(pasta, numero, nome):
    post = next((p for p in filter(_na_tela, fila.ler(pasta)["posts"]) if p["id"] == numero), None)
    if post and post.get("pacote") and nome in ("video", "miniatura"):
        return item.pacote_do(post).arquivo(nome)
    if post and nome in ANEXOS and post.get(nome):
        return pasta / "anexos" / post[nome]
    return None


def refazendo(post):
    return bool(post.get("refazer")) and post["refazer"] == post.get("mostrado")


def _escolher(post, tocado, pasta):
    if "par" not in tocado:
        return
    if fila.rede_de(post) != "youtube" or not isinstance(tocado.get("teste"), list):
        raise Recusa("pedido ilegível")
    try:
        item.escolher(post, tocado["par"], tocado["teste"], pasta)
    except item.CapaNoCanal as erro:
        raise Recusa(str(erro)) from erro


def _ja_marcado(post, tocado, nome):
    if "par" in tocado and post.get("escolha") != {"par": tocado["par"], "teste": tocado.get("teste")}:
        raise Recusa(f"{nome}este vídeo já está marcado com outra escolha. Desfaça antes de trocar")
    return False


def _pode_marcar(post, nome):
    if refazendo(post):
        raise Recusa(f"{nome}as suas notas ainda não voltaram refeitas")


def _aprovar_um(estado, tocado, pasta, agora):
    post = next((p for p in estado["posts"] if p["id"] == tocado.get("id")), None)
    nome = f"{NOMES[fila.rede_de(post)]}: " if post else ""
    if not post or not (_na_tela(post) or post.get("visto") == tocado.get("visto")):
        raise Recusa(f"{nome}este item não espera mais o seu sim")
    if post.get("visto") == tocado.get("visto") and post["estado"] not in ("rascunho", "parado"):
        return _ja_marcado(post, tocado, nome)
    if post["estado"] == "aprovado" or _visto(post, _selo(post, pasta)) != tocado.get("visto"):
        raise Recusa(f"{nome}o conteúdo ou a hora mudou depois que a tela abriu. Veja o de agora")
    if situacao(estado, post, pasta, agora) != tocado.get("situacao"):
        raise Recusa(f"{nome}mudou se sai já ou depois. Confira de novo")
    _pode_marcar(post, nome)
    _escolher(post, tocado, pasta)
    achados = _problemas(post)
    if achados:
        raise Recusa(f"{nome}{', '.join(achados)}")
    if _do_x(post) and fila.momento(post["quando"]) < agora:
        post["quando"] = agora.isoformat()
    falha = fila.aprovar(post, post["partes"], pasta, agora) if _do_x(post) else item._aprovar([post], pasta, agora)
    if falha:
        raise Recusa(f"{nome}{falha}")
    post.update(visto=tocado["visto"], sins=post.get("sins", 0) + 1)
    return True


def aprovar(pasta, tocados, agora=None):
    if not isinstance(tocados, list) or not tocados or not all(isinstance(t, dict) and t.get("visto") for t in tocados):
        raise Recusa("pedido ilegível")
    agora = _agora(pasta, agora)
    with guarda.tranca(pasta):
        estado = fila.ler(pasta)
        try:
            novos = [t["id"] for t in tocados if _aprovar_um(estado, t, pasta, agora)]
        except ERROS as erro:
            raise Recusa(f"não consegui conferir o conteúdo ({type(erro).__name__})") from erro
        if novos:
            fila.gravar(estado, pasta)
    return novos


def _por_que_ficou(post):
    if post["estado"] in ("aprovado", "rascunho"):
        return "já saiu em parte" if post.get("enviados") else ""
    return FICOU[post["estado"]]


def _desfazer_um(post):
    if post["estado"] == "aprovado":
        fila._reprovar(post)
    fila._gastar_o_pedido(post)
    post.pop("visto", None)


def desfazer(pasta, numeros):
    if not isinstance(numeros, list) or not numeros:
        raise Recusa("pedido ilegível")
    with guarda.tranca(pasta):
        estado = fila.ler(pasta)
        posts = [post for post in estado["posts"] if post["id"] in numeros]
        desfeitos = [post for post in posts if not _por_que_ficou(post)]
        ficaram = [f"{NOMES[fila.rede_de(post)]} {motivo}" for post in posts if (motivo := _por_que_ficou(post))]
        if len(posts) != len(set(numeros)):
            ficaram.append("há item que não está mais na fila")
        if not desfeitos:
            raise Recusa(f"não deu para desfazer: {', '.join(ficaram)}")
        for post in desfeitos:
            _desfazer_um(post)
        fila.gravar(estado, pasta)
    return [post["id"] for post in desfeitos], ficaram
