import html
import subprocess
from urllib.parse import quote

from scripts.posts_x import checks, conectar, fila, gasto, mao, marcar, midia, publicar, revisar, site, texto

NOMES = {"api": "API", "site": "robô"}
POR_ONDE = {"api": "pela API", "site": "pelo robô"}
ROTULOS = {"api": "Postar pela API", "site": "Postar pelo robô"}
PROVADO = "PROVADO-site"
PROVAS = {"texto", "imagem", "thread"}
FORA = ("publicado", "enviando", "duvida")
TOPO = """<style>.t{{white-space:pre-wrap;border-left:3px solid #888;padding-left:12px}}img,video{{max-width:100%;border-radius:8px}}
section{{border-top:1px solid #888;margin-top:24px}}.a{{font-size:19px;font-weight:600}}</style>
<h1>Postar no X como @fromvinicius</h1>
<p><b>O que é:</b> os posts que você aprovou, exatamente como vão sair.</p>
<p><b>O que você decide:</b> por onde e a que hora cada um sai, e o toque no botão publica de verdade.</p>
<p><b>Pode deixar comigo:</b> aqui eu espero o seu sim.</p>
<p class="a">{recado}</p><p>{contas}</p>"""
SO_ESTE = "Este toque envia só este post, mesmo com o envio automático desligado."
RISCO = (
    "O robô usa o site do X, e a regra do X diz que automação assim “may result in the permanent suspension of "
    "your account”. Se o X pedir verificação ou a tela for diferente, ele não clica. Se for depois do clique, "
    "ele para e avisa para você conferir."
)


def pronto(caminho):
    conectado = bool(conectar.conectado())
    return conectado if caminho == "api" else conectado and site.com_sessao()


def provado(pasta, caminho):
    if caminho != "site":
        return True
    try:
        return set((pasta / PROVADO).read_text(encoding="utf-8").split()) >= PROVAS
    except (OSError, UnicodeDecodeError):
        return False


def _serve(pasta, caminho):
    return pronto(caminho) and provado(pasta, caminho)


def relogio_ligado():
    comando = ["systemctl", "--user", "is-active", "--quiet", "posts-x-publicar.timer"]
    try:
        return subprocess.run(comando, check=False, timeout=10).returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def _parado(pasta, nome):
    arquivo = pasta / f"PARADO-{nome}"
    return arquivo.read_text(encoding="utf-8") or "sem motivo anotado" if arquivo.exists() else ""


def _contas(pasta):
    api = "API conectada" if pronto("api") else "API: falta você <a href='/conectar'>entrar no X</a>"
    robo = "robô com sessão guardada" if pronto("site") else "robô: falta você entrar na conta dele"
    if _parado(pasta, "site"):
        robo = f"robô PARADO: {html.escape(_parado(pasta, 'site'))}. Fica parado até a gente olhar"
    return f"{api} · {robo}"


def _ja_foi(post, ficha):
    pela_metade = bool(ficha) and ficha["estado"] in ("parado", "marcado") and 0 < ficha["no_ar"] < ficha["total"]
    return bool(ficha and ficha["estado"] in FORA) or (post["estado"] == "postado" and not pela_metade)


def _quando(pasta, numero, hora, dia=None):
    agora = marcar.agora_no_fuso(pasta)
    if not hora and not dia:
        return agora
    if not relogio_ligado():
        raise revisar.Recusa("o relógio ainda não está ligado: deixe a hora vazia para postar agora")
    quando = marcar.momento_escolhido(pasta, dia or f"{agora:%Y-%m-%d}", hora)
    marcar.conferir_vaga(pasta, numero, quando)
    return quando


def _solto(pasta):
    if (pasta / "PARAR").exists():
        raise revisar.Recusa("está tudo parado")


