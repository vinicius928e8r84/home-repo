import hashlib
import json
from datetime import datetime, timedelta

from scripts.coletor import guarda
from scripts.posts_x import fila, publicar, revisar, texto

SUGESTAO = "12:00"
EM_ANDAMENTO = ("enviando", "duvida", "publicado")
PEDIDOS_LEMBRADOS = 200
FOLGA_DO_TOQUE = timedelta(minutes=2)
ABERTOS = fila.ABERTOS
abertos_a_mao = fila.abertos_a_mao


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


def partes_de(versao):
    return [parte for parte in (versao, versao.get("resposta")) if parte]


def selo_da_tela(pasta, versao):
    vistas = [versao["n"]]
    for parte in partes_de(versao):
        arquivo = parte["imagem"] and pasta / "revisar/img" / parte["imagem"]
        imagem = hashlib.sha256(arquivo.read_bytes()).hexdigest() if arquivo and arquivo.is_file() else parte["imagem"]
        vistas.append([texto.composto(parte["texto"]), imagem])
    return hashlib.sha256(json.dumps(vistas).encode()).hexdigest()


def _conferir_tela(pasta, versao, visto):
    if visto is not None and visto != selo_da_tela(pasta, versao):
        raise revisar.Recusa("o post mudou depois que a tela abriu. Nada foi enviado, confira de novo")


def _conferir(versao):
    for parte in partes_de(versao):
        if texto.tem_link(parte["texto"]):
            raise revisar.Recusa("tem link: o app ainda não manda post com link")
        achados = texto.problemas(parte["texto"])
        if achados:
            raise revisar.Recusa(f"o texto não passa na conferência: {', '.join(achados)}")


def _imagem(pasta, parte):
    if not parte or not parte["imagem"]:
        return None
    return fila._guardar_anexo(pasta / "revisar/img" / parte["imagem"], pasta)[0]


def _pedido(post, versao, quando):
    partes = [texto.composto(parte["texto"]) for parte in partes_de(versao)]
    origem = fila.PRIVADA if post.get("marca") else "aberta"
    anexo = versao["imagem"]
    return {"partes": partes, "quando": quando.isoformat(), "origem": origem, "peca": post.get("peca"), "anexo": anexo}


def _continuar(antiga, pedido):
    ja = len(antiga["enviados"])
    if pedido["partes"][:ja] != antiga["partes"][:ja]:
        raise revisar.Recusa("a parte que já está no ar não pode mudar")
    antiga.update(partes=pedido["partes"], quando=pedido["quando"])
    antiga.pop("aviso", None)
    return antiga


def _entrada(estado, pasta, post, pedido):
    antiga = da_revisao(estado, post["id"])
    if antiga and antiga["estado"] in EM_ANDAMENTO:
        raise revisar.Recusa("este post já saiu ou está saindo, não dá para marcar de novo")
    if antiga and antiga.get("enviados"):
        return _continuar(antiga, pedido)
    if antiga:
        estado["posts"].remove(antiga)
    anexo = pedido["anexo"] and str(pasta / "revisar/img" / pedido["anexo"])
    try:
        novo = fila.incluir(estado, pedido | {"anexo": anexo}, pasta, agora_no_fuso(pasta))
    except ValueError as erro:
        raise revisar.Recusa(str(erro)) from None
    if antiga:
        novo |= {"pedido": antiga.get("pedido", 1), "criado_em": antiga["criado_em"]}
    return novo


def _conferir_situacao(pasta, post, toque):
    if post["estado"] == "recusado":
        raise revisar.Recusa("você recusou este post: toque em Recuperar antes")
    if toque and post["estado"] not in ("aprovado", "para revisar"):
        raise revisar.Recusa("o post mudou depois que a tela abriu. Nada foi enviado, confira de novo")
    revisar.conferir_que_nao_saiu(pasta, post)


def _lembrar_pedido(estado, uid):
    if uid:
        estado["toques_vistos"] = [u for u in estado.get("toques_vistos", []) if u != uid][-PEDIDOS_LEMBRADOS:] + [uid]


def _conferir_pedido(estado, numero, uid):
    atual = da_revisao(estado, numero) or {}
    vale = atual.get("estado") == "aprovado" and atual.get("uid_do_toque") == uid
    if uid and uid in estado.get("toques_vistos", []) and not vale:
        raise revisar.Recusa("você já desfez este pedido. Ele ficou fora da agenda")


def marcar(pasta, pedido, quando, toque=None):
    numero = pedido.get("id")
    with guarda.tranca(pasta):
        if numero in abertos_a_mao(pasta):
            raise revisar.Recusa("você abriu o X para postar este à mão: diga no /postar se postou ou libere")
        dados = revisar.ler(pasta)
        post = revisar._achar(dados, numero)
        versao = revisar._conferir_base(post, pedido)
        _conferir(versao)
        _conferir_tela(pasta, versao, pedido.get("selo") if toque else None)
        estado = fila.ler(pasta)
        _conferir_situacao(pasta, post, toque)
        _conferir_pedido(estado, numero, pedido.get("pedido"))
        novo = _entrada(estado, pasta, post, _pedido(post, versao, quando))
        novo |= {"revisao": numero, "versao": versao["n"], "barra": revisar.selo_da_barra(pasta, numero)}
        resposta = versao.get("resposta")
        novo["anexo_resposta"] = _imagem(pasta, resposta)
        achado = fila.aprovar(novo, novo["partes"], pasta, agora_no_fuso(pasta))
        if achado:
            raise revisar.Recusa(achado)
        if toque:
            novo |= {"caminho": toque, "toque": toque}
        novo["uid_do_toque"] = pedido.get("pedido")
        _lembrar_pedido(estado, novo["uid_do_toque"])
        post["estado"] = "aprovado"
        fila.gravar(estado, pasta)
        revisar.gravar(pasta, dados)
    return novo


