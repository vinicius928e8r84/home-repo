import argparse
import re
import secrets
import threading
from collections import deque
from http.server import ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, quote, urlsplit

from scripts.coletor import x_entrada
from scripts.posts_x import checks, conectar, conferir, dono, escolha, fila, gasto, mao, marcar, midia, na_mao, publicar, revisar, robo_pc, toque
from scripts.posts_x.trecho import entregar

PORTA = 4490
MAO_NA_REDE = 8490
NOME_DE_ARQUIVO = re.compile(r"[\w-]+(?:\.[\w-]+)+")
TIPOS = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8", ".css": "text/css; charset=utf-8"}
TIPOS |= {".json": "application/json", ".webmanifest": "application/manifest+json", ".png": "image/png", ".svg": "image/svg+xml"}
TIPOS |= {".woff2": "font/woff2", ".mjs": TIPOS[".js"]}
CAPA = re.compile(r"[0-9a-f]{12}\.jpg")
DA_MIDIA = {".png": "image/png", ".jpg": "image/jpeg", ".mp4": "video/mp4"}
PUBLICA = ("agora", "conferir")
PRESAS_PELO_ROBO = ("comentar", "editar", "recusar", "agora", "agendar", "mao", "postei")


def _url(nome):
    return nome and f"img/{nome}"


def _capa(nome):
    return {"capa": _url(midia.capa_de(nome))} if midia.eh_video(nome) else {}


def _partes(versao):
    return [{"texto": p["texto"], "imagem": _url(p["imagem"])} | _capa(p["imagem"]) for p in marcar.partes_de(versao)]


def _anterior(post):
    if len(post["versoes"]) < 2:
        return None
    versao = post["versoes"][-2]
    return {"versao": versao["n"], "partes": _partes(versao)}


def _agenda(pasta, estado, numero):
    ficha = marcar.agenda_de(estado, numero)
    if not ficha:
        return ficha
    item = marcar.da_revisao(estado, numero)
    caminho = publicar.caminho_de(estado, item)
    solto = item.get("toque") == caminho or (pasta / f"LIGADO-{caminho}").exists()
    travado = (pasta / "PARAR").exists() or (pasta / f"PARADO-{caminho}").exists() or bool(fila.com(estado, "duvida"))
    return ficha | {"sai_sozinho": ficha["estado"] == "marcado" and solto and not travado and toque.relogio_ligado()}


def _da_tela_nova(vista, post, campos):
    numero, partes = post["id"], len(campos["partes"])
    estado, vivo = vista.estado, post["estado"] not in ("postado", "recusado")
    novos = {"rede": "x", "caminho": escolha.do_post(estado, numero), "postando": campos["a_mao_aberto"] and vivo}
    novos["checks"] = checks.do_post(vista, post) if vivo else []
    novos["saiu_em"] = conferir.saiu_em(estado, numero)
    novos["saida"] = conferir.saida(estado, numero, campos["a_mao_aberto"])
    novos["vaga"] = checks.vaga(vista, numero, partes) if vivo else None
    marcado = robo_pc.agenda(vista.pasta, numero, campos["selo"])
    if marcado:
        novos |= {"agenda": marcado, "caminho": "site"}
    return novos | _do_robo(vista.pasta, numero, campos["selo"])


def _do_robo(pasta, numero, selo):
    robo = robo_pc.da_tela(pasta, numero, selo)
    if not robo or robo["estado"] != "saiu":
        return {"robo": robo}
    return {"robo": robo, "saiu_em": robo["quando"], "saida": {"links": robo["links"], "falhas": []}}