def _pode(pasta, pedido, estados=("aprovado",)):
    numero, caminho = pedido.get("id"), pedido.get("caminho")
    if fila.com(fila.ler(pasta), "duvida"):
        raise revisar.Recusa("há um post em dúvida: nada sai até a gente conferir")
    if caminho not in NOMES or not _serve(pasta, caminho) or _parado(pasta, caminho):
        raise revisar.Recusa("esse caminho não está pronto")
    post = next((p for p in revisar.mostrar(pasta)["posts"] if p["id"] == numero), None)
    cru = next((p["estado"] for p in revisar.ler(pasta)["posts"] if p["id"] == numero), None)
    if cru not in estados or _ja_foi(post, marcar.agenda_de(fila.ler(pasta), numero)):
        raise revisar.Recusa("este post não está aprovado, ou já saiu")
    if caminho == "site" and marcar.tem_video(post["versoes"][-1]):
        raise revisar.Recusa("o robô ainda não posta vídeo")
    if pedido.get("selo") != marcar.selo_da_tela(pasta, post["versoes"][-1]):
        raise revisar.Recusa("o post mudou depois que a tela abriu. Nada foi enviado, confira de novo")


def _resultado(pasta, numero):
    estado = fila.ler(pasta)
    ficha = marcar.agenda_de(estado, numero)
    if not ficha:
        return "Não saiu: o post saiu da agenda enquanto a imagem subia."
    if ficha["estado"] == "publicado":
        return "Saiu."
    if ficha["estado"] in ("duvida", "enviando"):
        return f"NÃO SEI se saiu. Confira no X e não poste de novo à mão. ({ficha['aviso']})"
    if ficha["estado"] != "marcado" and ficha["no_ar"]:
        resto = "Não poste de novo à mão, o mesmo botão manda só o que falta"
        return f"Saiu PELA METADE: {ficha['no_ar']} de {ficha['total']} no ar. {resto}. ({ficha['aviso']})"
    if ficha["estado"] != "marcado":
        return f"Não saiu: {ficha['aviso']} ({ficha['no_ar']} de {ficha['total']} no ar)."
    if (pasta / "PARAR").exists():
        return "Ainda não saiu: o botão de parar está ligado e nada sai até você voltar a ligar."
    if fila.com(estado, "duvida"):
        return "Ainda não saiu: há um post em dúvida e a fila inteira espera a gente conferir."
    regras = "30 minutos entre posts e no máximo 7 partes por dia. Se passar 2 h sem sair, vence"
    return f"Marcado para as {ficha['hora']}. O relógio tenta a cada 5 minutos, com {regras}."


def _sem_relogio(pasta, numero):
    ficha = marcar.agenda_de(fila.ler(pasta), numero)
    if not ficha or ficha["estado"] != "marcado" or relogio_ligado():
        return ""
    marcar.tirar(pasta, numero)
    if (pasta / "PARAR").exists():
        return "NÃO SAIU: o botão de parar está ligado. Volte a ligar e toque de novo."
    if fila.com(fila.ler(pasta), "duvida"):
        return "NÃO SAIU: há um post em dúvida e a fila inteira espera a gente conferir."
    return "NÃO SAIU: há um intervalo de 30 minutos entre posts ou outro na frente. Toque de novo mais tarde."


def tocar(pasta, pedido, caminhos=None):
    numero, caminho = pedido.get("id"), pedido.get("caminho")
    if caminho == "tirar":
        marcar.tirar(pasta, numero)
        return "Tirado da agenda.", f"x-posts: o dono TIROU DA AGENDA {numero}"
    if caminho == "liberar":
        marcar.soltar_a_mao(pasta, numero)
        return "Liberado para a API e o robô.", f"x-posts: o dono disse que NÃO postou à mão {numero}"
    _solto(pasta)
    _pode(pasta, pedido)
    quando = _quando(pasta, numero, pedido.get("hora"))
    if not pedido.get("hora"):
        checks.barrar_reserva(pasta, numero, caminho)
    versao = pedido.get("versao", "")
    visto = {"id": numero, "versao": int(versao) if versao.isdigit() else None, "selo": pedido.get("selo")}
    marcar.marcar(pasta, visto, quando, caminho)
    avisos = publicar.rodar(pasta, None, caminhos)
    recado = _sem_relogio(pasta, numero) or _resultado(pasta, numero)
    aviso = " | ".join(avisos) or f"x-posts: o dono TOCOU em {numero} pelo {NOMES[caminho]}. {recado}"
    return recado, aviso


