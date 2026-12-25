from collections.abc import Callable
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path

from scripts.coletor import guarda
from scripts.posts_x import api, fila, gasto, revisar, saiu, site, texto
from scripts.posts_x.caminho import Duvida, NaoPublicou, link

ESPACO = timedelta(minutes=30)
ATRASO_MAXIMO_DO_MARCADO = timedelta(hours=2)
POSTS_POR_DIA = 7
ESPERA_PARA_CONFIAR_NA_AUSENCIA = timedelta(minutes=10)
ESPERA_DO_PC = timedelta(minutes=30)
FOLGA_DO_RELOGIO = timedelta(minutes=5)
PAGINAS_DA_CONTA = 32
NA_MAO_ABERTO = "você abriu o X para postar este à mão"


def caminho_de(estado, post):
    return post.get("caminho") or estado.get("caminho_padrao", "api")


def _no_ar(post, numero):
    post["enviados"].append(numero)
    post["links"] = [link(n) for n in post["enviados"]]


def _parou(post, situacao, motivo):
    post["estado"], post["aviso"] = situacao, motivo
    post.pop("toque", None)
    post.pop("pc", None)
    saidas, total = len(post.get("enviados", [])), len(post["partes"])
    depois = "Não sei se saiu: a fila inteira espera o retomar." if situacao == "duvida" else "Não repito sozinho."
    return f"post {post['id']} parado ({motivo}): {saidas} de {total} no ar. {depois}"