def _post(pasta, estado, post):
    versao = post["versoes"][-1]
    opcoes = post.get("opcoes") or {}
    textos = [{"texto": o["text"], "texto2": o.get("text2"), "sentido": o["sentido"]} for o in opcoes.get("textos", [])]
    legendas = opcoes.get("legendas", {})
    imagens = [{"nome": n, "url": _url(n), "legenda": legendas.get(n, "")} | _capa(n) for n in opcoes.get("imagens", [])]
    campos = {chave: post.get(chave, "") for chave in ("id", "titulo", "estado", "marca", "recado")}
    campos |= {"versao": versao["n"], "mudou": versao.get("mudou", ""), "partes": _partes(versao), "comentarios": post["comentarios"]}
    campos["anterior"], campos["impede"] = _anterior(post), escolha.impede(pasta, post)
    campos["tipo"] = midia.tipo(pasta / "revisar/img", post, marcar.partes_de(versao))
    campos["selo"] = marcar.selo_da_tela(pasta, versao)
    campos["aviso_texto"] = revisar.aviso_texto(versao)
    campos["pt"] = versao.get("pt", "")
    campos["a_mao_aberto"] = post["id"] in marcar.abertos_a_mao(pasta)
    campos["custo_usd"] = round(sum(gasto.de_uma_parte(p["texto"], bool(p["imagem"])) for p in marcar.partes_de(versao)), 3)
    return campos | {"opcoes": {"textos": textos, "imagens": imagens}, "agenda": _agenda(pasta, estado, post["id"])}


def _link_a_mao(pasta, estado, post, a_mao):
    if not a_mao or post["estado"] != "aprovado" or marcar.impedimento_a_mao(estado, post["id"]):
        return ""
    return f"{a_mao}?post={quote(post['id'])}"


def dados(pasta, a_mao=""):
    estado = fila.ler(pasta)
    automatico = {"ligado": (pasta / "LIGADO-api").exists(), "parado": (pasta / "PARAR").exists()}
    automatico["conectado"] = conectar.conectado()
    travado = automatico["parado"] or (pasta / "PARADO-api").exists() or bool(fila.com(estado, "duvida"))
    automatico["um_toque"] = bool(automatico["conectado"]) and not travado
    automatico["aviso_do_toque"] = toque.SO_ESTE if automatico["um_toque"] else ""
    automatico["relogio"] = toque.relogio_ligado()
    vista = checks.de_agora(pasta, estado)
    crus = [(post, _post(pasta, estado, post)) for post in revisar.mostrar(pasta)["posts"]]
    posts = [campos | _da_tela_nova(vista, post, campos) for post, campos in crus]
    posts = [post | {"a_mao": _link_a_mao(pasta, estado, post, a_mao)} for post in posts]
    recusados = [{"id": p["id"], "titulo": p["titulo"]} for p in posts if p["estado"] == "recusado"]
    posts = [p for p in posts if p["estado"] != "recusado"]
    da_tela = {"caminhos": escolha.lista(pasta), "caminho_padrao": escolha.padrao(estado)}
    da_tela |= {"agora": vista.agora.isoformat(), "fuso": str(fila.fuso(pasta) or "")}
    return da_tela | {"automatico": automatico, "sugestao_hora": marcar.SUGESTAO, "posts": posts, "recusados": recusados}


def _repetido(pasta, acao, pedido):
    post = revisar._achar(revisar.ler(pasta), pedido.get("id"))
    itens = post["comentarios"] if acao == "comentar" else post["versoes"]
    return revisar._ja_recebido(itens, pedido.get("uid"))


def _desmarcar(pasta, numero):
    do_robo = robo_pc.cancelar(pasta, numero)
    try:
        return marcar.tirar(pasta, numero) or do_robo
    except revisar.Recusa:
        return do_robo


def _mudar(acao, pasta, pedido):
    numero = pedido.get("id")
    if acao in ("editar", "recusar") and marcar.comecou_a_sair(pasta, numero):
        raise revisar.Recusa("este post já saiu ou está saindo")
    repetido = _repetido(pasta, acao, pedido)
    resposta, aviso = revisar.agir(pasta, {"editar": "salvar"}.get(acao, acao), pedido)
    mexeu = not repetido or revisar._achar(revisar.ler(pasta), numero)["estado"] != "aprovado"
    if mexeu and _desmarcar(pasta, numero):
        aviso = aviso or f"x-posts: o dono mexeu em {numero} e ele SAIU DA AGENDA"
        resposta = resposta | {"tirado_da_agenda": True}
    return resposta, aviso