def _agendado(pasta, numero, quando, caminho):
    hora = f"{quando:%d/%m} às {quando:%H:%M}"
    aviso = f"sai sozinho {POR_ONDE[caminho]} em {hora}. Para desistir, tire da agenda"
    if (pasta / "PARAR").exists():
        aviso = f"dia guardado para {hora}. Está tudo parado: nada sai até você voltar a enviar"
    return {"aviso": aviso}, f"x-posts: o dono AGENDOU com o toque dele {numero} para {hora}"


def pelo_app(pasta, acao, pedido, caminhos=None):
    numero, agendar = pedido.get("id"), acao == "agendar"
    if agendar and not (pedido.get("dia") and pedido.get("hora")):
        raise revisar.Recusa("escolha o dia e a hora")
    if not agendar:
        _solto(pasta)
    caminho = pedido.get("caminho") or "api"
    _pode(pasta, pedido | {"caminho": caminho}, ("aprovado", "para revisar"))
    checks.barrar(pasta, numero, pedido.get("ciente") is True or "caminho" not in pedido)
    quando = _quando(pasta, numero, pedido.get("hora"), pedido.get("dia")) if agendar else marcar.agora_no_fuso(pasta)
    marcar.marcar(pasta, pedido, quando, caminho)
    if agendar:
        return _agendado(pasta, numero, quando, caminho)
    avisos = publicar.rodar(pasta, None, caminhos)
    recado = _sem_relogio(pasta, numero) or _resultado(pasta, numero)
    ficha = marcar.agenda_de(fila.ler(pasta), numero)
    saiu = bool(ficha) and ficha["estado"] == "publicado"
    resposta = {"publicado": saiu, "links": ficha["links"] if ficha else [], "aviso": "" if saiu else recado}
    return resposta, " | ".join(avisos) or f"x-posts: o dono mandou POSTAR AGORA {numero} {POR_ONDE[caminho]}. {recado}"


def _custo(partes):
    envio = sum(gasto.de_uma_parte(parte["texto"], bool(parte["imagem"])) for parte in partes)
    valor = f"US$ {envio:.2f}".replace(".", ",")
    return f"Custo pela API: {valor} mais centavos da leitura que confere se já saiu. Pelo robô: só a leitura."


def _midia(nome):
    if midia.eh_video(nome):
        return f'<video controls playsinline preload="metadata" poster="/app/img/{midia.capa_de(nome)}" src="/app/img/{nome}"></video>'
    return f'<img src="/app/img/{nome}" alt="">'


def _parte(parte, indice, total):
    imagem = parte["imagem"] and _midia(html.escape(parte["imagem"]))
    titulo = f"<p><b>Parte {indice} de {total}</b></p>" if total > 1 else ""
    return f'{titulo}<p class="t">{html.escape(texto.composto(parte["texto"]))}</p>{imagem or ""}'


def _a_mao(numero, aberto, endereco):
    destino = endereco and html.escape(f"{endereco}?post={quote(numero)}")
    if not aberto:
        return f'<p><a href="{destino}">Postar à mão (você toca no X)</a></p>' if destino else ""
    feito = destino and f' <a href="{destino}">Já postei</a>'
    soltar = '<button name="caminho" value="liberar">Não postei, liberar</button>'
    return f"<p>Você abriu o X para postar este à mão.{feito}</p>{soltar}"


