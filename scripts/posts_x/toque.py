import html

from scripts.posts_x import conectar, fila, gasto, marcar, publicar, revisar, site, texto

NOMES = {"api": "API", "site": "robô"}
ROTULOS = {"api": "Postar pela API", "site": "Postar pelo robô"}
FORA = ("publicado", "enviando", "duvida")
TOPO = """<style>.t{{white-space:pre-wrap;border-left:3px solid #888;padding-left:12px}}img{{max-width:100%;border-radius:8px}}
section{{border-top:1px solid #888;margin-top:24px}}.a{{font-size:19px;font-weight:600}}</style>
<h1>Postar no X como @fromvinicius</h1>
<p><b>O que é:</b> os posts que você aprovou, exatamente como vão sair.</p>
<p><b>O que você decide:</b> por onde e a que hora cada um sai, e o toque no botão publica de verdade.</p>
<p><b>Pode deixar comigo:</b> aqui eu espero o seu sim.</p>
<p class="a">{recado}</p><p>{contas}</p>"""
RISCO = (
    "O robô usa o site do X, e a regra do X diz que automação assim “may result in the permanent suspension of "
    "your account”. Se o X pedir verificação ou a tela for diferente, ele para antes de clicar."
)


def pronto(caminho):
    conectado = bool(conectar.conectado())
    return conectado if caminho == "api" else conectado and site.PERFIL.exists()


def _contas():
    api = "API conectada" if pronto("api") else "API: falta você <a href='/conectar'>entrar no X</a>"
    robo = "robô com sessão guardada" if pronto("site") else "robô: falta você entrar na conta dele"
    return f"{api} · {robo}"


def _ja_foi(post, agenda):
    pela_metade = bool(agenda) and agenda["estado"] == "parado" and 0 < agenda["no_ar"] < agenda["total"]
    return bool(agenda and agenda["estado"] in FORA) or (post["estado"] == "postado" and not pela_metade)


def _quando(pasta, numero, hora):
    agora = marcar.agora_no_fuso(pasta)
    if not hora:
        return agora
    quando = marcar.momento_escolhido(pasta, f"{agora:%Y-%m-%d}", hora)
    marcar.conferir_vaga(pasta, numero, quando)
    return quando


def _pode(pasta, numero, caminho):
    if (pasta / "PARAR").exists():
        raise revisar.Recusa("está tudo parado")
    if caminho not in NOMES or not pronto(caminho):
        raise revisar.Recusa("esse caminho ainda não está pronto")
    post = next((p for p in revisar.mostrar(pasta)["posts"] if p["id"] == numero), None)
    cru = next((p["estado"] for p in revisar.ler(pasta)["posts"] if p["id"] == numero), None)
    if cru != "aprovado" or _ja_foi(post, marcar.agenda_de(fila.ler(pasta), numero)):
        raise revisar.Recusa("este post não está aprovado, ou já saiu")


def _resultado(pasta, numero):
    agenda = marcar.agenda_de(fila.ler(pasta), numero)
    if agenda["estado"] == "publicado":
        return "Saiu."
    if agenda["estado"] == "marcado":
        return f"Marcado para as {agenda['hora']}. O relógio manda em até 5 minutos, com 30 minutos entre um post e outro."
    return f"Não saiu: {agenda['aviso']} ({agenda['no_ar']} de {agenda['total']} no ar)."


def tocar(pasta, pedido, caminhos=None):
    numero, caminho = pedido.get("id"), pedido.get("caminho")
    if caminho == "tirar":
        marcar.tirar(pasta, numero)
        return "Tirado da agenda.", f"x-posts: o dono TIROU DA AGENDA {numero}"
    _pode(pasta, numero, caminho)
    quando = _quando(pasta, numero, pedido.get("hora"))
    versao = pedido.get("versao", "")
    visto = {"id": numero, "versao": int(versao) if versao.isdigit() else None}
    marcar.marcar(pasta, visto, quando, caminho)
    avisos = publicar.rodar(pasta, None, caminhos)
    recado = _resultado(pasta, numero)
    aviso = " | ".join(avisos) or f"x-posts: o dono TOCOU em {numero} pelo {NOMES[caminho]}. {recado}"
    return recado, aviso


def _custo(partes):
    envio = sum(gasto.de_uma_parte(parte["texto"], bool(parte["imagem"])) for parte in partes)
    valor = f"US$ {envio:.2f}".replace(".", ",")
    return f"Custo pela API: {valor} mais centavos da leitura que confere se já saiu. Pelo robô: só a leitura."


def _parte(parte, indice, total):
    imagem = parte["imagem"] and f'<img src="/app/img/{html.escape(parte["imagem"])}" alt="">'
    titulo = f"<p><b>Parte {indice} de {total}</b></p>" if total > 1 else ""
    return f'{titulo}<p class="t">{html.escape(texto.composto(parte["texto"]))}</p>{imagem or ""}'


def _botoes(post, nonce, marcado):
    ocultos = {"id": post["id"], "versao": post["versoes"][-1]["n"], "nonce": nonce}
    campos = "".join(f'<input type="hidden" name="{n}" value="{html.escape(str(v))}">' for n, v in ocultos.items())
    botoes = "".join(
        f'<button name="caminho" value="{nome}"{"" if pronto(nome) else " disabled"}>{rotulo}</button>'
        for nome, rotulo in ROTULOS.items()
    )
    tirar = '<button name="caminho" value="tirar">Tirar da agenda</button>' if marcado else ""
    hora = '<label>Hora de hoje (vazio = agora)<input type="time" name="hora"></label>'
    return f'<form method="post" action="/postar">{campos}{hora}{botoes}{tirar}</form><p><small>{RISCO}</small></p>'


def _situacao(post, agenda):
    if not agenda:
        return "Já saiu no X." if post["estado"] == "postado" else "Aprovado, ainda não marcado."
    links = " ".join(f'<a href="{html.escape(link)}">ver</a>' for link in agenda["links"])
    partes = f"{agenda['estado']} · {agenda['dia']} {agenda['hora']} · {agenda['no_ar']} de {agenda['total']} no ar"
    return f"{partes} {links} {html.escape(agenda['aviso'])}"


def _cartao(post, agenda, nonce):
    versao = post["versoes"][-1]
    partes = [parte for parte in (versao, versao.get("resposta")) if parte]
    corpo = "".join(_parte(parte, indice, len(partes)) for indice, parte in enumerate(partes, 1))
    saiu = _ja_foi(post, agenda)
    marcado = bool(agenda) and agenda["estado"] == "marcado"
    acao = "" if saiu else f"<p>{_custo(partes)}</p>{_botoes(post, nonce, marcado)}"
    titulo = f"<h2>{html.escape(post['titulo'])} · versão {versao['n']}</h2>"
    return f"<section>{titulo}<p><b>{_situacao(post, agenda)}</b></p>{corpo}{acao}</section>"


def pagina(pasta, nonce, recado=""):
    estado = fila.ler(pasta)
    cartoes = [
        _cartao(post, marcar.agenda_de(estado, post["id"]), nonce)
        for post in revisar.mostrar(pasta)["posts"]
        if post["estado"] in ("aprovado", "postado")
    ]
    nada = "" if cartoes else "<p>Nenhum post aprovado esperando.</p>"
    parado = "Está tudo parado. " if (pasta / "PARAR").exists() else ""
    return TOPO.format(recado=html.escape(parado + recado), contas=_contas()) + "".join(cartoes) + nada + "</body>"