def _sem_publicar(pasta, acao, pedido):
    numero = pedido.get("id")
    if acao == "tirar":
        if robo_pc.prende(pasta, numero, ("saiu", "duvida")):
            raise revisar.Recusa("o Robô já postou este, ou não sei se postou: não deu para cancelar. Confira no X")
        robo_pc.cancelar(pasta, numero, pedido.get("anula"))
        marcar.tirar(pasta, numero, pedido.get("anula"))
        return {}, f"x-posts: o dono TIROU DA AGENDA {numero}"
    if acao == "liberar":
        na_mao.nao_postei(pasta, numero)
        return {}, f"x-posts: o dono disse que NÃO postou à mão {numero}"
    if acao == "novos":
        return {}, "x-posts: o dono PEDIU 3 POSTS NOVOS no app"
    return {}, "x-posts: o dono tocou em TERMINEI no app"


def _da_tela_um_por_vez(pasta, acao, pedido, caminhos):
    if acao == "caminho":
        return escolha.guardar(pasta, pedido)
    if acao == "mao":
        if robo_pc.marcada(pasta, pedido.get("id")):
            raise revisar.Recusa("está marcado para o Robô. Tire da agenda primeiro")
        return na_mao.abrir(pasta, pedido)
    if acao == "postei":
        return na_mao.postei(pasta, pedido.get("id"))
    return conferir.conferir(pasta, pedido.get("id"), caminhos)


def _robo_com_o_post(pasta, acao, pedido):
    fases = robo_pc.ANDANDO if acao in ("comentar", "editar", "recusar") else (*robo_pc.ANDANDO, "duvida")
    if acao in PRESAS_PELO_ROBO and robo_pc.prende(pasta, pedido.get("id"), fases):
        raise revisar.Recusa("o robô está com este post: espere ele terminar, ou confira no X")


def _publicar(pasta, acao, pedido, caminhos):
    if acao == "agora":
        checks.barrar_reserva(pasta, pedido.get("id"), pedido.get("caminho"))
    if pedido.get("caminho") == "site":
        escolha.barrar(pasta, pedido)
        return robo_pc.pelo_app(pasta, acao, pedido)
    _robo_com_o_post(pasta, acao, pedido)
    resposta = _por_fora(pasta, acao, pedido, caminhos)
    robo_pc.cancelar(pasta, pedido.get("id"))
    return resposta


def _por_fora(pasta, acao, pedido, caminhos):
    if pedido.get("selo"):
        escolha.barrar(pasta, pedido)
        return toque.pelo_app(pasta, acao, pedido, caminhos)
    if acao == "agora":
        return marcar.agora(pasta, pedido, caminhos)
    return marcar.agendar(pasta, pedido)


def agir(pasta, acao, pedido, caminhos=None):
    if acao in ("agora", "agendar"):
        return _publicar(pasta, acao, pedido, caminhos)
    _robo_com_o_post(pasta, acao, pedido)
    if acao in ("comentar", "editar", "recusar"):
        return _mudar(acao, pasta, pedido)
    if acao in ("aprovar", "recuperar"):
        return revisar.agir(pasta, acao, pedido)
    if acao in ("caminho", "mao", "postei", "conferir"):
        return _da_tela_um_por_vez(pasta, acao, pedido, caminhos)
    if acao in ("tirar", "liberar", "terminei", "novos"):
        return _sem_publicar(pasta, acao, pedido)
    acoes = {"parar": marcar.parar, "soltar": marcar.soltar}
    if acao not in acoes:
        raise revisar.Recusa("não existe")
    return acoes[acao](pasta, pedido)


def _politica(regras, script):
    if not script:
        return f"{regras}; img-src 'self'; media-src 'self'"
    casa = "{0.scheme}://{0.netloc}".format(urlsplit(script))
    fontes = "".join(f"; {tipo}-src {casa}" for tipo in ("script", "connect", "frame"))
    regras = regras.replace("style-src", f"style-src {casa}")
    return f"{regras}{fontes}; img-src 'self' {casa} data: blob:; media-src 'self' {casa} blob:"


def _com_copiar(regras):
    if "script-src " in regras:
        return regras.replace("script-src ", f"script-src {conectar.SELO_DE_COPIAR} ")
    return f"{regras}; script-src {conectar.SELO_DE_COPIAR}"