def conferir_vaga(pasta, numero, quando):
    for outro in fila.com(fila.ler(pasta), "aprovado"):
        perto = abs(fila.momento(outro["quando"]) - quando) < publicar.ESPACO
        if perto and outro.get("revisao") != numero:
            raise revisar.Recusa("já há um post marcado a menos de 30 minutos desse horário")


def agendar(pasta, pedido):
    quando = momento_escolhido(pasta, pedido.get("dia"), pedido.get("hora"))
    conferir_vaga(pasta, pedido.get("id"), quando)
    marcar(pasta, pedido, quando)
    aviso = f"x-posts: o dono AGENDOU {pedido.get('id')} para {pedido.get('dia')} {pedido.get('hora')}"
    return {"aviso": desligado_por_que(pasta)}, aviso


def _esquecer_atrasado(pasta, estado, uid):
    if uid:
        _lembrar_pedido(estado, uid)
        fila.gravar(estado, pasta)


def tirar(pasta, numero, anula=None):
    with guarda.tranca(pasta):
        estado = fila.ler(pasta)
        _esquecer_atrasado(pasta, estado, anula)
        post = da_revisao(estado, numero)
        if not post or post["estado"] == "rascunho":
            return False
        if post["estado"] in EM_ANDAMENTO:
            raise revisar.Recusa("este post já saiu ou está saindo")
        if post["enviados"] and "selo" not in post:
            return False
        fila.largar(estado, post)
        fila.gravar(estado, pasta)
    return True


def comecou_a_sair(pasta, numero):
    post = da_revisao(fila.ler(pasta), numero)
    return bool(post) and post["estado"] in EM_ANDAMENTO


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
    marcar(pasta, pedido, agora_no_fuso(pasta))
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


def _tirar_do_pc(estado):
    clicados = {r.get("ficha") for r in estado["registro"] if r["situacao"] == "tentando"}
    for post in fila.com(estado, "enviando"):
        if "pc" not in post:
            continue
        if post["pc"]["ficha"] in clicados:
            post["pc"]["cancelado"] = True
        else:
            publicar._parou(post, "parado", "você parou tudo enquanto o PC estava com ele")


def soltar(pasta, _=None):
    with guarda.tranca(pasta):
        estado = fila.ler(pasta)
        limite = agora_no_fuso(pasta)
        for post in fila.com(estado, "aprovado"):
            if post.get("revisao") and fila.momento(post["quando"]) < limite:
                fila.desfazer(estado, post["id"])
                post["aviso"] = "o horário passou enquanto estava tudo parado"
        _tirar_do_pc(estado)
        fila.gravar(estado, pasta)
        (pasta / "PARAR").unlink(missing_ok=True)
    return {}, "x-posts: o dono voltou a LIGAR a fila depois do Parar tudo"


def _situacao(post):
    atrasado = datetime.now().astimezone() - fila.momento(post["quando"]) > publicar.ATRASO_MAXIMO_DO_MARCADO
    if post["estado"] == "aprovado" and atrasado:
        return "parado", "passou do horário sem sair, marque de novo"
    nomes = {"aprovado": "marcado", "rascunho": "parado", "recusado": "parado"}
    aviso = "" if post["estado"] == "aprovado" else post.get("aviso", "")
    return nomes.get(post["estado"], post["estado"]), aviso


def agenda_de(estado, numero):
    post = da_revisao(estado, numero)
    calado = post and not post["enviados"] and not post.get("aviso")
    if not post or (post["estado"] in ("rascunho", "recusado") and calado):
        return None
    situacao, aviso = _situacao(post)
    quando = fila.momento(post["quando"])
    campos = {"estado": situacao, "dia": f"{quando:%Y-%m-%d}", "hora": f"{quando:%H:%M}"}
    campos |= {"no_ar": len(post["enviados"]), "total": len(post["partes"]), "links": post.get("links", [])}
    return campos | {"aviso": aviso}


def impedimento_a_mao(estado, numero):
    ficha = agenda_de(estado, numero)
    if not ficha:
        return ""
    if ficha["estado"] == "marcado":
        return f"Está marcado para sair sozinho em {ficha['dia']} às {ficha['hora']}. Tire da agenda primeiro."
    if ficha["estado"] in ("enviando", "duvida"):
        return "Não sei se este post já saiu. Confira no X e não poste de novo."
    if ficha["estado"] == "publicado":
        return "Este post já saiu."
    return "Este post saiu pela metade. Confira no X antes de fazer qualquer coisa." if ficha["no_ar"] else ""


def abrir_a_mao(pasta, numero, aparelho, conferir):
    with guarda.tranca(pasta):
        abertos = abertos_a_mao(pasta)
        motivo = impedimento_a_mao(fila.ler(pasta), numero) or conferir()
        if not motivo and abertos.get(numero, aparelho) != aparelho:
            motivo = "o X já foi aberto para este post em outro aparelho. Toque em Já postei lá, ou libere no Postar"
        if motivo:
            raise revisar.Recusa(motivo)
        guarda.trocar(pasta / ABERTOS, json.dumps(abertos | {numero: aparelho}))


def esquecer_a_mao(pasta, numero):
    abertos = abertos_a_mao(pasta)
    abertos.pop(numero, None)
    guarda.trocar(pasta / ABERTOS, json.dumps(abertos))


def soltar_a_mao(pasta, numero):
    with guarda.tranca(pasta):
        esquecer_a_mao(pasta, numero)
