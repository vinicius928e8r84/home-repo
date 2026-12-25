from datetime import datetime, timedelta

from scripts.coletor import guarda
from scripts.posts_x import fila, publicar, revisar, texto

SUGESTAO = "12:00"
EM_ANDAMENTO = ("enviando", "duvida", "publicado")
FOLGA_DO_TOQUE = timedelta(minutes=2)


def agora_no_fuso(pasta):
    return datetime.now().astimezone().astimezone(fila.fuso(pasta))


def momento_escolhido(pasta, dia, hora):
    try:
        lido = datetime.strptime(f"{dia} {hora}", "%Y-%m-%d %H:%M")
    except ValueError:
        raise revisar.Recusa("escolha o dia e a hora") from None
    zona = fila.fuso(pasta)
    quando = lido.replace(tzinfo=zona) if zona else lido.astimezone()
    if quando < agora_no_fuso(pasta) - FOLGA_DO_TOQUE:
        raise revisar.Recusa("esse horário já passou, escolha outro")
    return quando


def da_revisao(estado, numero):
    return next((p for p in reversed(estado["posts"]) if p.get("revisao") == numero), None)


def _partes(versao):
    return [parte for parte in (versao, versao.get("resposta")) if parte]


def _conferir(versao):
    for parte in _partes(versao):
        achados = texto.problemas(parte["texto"])
        if achados:
            raise revisar.Recusa(f"o texto não passa na conferência: {', '.join(achados)}")


def _imagem(pasta, parte):
    if not parte or not parte["imagem"]:
        return None
    return fila._guardar_anexo(pasta / "revisar/img" / parte["imagem"], pasta)[0]


def _pedido(post, versao, quando):
    partes = [texto.composto(parte["texto"]) for parte in _partes(versao)]
    origem = fila.PRIVADA if post.get("marca") else "aberta"
    anexo = versao["imagem"]
    return {"partes": partes, "quando": quando.isoformat(), "origem": origem, "peca": post.get("peca"), "anexo": anexo}


def _entrada(estado, pasta, post, pedido):
    antiga = da_revisao(estado, post["id"])
    if antiga and (antiga["estado"] in EM_ANDAMENTO or antiga.get("enviados")):
        raise revisar.Recusa("este post já começou a sair, não dá para marcar de novo")
    if antiga:
        estado["posts"].remove(antiga)
    anexo = pedido["anexo"] and str(pasta / "revisar/img" / pedido["anexo"])
    try:
        novo = fila.incluir(estado, pedido | {"anexo": anexo}, pasta, agora_no_fuso(pasta))
    except ValueError as erro:
        raise revisar.Recusa(str(erro)) from None
    if antiga:
        novo["pedido"] = antiga.get("pedido", 1)
    return novo


def _marcar(pasta, numero, versao_vista, quando):
    with guarda.tranca(pasta):
        dados = revisar.ler(pasta)
        post = revisar._achar(dados, numero)
        versao = revisar._conferir_base(post, {"versao": versao_vista})
        _conferir(versao)
        estado = fila.ler(pasta)
        pedido = _pedido(post, versao, quando)
        novo = _entrada(estado, pasta, post, pedido)
        novo |= {"revisao": numero, "versao": versao["n"]}
        resposta = versao.get("resposta")
        novo["anexo_resposta"] = _imagem(pasta, resposta)
        achado = fila.aprovar(novo, novo["partes"], pasta, agora_no_fuso(pasta))
        if achado:
            raise revisar.Recusa(achado)
        post["estado"] = "aprovado"
        fila.gravar(estado, pasta)
        revisar.gravar(pasta, dados)
    return novo


def agendar(pasta, pedido):
    quando = momento_escolhido(pasta, pedido.get("dia"), pedido.get("hora"))
    _marcar(pasta, pedido.get("id"), pedido.get("versao"), quando)
    return {}, f"x-posts: o dono AGENDOU {pedido.get('id')} para {pedido.get('dia')} {pedido.get('hora')}"


def tirar(pasta, numero):
    with guarda.tranca(pasta):
        estado = fila.ler(pasta)
        post = da_revisao(estado, numero)
        if not post or post["estado"] == "rascunho":
            return False
        if post["estado"] in EM_ANDAMENTO:
            raise revisar.Recusa("este post já saiu ou está saindo")
        fila.desfazer(estado, post["id"])
        post.pop("aviso", None)
        fila.gravar(estado, pasta)
    return True


def desligado_por_que(pasta):
    if (pasta / "PARAR").exists():
        return "tudo parado"
    if not (pasta / "LIGADO-api").exists():
        return "o envio automático está desligado, nada sai por aqui"
    return ""


def agora(pasta, pedido, caminhos=None):
    motivo = desligado_por_que(pasta)
    if motivo:
        raise revisar.Recusa(motivo)
    numero = pedido.get("id")
    _marcar(pasta, numero, pedido.get("versao"), agora_no_fuso(pasta))
    avisos = publicar.rodar(pasta, None, caminhos)
    estado = fila.ler(pasta)
    post = da_revisao(estado, numero)
    saiu = post["estado"] == "publicado"
    resposta = {"publicado": saiu, "links": post.get("links", []), "aviso": post.get("aviso", "")}
    if not saiu and post["estado"] == "aprovado":
        resposta["aviso"] = _por_que_esperou(estado)
    return resposta, " | ".join(avisos) or f"x-posts: o dono mandou POSTAR AGORA {numero} ({post['estado']})"


def _por_que_esperou(estado):
    if fila.com(estado, "duvida"):
        return "há um post em dúvida: a fila inteira espera a gente conferir"
    return "ainda não saiu (intervalo de 30 min entre posts ou outro na frente), sai em seguida"


def parar(pasta, _=None):
    guarda.trocar(pasta / "PARAR", "")
    return {}, "x-posts: o dono tocou em PARAR TUDO"


def soltar(pasta, _=None):
    with guarda.tranca(pasta):
        estado = fila.ler(pasta)
        limite = agora_no_fuso(pasta)
        for post in fila.com(estado, "aprovado"):
            if post.get("revisao") and fila.momento(post["quando"]) < limite:
                fila.desfazer(estado, post["id"])
                post["aviso"] = "o horário passou enquanto estava tudo parado"
        fila.gravar(estado, pasta)
        (pasta / "PARAR").unlink(missing_ok=True)
    return {}, "x-posts: o dono voltou a LIGAR a fila depois do Parar tudo"


def agenda_de(estado, numero):
    post = da_revisao(estado, numero)
    if not post or (post["estado"] in ("rascunho", "recusado") and not post.get("aviso")):
        return None
    nomes = {"aprovado": "marcado", "rascunho": "parado", "recusado": "parado"}
    quando = fila.momento(post["quando"])
    campos = {"estado": nomes.get(post["estado"], post["estado"]), "dia": f"{quando:%Y-%m-%d}", "hora": f"{quando:%H:%M}"}
    campos |= {"no_ar": len(post["enviados"]), "total": len(post["partes"]), "links": post.get("links", [])}
    return campos | {"aviso": post.get("aviso", "") if post["estado"] != "aprovado" else ""}