class Pedido(mao.Pedido):
    timeout = 30

    def _html(self, codigo, corpo, pasta=None):
        self.send_response(codigo)
        cabecalhos = dict(x_entrada.CABECALHOS) | {"X-Frame-Options": "DENY"}
        if codigo == 303:
            cabecalhos["Location"] = corpo
            corpo = ""
        pagina = x_entrada.MOLDE.format(corpo=corpo).replace("Conectar o X</title>", "X @fromvinicius</title>").encode()
        if pasta:
            regras = cabecalhos["Content-Security-Policy"]
            regras = _politica(regras, revisar._barra(pasta).get("script"))
            cabecalhos["Content-Security-Policy"] = _com_copiar(regras) if conectar.COPIAR in corpo else regras
            pagina = revisar.com_barra(pasta, pagina)
        for nome, valor in cabecalhos.items():
            self.send_header(nome, valor)
        self.end_headers()
        self.wfile.write(pagina)

    def _estatico(self, nome):
        arquivo = self.server.telas / nome
        if not NOME_DE_ARQUIVO.fullmatch(nome) or arquivo.suffix not in TIPOS or not arquivo.is_file():
            return self._json(404, {"erro": "não existe"})
        corpo = arquivo.read_bytes()
        if arquivo.suffix == ".html":
            corpo = revisar.com_barra(self.server.pasta, corpo)
        return self._responder(200, TIPOS[arquivo.suffix], corpo)

    def _imagem_do_app(self, nome):
        pasta = self.server.pasta / "revisar/img"
        imagem = midia.capa(pasta, nome) if CAPA.fullmatch(nome) else pasta / nome
        if not (CAPA.fullmatch(nome) or revisar.NOME.fullmatch(nome)) or not imagem.is_file():
            return self._json(404, {"erro": "não existe"})
        return entregar(self, imagem, DA_MIDIA[imagem.suffix])

    def _tela_de_postar(self):
        nonce = secrets.token_urlsafe(16)
        self.server.toques.append(nonce)
        recado, self.server.recado = self.server.recado, ""
        return self._html(200, toque.pagina(self.server.pasta, nonce, recado, self.server.a_mao), self.server.pasta)

    def _impedido(self, publica=True):
        if self.server.real:
            return "" if dono.e_o_dono(self) else "só o dono, num aparelho dele"
        return "esta é uma cópia de teste: daqui nada sai" if publica and self.server.caminhos is None else ""

    def _toque(self):
        impedido = self._impedido()
        if impedido:
            return self._json(403, {"erro": impedido})
        tamanho = int(self.headers.get("Content-Length", 0))
        if not 0 < tamanho <= x_entrada.TETO_DO_FORMULARIO:
            return self._json(400, {"erro": "pedido ilegível"})
        campos = {nome: valores[0] for nome, valores in parse_qs(self.rfile.read(tamanho).decode()).items()}
        with self.server.vez:
            self._uma_vez(campos)
        return self._html(303, "/postar")

    def _uma_vez(self, campos):
        nonce = campos.get("nonce")
        if nonce in self.server.toques:
            self.server.toques.remove(nonce)
            self.server.usados.append(nonce)
            self.server.recado = self._tocar(campos)
        elif nonce not in self.server.usados:
            self.server.recado = "A tela venceu e nada foi enviado. Confira e toque de novo."

    def _tocar(self, campos):
        try:
            recado, aviso = toque.tocar(self.server.pasta, campos, self.server.caminhos)
        except revisar.Recusa as recusa:
            return str(recusa)
        except Exception as erro:
            self.server.avisar(f"x-posts: ERRO no toque de {campos.get('id')}: {type(erro).__name__}")
            return "deu erro no meio. Confira no X antes de tocar de novo"
        revisar.registrar(self.server.pasta, acao=f"toque {campos.get('caminho')}", post=campos.get("id"), ok=True)
        self.server.avisar(aviso)
        return recado

    def _voltou_do_x(self, consulta):
        codigo, corpo = self.server.conexao.voltar({nome: valores[0] for nome, valores in consulta.items()})
        revisar.registrar(self.server.pasta, acao="conectar: o X voltou", post="", ok=codigo == 200, codigo=codigo)
        return self._html(codigo, corpo)

    def do_GET(self):
        partes = urlsplit(self.path)
        caminho = partes.path
        if caminho == "/postar":
            app = mao.endereco_do_app(self.headers.get("Host"))
            return mao.levar(self, app) if app else self._tela_de_postar()
        if caminho == "/conectar":
            return self._html(*self.server.conexao.pagina(), self.server.pasta)
        if self.server.conexao and caminho == urlsplit(self.server.conexao.volta).path:
            return self._voltou_do_x(parse_qs(partes.query))
        if caminho in ("/", "/app"):
            self.send_response(302)
            self.send_header("Location", "app/")
            self.end_headers()
            return None
        if caminho == "/app/dados.json":
            return self._json(200, dados(self.server.pasta, self.server.a_mao))
        if caminho.startswith("/app/img/"):
            return self._imagem_do_app(caminho.removeprefix("/app/img/"))
        if caminho.startswith("/app/"):
            return self._estatico(caminho.removeprefix("/app/") or "index.html")
        return self._json(404, {"erro": "não existe"})

    def do_POST(self):
        if self.path == "/postar":
            return self._toque()
        if self.path == "/conectar":
            codigo, destino = self.server.conexao.comecar()
            revisar.registrar(self.server.pasta, acao="conectar: tocou em Entrar no X", post="", ok=codigo)
            return self._html(codigo, destino)
        acao = self.path.removeprefix("/app/")
        if acao == self.path or self.headers.get(mao.CABECALHO) != "1":
            return self._json(403, {"erro": "pedido recusado"})
        impedido = self._impedido(acao in PUBLICA)
        if impedido:
            return self._json(403, {"erro": impedido})
        return self._app(acao)

    def _app(self, acao):
        pedido = {}
        try:
            tamanho = int(self.headers.get("Content-Length", 0))
            if not 0 < tamanho <= revisar.MAIOR_PEDIDO:
                raise revisar.Recusa("pedido grande demais")
            pedido = mao.json.loads(self.rfile.read(tamanho))
            if not isinstance(pedido, dict):
                raise revisar.Recusa("pedido ilegível")
            resposta, aviso = agir(self.server.pasta, acao, pedido, self.server.caminhos)
        except revisar.Recusa as recusa:
            return self._recusar(409, str(recusa), acao, pedido)
        except ValueError:
            return self._recusar(400, "pedido ilegível", acao, {})
        except OSError:
            self.server.avisar(f"x-posts: ERRO de arquivo no app em {acao} ({pedido.get('id')})")
            return self._recusar(500, "deu erro no meio. Confira no X antes de tentar de novo", acao, pedido)
        aparelho = self.headers.get("User-Agent", "")
        revisar.registrar(self.server.pasta, acao=acao, post=pedido.get("id"), ok=True, aparelho=aparelho)
        self._json(200, resposta)
        if aviso:
            self.server.avisar(aviso)
        if aviso and acao == "comentar":
            self.server.avisar(aviso, "home-x-posts")
        return None