def _botoes(pasta, post, tela, marcado):
    versao = post["versoes"][-1]
    ocultos = {"id": post["id"], "versao": versao["n"], "selo": marcar.selo_da_tela(pasta, versao), "nonce": tela["nonce"]}
    campos = "".join(f'<input type="hidden" name="{n}" value="{html.escape(str(v))}">' for n, v in ocultos.items())
    aberto = marcar.abertos_a_mao(pasta).get(post["id"])
    botoes = "".join(
        f'<button name="caminho" value="{nome}"{"" if not aberto and _serve(pasta, nome) and not _parado(pasta, nome) else " disabled"}>{rotulo if nome == "api" or _serve(pasta, nome) else "Robô: ainda não"}</button>'
        for nome, rotulo in ROTULOS.items()
    )
    tirar = '<button name="caminho" value="tirar">Tirar da agenda</button>' if marcado else ""
    hora = '<label>Hora de hoje (vazio = agora)<input type="time" name="hora"></label>'
    return f'<form method="post" action="/postar">{campos}{hora}{botoes}{tirar}{_a_mao(post["id"], aberto, tela["a_mao"])}</form><p><small>{SO_ESTE} {RISCO}</small></p>'


def _sem_toque(pasta, estado, numero):
    post = marcar.da_revisao(estado, numero)
    return not post.get("toque") and not (pasta / f"LIGADO-{publicar.caminho_de(estado, post)}").exists()


def _situacao(post, ficha, falta_o_toque):
    if not ficha:
        return "Já saiu no X." if post["estado"] == "postado" else "Aprovado, ainda não marcado."
    links = " ".join(f'<a href="{html.escape(link)}">ver</a>' for link in ficha["links"])
    partes = f"{ficha['estado']} · {ficha['dia']} {ficha['hora']} · {ficha['no_ar']} de {ficha['total']} no ar"
    falta = "Não sai sozinho: falta o seu toque." if falta_o_toque else ""
    if ficha["estado"] in ("duvida", "enviando"):
        falta = "NÃO SEI se saiu: confira no X e não poste de novo à mão."
    return f"{partes} {links} {html.escape(ficha['aviso'])} {falta}"


def _cartao(pasta, post, estado, tela):
    ficha = marcar.agenda_de(estado, post["id"])
    versao = post["versoes"][-1]
    partes = marcar.partes_de(versao)
    corpo = "".join(_parte(parte, indice, len(partes)) for indice, parte in enumerate(partes, 1))
    marcado = bool(ficha) and ficha["estado"] == "marcado"
    a_mao = not (ficha and ficha["no_ar"]) and mao.ja_anotado(pasta, {"texto": versao["texto"], "peca": post.get("peca")})
    if marcar.impedimento_a_mao(estado, post["id"]):
        tela = tela | {"a_mao": ""}
    acao = "" if a_mao or _ja_foi(post, ficha) else f"<p>{_custo(partes)}</p>{_botoes(pasta, post, tela, marcado)}"
    titulo = f"<h2>{html.escape(post['titulo'])} · versão {versao['n']}</h2>"
    situacao = "Já saiu no X." if a_mao else _situacao(post, ficha, marcado and _sem_toque(pasta, estado, post["id"]))
    return f"<section id=\"post-{html.escape(post['id'])}\">{titulo}<p><b>{situacao}</b></p>{corpo}{acao}</section>"


def pagina(pasta, nonce, recado="", a_mao=""):
    estado = fila.ler(pasta)
    tela = {"nonce": nonce, "a_mao": a_mao}
    cartoes = [
        _cartao(pasta, post, estado, tela)
        for post in revisar.mostrar(pasta)["posts"]
        if post["estado"] in ("aprovado", "postado")
    ]
    nada = "" if cartoes else "<p>Nenhum post aprovado esperando.</p>"
    parado = "Está tudo parado. " if (pasta / "PARAR").exists() else ""
    return TOPO.format(recado=html.escape(parado + recado), contas=_contas(pasta)) + "".join(cartoes) + nada + "</body>"