@dataclass
class Rodada:
    estado: dict
    pasta: Path
    agora: datetime
    caminhos: dict
    relogio: Callable | None = None
    midia: dict | None = None
    a_subir: tuple | None = None
    avisos: list = field(default_factory=list)

    def saidas(self):
        return [r for r in self.estado["registro"] if r["situacao"] != "nao_saiu"]

    def ligado(self, nome):
        return (self.pasta / f"LIGADO-{nome}").exists()

    def gravar(self):
        fila.gravar(self.estado, self.pasta)

    def anotar(self, post, situacao, **mais):
        indice = len(post["enviados"])
        anotacao = {"post": post["id"], "parte": indice, "chave": texto.igual(post["partes"][indice]), "peca": post.get("peca")}
        quando = self.relogio() if self.relogio else self.agora
        anotacao |= {"quando": quando.isoformat(), "situacao": situacao, **mais}
        self.estado["registro"].append(anotacao)
        return anotacao

    def publicado(self, post):
        post.update(estado="publicado", publicado_em=self.agora.isoformat())

    def vencer(self):
        avisos = []
        for post in fila.com(self.estado, "aprovado"):
            limite = ATRASO_MAXIMO_DO_MARCADO if post.get("revisao") else fila.VALIDADE
            if self.agora - fila.momento(post["quando"]) > limite:
                horas = int(limite.total_seconds() // 3600)
                post["estado"] = "parado" if post["enviados"] else "rascunho"
                post.pop("toque", None)
                post["aviso"] = f"passou {horas} h do horário sem sair"
                avisos.append(f"post {post['id']} passou {horas} h do horário sem sair: precisa de um novo sim ({fila.nome_do_pedido(post)})")
        return avisos

    def liberado(self, post):
        nome = caminho_de(self.estado, post)
        if (self.pasta / f"PARADO-{nome}").exists():
            return False
        return nome in self.caminhos and (post.get("toque") == nome or self.ligado(nome))

    def prontos(self):
        feitas = [datetime.fromisoformat(r["quando"]) for r in self.saidas()]
        cedo = bool(feitas) and self.agora - max(feitas) < ESPACO
        hoje = sum(quando.date() == self.agora.date() for quando in feitas)
        prontos = []
        for post in fila.com(self.estado, "aprovado"):
            cabe = not hoje or hoje + len(post["partes"]) - len(post["enviados"]) <= POSTS_POR_DIA
            chegou = fila.momento(post["quando"]) <= self.agora
            if self.liberado(post) and cabe and chegou and (post["enviados"] or not cedo):
                prontos.append(post)
        return prontos

    def repetido(self, post, chaves):
        if chaves & {texto.igual(r["chave"]) for r in self.saidas()}:
            return "esse texto já saiu ou pode ter saído"
        try:
            if saiu.repetido(self.pasta, self.agora, chaves, None if post["enviados"] else post.get("peca")):
                return "essa peça ou esse texto já saiu no X há menos de 28 dias"
        except (ValueError, KeyError) as erro:
            return f"não consegui ler o {saiu.ARQUIVO}: {type(erro).__name__}"
        return ""

    def mudou_depois_do_sim(self, post):
        if not post.get("revisao"):
            return ""
        try:
            barra = revisar.selo_da_barra(self.pasta, post["revisao"])
        except (OSError, ValueError):
            return "não consegui ler as suas anotações da barra"
        if barra != post.get("barra") or not revisar.ainda_aprovado(self.pasta, post["revisao"], post["versao"]):
            return "o post mudou ou ganhou comentário depois do seu sim"
        return ""

    def barrado(self, post):
        if post.get("origem") not in fila.ORIGENS:
            return "sem a origem do rascunho"
        if post.get("revisao") in fila.abertos_a_mao(self.pasta):
            return NA_MAO_ABERTO
        if fila.selo_do_post(post, post["partes"], self.pasta) != post.get("selo"):
            return "o texto ou o anexo não é o que foi aprovado"
        mudanca = self.mudou_depois_do_sim(post)
        if mudanca:
            return mudanca
        if any(texto.problemas(parte) for parte in post["partes"]):
            return "o texto não passa na conferência"
        if any(map(texto.tem_link, post["partes"])) and post.get("link_liberado") != post["selo"]:
            return "tem link e falta o seu sim para o link"
        falta = post["partes"][len(post["enviados"]) :]
        repetido = self.repetido(post, {texto.igual(parte) for parte in falta})
        return repetido or self.sem_dinheiro(post)

    def sobra(self):
        return gasto.resta(self.estado, self.pasta.parent, self.agora)

    def anexos(self, post):
        partes = range(len(post["enviados"]), len(post["partes"]))
        lidos = {indice: fila.anexo_da_parte(post, self.pasta, indice) for indice in partes}
        return {indice: anexo for indice, anexo in lidos.items() if anexo is not None}

    def custo_do_envio(self, post):
        if caminho_de(self.estado, post) != "api":
            return 0
        junto = 0 if self.midia else len(self.anexos(post)) * gasto.USD_POR_ANEXO
        return junto + sum(gasto.de_uma_parte(parte, False) for parte in post["partes"][len(post["enviados"]) :])

    def sem_dinheiro(self, post):
        custo = gasto.USD_DA_LEITURA + self.custo_do_envio(post)
        try:
            sobra = self.sobra()
        except ValueError:
            return "não consegui ler bruto/x-estado.json, sem o gasto do coletor não envio"
        if custo > sobra:
            return f"passaria do teto de US$ {gasto.TETO_DO_CICLO_USD:.2f} no ciclo, somando o coletor"
        return ""

    def ler_a_conta(self, post, indice, desde):
        pagina = None
        for _ in range(PAGINAS_DA_CONTA):
            try:
                numero, lidos, pagina = self.caminhos["api"].procurar(post["partes"][indice], desde, indice > 0, pagina)
            except Duvida as erro:
                gasto.cobrar_leitura(self.estado, self.agora, getattr(erro, "lidos", []))
                raise
            gasto.cobrar_leitura(self.estado, self.agora, lidos)
            if numero or not pagina:
                return numero
            if self.sobra() < gasto.USD_DA_LEITURA + self.custo_do_envio(post):
                raise Duvida("sem teto para ler o resto da conta")
        raise Duvida("a conta tem páginas demais")

    def ja_na_conta(self, post):
        indice = len(post["enviados"])
        desde = min(self.agora - fila.VALIDADE, fila.momento(post["criado_em"]))
        try:
            numero = self.ler_a_conta(post, indice, desde - FOLGA_DO_RELOGIO)
        except Exception as erro:
            return _parou(post, "parado", f"não consegui ler a conta antes de enviar: {type(erro).__name__}")
        if not numero:
            return ""
        self.anotar(post, "saiu", caminho=saiu.NA_MAO, id=numero)
        _no_ar(post, numero)
        if len(post["enviados"]) == len(post["partes"]):
            self.publicado(post)
            return f"post {post['id']} já estava na conta, não enviei: {link(numero)}"
        return _parou(post, "parado", "essa parte já estava na conta")

    def interrompido(self, post):
        if (self.pasta / "PARAR").exists():
            return "botão de parar"
        if post.get("revisao") in fila.abertos_a_mao(self.pasta):
            return NA_MAO_ABERTO
        if self.liberado(post):
            return ""
        nome = caminho_de(self.estado, post)
        if (self.pasta / f"PARADO-{nome}").exists():
            return f"PARADO-{nome} está ligado"
        return f"o envio automático foi desligado: LIGADO-{nome} apagado"

    def mandar(self, post, caminho, anexos):
        post["estado"] = "enviando"
        for indice in range(len(post["enviados"]), len(post["partes"])):
            motivo = self.interrompido(post)
            if motivo:
                return _parou(post, "parado", motivo)
            caminho.pelo_toque = post.get("toque") == caminho.nome
            parte, junto = post["partes"][indice], (self.midia or anexos).get(indice)
            anotacao = self.anotar(post, "tentando", caminho=caminho.nome)
            if caminho.nome == "api":
                gasto.cobrar(self.estado, self.agora, gasto.de_uma_parte(parte, False))
            self.gravar()
            try:
                numero = caminho.publicar(parte, junto, post["enviados"][-1] if post["enviados"] else None)
            except NaoPublicou as erro:
                anotacao["situacao"] = "nao_saiu"
                return _parou(post, "parado", str(erro))
            except Exception as erro:
                anotacao["situacao"] = "duvida"
                return _parou(post, "duvida", str(erro) or type(erro).__name__)
            anotacao.update(situacao="saiu", id=numero)
            _no_ar(post, numero)
            self.gravar()
        self.publicado(post)
        return ""

    def lembrar_das_duvidas(self):
        hoje = self.agora.date().isoformat()
        avisos = []
        for post in fila.com(self.estado, "duvida"):
            if post.setdefault("lembrado_em", hoje) != hoje:
                post["lembrado_em"] = hoje
                avisos.append(f"post {post['id']} ainda em dúvida: a fila inteira espera o retomar")
        return avisos

    def enviar_o_proximo(self):
        post = next(iter(self.prontos()), None)
        return self.enviar(post) if post else ""

    def enviar(self, post):
        caminho, anexos = self.caminhos[caminho_de(self.estado, post)], self.anexos(post)
        motivo = self.barrado(post)
        if motivo:
            mudou = ("não é o que foi aprovado" in motivo or "depois do seu sim" in motivo) and not post["enviados"]
            return _parou(post, "rascunho" if mudou else "parado", motivo)
        if anexos and not self.midia and hasattr(caminho, "subir"):
            gasto.cobrar(self.estado, self.agora, len(anexos) * gasto.USD_POR_ANEXO)
            post["subindo"] = "ligado" if self.ligado(caminho.nome) else "toque"
            self.a_subir = post["id"], caminho, anexos
            return ""
        return self.ja_na_conta(post) or self.mandar(post, caminho, anexos)

    def depois_de_subir(self, numero, caminho, anexos, falha):
        post = next((p for p in self.estado["posts"] if p["id"] == numero), {})
        subindo = post.pop("subindo", "")
        if not subindo or post["estado"] != "aprovado":
            return ""
        if falha:
            self.anotar(post, "nao_saiu", caminho=caminho.nome)
            return _parou(post, "parado", falha)
        if post.get("toque") and subindo == "ligado" and not self.ligado(caminho.nome):
            return _parou(post, "parado", "o caminho foi desligado durante a subida")
        mesmo = caminho_de(self.estado, post) == caminho.nome and self.anexos(post) == anexos
        return self.enviar(post) if mesmo and post in self.prontos() else ""

    def quedas(self):
        sozinhos = [p for p in fila.com(self.estado, "enviando") if "pc" not in p]
        avisos = [_parou(p, "duvida", "o processo caiu no meio do envio") for p in sozinhos]
        avisos += [self.pc_calado(p) for p in fila.com(self.estado, "enviando") if "pc" in p and self.passou_o_prazo(p)]
        for post in [p for p in self.estado["posts"] if p.pop("subindo", False)]:
            if post["estado"] == "aprovado":
                avisos.append(_parou(post, "parado", "o processo caiu durante a subida do anexo"))
        return avisos

    def passou_o_prazo(self, post):
        return self.agora >= datetime.fromisoformat(post["pc"]["ate"])

    def pc_calado(self, post):
        ficha = post["pc"]["ficha"]
        clicou = [r for r in self.estado["registro"] if r.get("ficha") == ficha and r["situacao"] == "tentando"]
        if not clicou:
            return _parou(post, "parado", "o seu PC pegou o post e sumiu antes de clicar")
        clicou[-1]["situacao"] = "duvida"
        return _parou(post, "duvida", "o seu PC ia clicar e não respondeu")

    def tirar_a_duvida(self, post, ja_saiu):
        abertas = [r for r in self.estado["registro"] if r["post"] == post["id"] and r["situacao"] in ("tentando", "duvida")]
        if not abertas:
            return ""
        anotacao = abertas[-1]
        numero = ja_saiu
        if not numero:
            tentado = datetime.fromisoformat(anotacao["quando"])
            espera = ESPERA_DO_PC if anotacao.get("caminho") == "pc" else ESPERA_PARA_CONFIAR_NA_AUSENCIA
            if self.agora - tentado < espera:
                return f"espere {espera.seconds // 60} minutos da tentativa antes de confiar que não saiu"
            try:
                if self.sobra() < gasto.USD_DA_LEITURA:
                    return "sem teto para ler a conta: continua em dúvida"
                numero = self.ler_a_conta(post, anotacao["parte"], tentado - FOLGA_DO_RELOGIO)
            except Exception as erro:
                return f"não consegui ler a conta ({type(erro).__name__}): continua em dúvida"
        if numero:
            anotacao.update(situacao="saiu", id=numero)
            _no_ar(post, numero)
        else:
            anotacao["situacao"] = "nao_saiu"
        return ""


def ha_o_que_enviar(pasta):
    if any((pasta / f"LIGADO-{nome}").exists() for nome in fila.CAMINHOS):
        return True
    posts = fila.com(fila.ler(pasta), "aprovado", "enviando", "duvida")
    return any(post.get("toque") or post["estado"] == "duvida" for post in posts)


@contextmanager
def _com_a_fila(pasta, relogio, caminhos, midia=None):
    with guarda.tranca(pasta):
        rodada = Rodada(fila.ler(pasta), pasta, relogio(), caminhos, relogio, midia)
        yield rodada
        rodada.avisos += rodada.lembrar_das_duvidas()
        rodada.gravar()
        rodada.avisos.append(saiu.registrar(rodada.estado, pasta))


def _subir(caminho, anexos):
    try:
        return {indice: caminho.subir(anexo) for indice, anexo in anexos.items()}, ""
    except NaoPublicou as erro:
        return None, str(erro)


def rodar(pasta=fila.PASTA, agora=None, caminhos=None):
    zona = fila.fuso(pasta)

    def relogio():
        return (agora or datetime.now().astimezone()).astimezone(zona)

    caminhos = caminhos or {"api": api.Api(parar=(pasta / "PARAR").exists), "site": site.Site(pasta)}
    if (pasta / "PARAR").exists() or not ha_o_que_enviar(pasta):
        return []
    with guarda.tranca(pasta / "rodada"):
        with _com_a_fila(pasta, relogio, caminhos) as rodada:
            rodada.avisos += rodada.quedas() + rodada.vencer()
            if not fila.com(rodada.estado, "duvida", "enviando"):
                rodada.avisos.append(rodada.enviar_o_proximo())
        avisos = rodada.avisos
        if rodada.a_subir:
            numero, caminho, anexos = rodada.a_subir
            midia, falha = _subir(caminho, anexos)
            with _com_a_fila(pasta, relogio, caminhos, midia) as rodada:
                rodada.avisos.append(rodada.depois_de_subir(numero, caminho, anexos, falha))
            avisos += rodada.avisos
    return [aviso for aviso in avisos if aviso]


def _sem_o_sim(post, estado):
    post["estado"] = estado
    post.pop("selo", None)


def _devolver_a_fila(rodada, post):
    retirado = post.pop("sim_retirado", "")
    falta_sim = "parado" if post["enviados"] else "rascunho"
    if len(post["enviados"]) == len(post["partes"]):
        rodada.publicado(post)
    elif retirado == "Não":
        _sem_o_sim(post, "recusado")
    elif retirado or "selo" not in post or rodada.agora - datetime.fromisoformat(post["aprovado_em"]) > fila.VALIDADE:
        motivo = "você pediu mudança" if retirado else "o sim tem mais de 24 h"
        motivo = motivo if retirado or "selo" in post else "você tirou da agenda"
        _sem_o_sim(post, falta_sim)
        return f", {motivo} e precisa de um novo sim ({fila.nome_do_pedido(post)})"
    else:
        post.update(estado="aprovado", quando=post["quando"] if post.get("revisao") else rodada.agora.isoformat())
    return ""


def retomar(rodada, numero, ja_saiu=None):
    post = fila.achar(rodada.estado, numero)
    if post["estado"] not in ("parado", "duvida"):
        return f"{numero} está {post['estado']}: não há o que retomar"
    if ja_saiu in post["enviados"]:
        return f"{numero}: o id {ja_saiu} já está anotado como no ar, passe o da parte seguinte"
    if post["estado"] == "duvida":
        espera = rodada.tirar_a_duvida(post, ja_saiu)
        if espera:
            return espera
    elif ja_saiu:
        rodada.anotar(post, "saiu", caminho=saiu.NA_MAO, id=ja_saiu)
        _no_ar(post, ja_saiu)
    aviso = saiu.registrar(rodada.estado, rodada.pasta)
    post.pop("lembrado_em", None)
    nota = _devolver_a_fila(rodada, post)
    feito = f"{numero}: {post['estado']}, {len(post['enviados'])} de {len(post['partes'])} no ar{nota}"
    return " ".join(filter(None, (feito, aviso)))