def servidor(pasta, porta, telas, conexao):
    novo = ThreadingHTTPServer(("127.0.0.1", porta), Pedido)
    novo.pasta, novo.telas, novo.conexao = pasta, telas, conexao
    real = pasta.resolve() == fila.PASTA.resolve()
    novo.real, novo.toques, novo.recado, novo.vez = real, deque(maxlen=20), "", threading.Lock()
    novo.caminhos, novo.usados = None, deque(maxlen=20)
    novo.a_mao = f"https://{urlsplit(conexao.volta).hostname}:{MAO_NA_REDE}/" if conexao and real else ""
    novo.avisar = mao.avisar if real else lambda *_: True
    return novo


if __name__ == "__main__":
    argumentos = argparse.ArgumentParser(prog="python -m scripts.posts_x.app")
    argumentos.add_argument("--volta", required=True, help="endereço https cadastrado no X, terminando em /conectar/volta")
    argumentos.add_argument("--telas", type=Path, default=Path(__file__).with_name("telas"))
    argumentos.add_argument("--pasta", type=Path, default=fila.PASTA)
    opcoes = argumentos.parse_args()
    novo = servidor(opcoes.pasta, PORTA, opcoes.telas, conectar.Conexao(opcoes.volta))
    threading.Thread(target=robo_pc.relogio, args=(opcoes.pasta,), daemon=True).start()
    novo.serve_forever()
