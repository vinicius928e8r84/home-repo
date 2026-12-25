from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path

from scripts.coletor import guarda
from scripts.posts_x import fila, item, saiu, texto
from scripts.posts_x.caminho import Duvida, NaoPublicou
from scripts.posts_x.publicar import ATRASO_MAXIMO_DO_MARCADO, ESPACO, ESPERA_PARA_CONFIAR_NA_AUSENCIA, POSTS_POR_DIA
from scripts.posts_x.rede_buffer import Buffer
from scripts.posts_x.rede_facebook import Facebook
from scripts.posts_x.rede_youtube import YouTube
from scripts.video.publicar import uso
from scripts.video.publicar.envio import LINK

ANTECEDENCIA = timedelta(hours=1)
DEMORA_NORMAL = timedelta(hours=2)
NO_AR, FALHOU = "no_ar", "falhou"
POR_CONFERIR = ("enviando", "duvida", "confirmando")


class Fechou(Exception):
    pass


def as_redes():
    return {"youtube": YouTube(), "facebook": Facebook()} | {nome: Buffer(nome) for nome in ("instagram", "tiktok", "linkedin")}


def ligada(pasta, nome):
    if (pasta / f"PARADO-{nome}").exists() or not (pasta / f"LIGADO-{nome}").exists():
        return False
    return nome != "youtube" or uso.ligado()


@dataclass
class Vez:
    estado: dict
    pasta: Path
    agora: datetime
    rede: object
    relogio: object
    avisos: list = field(default_factory=list)

    def com(self, *situacoes):
        return fila.com(self.estado, *situacoes, rede=self.rede.nome)

    def gravar(self):
        fila.gravar(self.estado, self.pasta)

    def parar(self, post, motivo, situacao="parado"):
        post.update(estado=situacao, aviso=motivo)
        fim = "Só sai com um novo sim." if situacao != "duvida" else "Não sei se saiu: esta rede espera a conferência, não repito."
        self.avisos.append(f"{self.rede.nome}, post {post['id']} parado ({motivo}). {fim}")

    def registro(self):
        return [r for r in self.estado["registro"] if fila.rede_de(r) == self.rede.nome and r["situacao"] != "nao_saiu"]

    def anotacao(self, post):
        return next(r for r in reversed(self.estado["registro"]) if r["post"] == post["id"])

    def vencer(self):
        for post in self.com("aprovado"):
            if venceu(post, self.agora):
                motivo = f"passou 2 h do horário sem sair; {post.get('aviso') or 'a rede está desligada, parada ou sem vaga, ou a subida demorou'}"
                self.parar(post, motivo)

    def repetido(self, post):
        chave = texto.igual(post["partes"][0])
        if any(r["chave"] == chave or r["peca"] == post["peca"] for r in self.registro()):
            return "este vídeo ou este texto já saiu ou pode ter saído nesta rede"
        antes = saiu.recentes(self.pasta, self.agora, self.rede.nome)
        if any(linha["chave"] == chave or linha["peca"] == post["peca"] for linha in antes):
            return "este vídeo ou este texto já saiu nesta rede há menos de 28 dias"
        return ""

    def barrado(self, post):
        try:
            if item.selo(post, self.pasta) != post.get("selo"):
                return "o texto, o horário ou o vídeo não é o que foi aprovado" + self.descartar(post)
            return ", ".join(item.problemas(post)) or self.repetido(post)
        except Exception as erro:
            return f"não consegui conferir antes de publicar: {type(erro).__name__}"

    def descartar(self, post):
        antiga = post.get("midia")
        try:
            item.mostrar_de_novo(post, self.pasta)
            resto = "; mostre o de agora"
        except Exception as erro:
            resto = f"; {erro if type(erro) is ValueError else type(erro).__name__}"
        if antiga and self.rede.nome == "youtube":
            resto += f"; antes do novo sim, apague no canal a subida antiga {LINK}{antiga}"
        return resto

    def cabe(self):
        feitas = [datetime.fromisoformat(r["quando"]) for r in self.registro()]
        hoje = sum(quando.date() == self.agora.date() for quando in feitas)
        return hoje < POSTS_POR_DIA and (not feitas or self.agora - max(feitas) >= ESPACO)

    def para_subir(self):
        prontos = [p for p in self.com("aprovado") if not p.get("midia") and fila.momento(p["quando"]) - ANTECEDENCIA <= self.agora]
        for post in prontos:
            motivo = self.barrado(post)
            if not motivo:
                return dict(post)
            self.parar(post, motivo)
        return None

    def depois_de_subir(self, copia, midia, falha):
        post = next((p for p in self.estado["posts"] if p["id"] == copia["id"]), {})
        if post.get("estado") != "aprovado" or post.get("selo") != copia["selo"]:
            return
        if isinstance(falha, NaoPublicou):
            self.parar(post, str(falha))
        elif falha:
            post["aviso"] = f"a subida falhou: {falha}"
        else:
            post["midia"] = midia
            post.pop("aviso", None)

    def publicar_o_proximo(self):
        if self.com("enviando", "duvida") or not self.cabe():
            return
        prontos = (p for p in self.com("aprovado") if p.get("midia") and fila.momento(p["quando"]) <= self.agora)
        post = next(prontos, None)
        if post:
            motivo = self.barrado(post)
            self.parar(post, motivo) if motivo else self.publicar(post)

    def porta(self, post):
        abriu = []

        def conferir():
            if (self.pasta / "PARAR").exists() or not ligada(self.pasta, self.rede.nome):
                motivo = "a rede foi desligada ou parada logo antes de publicar"
            elif venceu(post, self.relogio()):
                motivo = "passou do limite de atraso logo antes de publicar"
            else:
                abriu.append(True)
                return
            raise Duvida(f"{motivo}, com uma tentativa já feita") if abriu else Fechou(motivo)

        return conferir

    def publicar(self, post):
        try:
            numero = self.rede.achar(post)
        except Exception as erro:
            post["aviso"] = f"não consegui ler a rede antes de publicar: {type(erro).__name__}"
            return
        anotacao = {"post": post["id"], "rede": self.rede.nome, "conta": self.rede.conta, "chave": texto.igual(post["partes"][0])}
        anotacao |= {"peca": post["peca"], "quando": self.agora.isoformat(), "situacao": "tentando"}
        self.estado["registro"].append(anotacao)
        post.update(estado="enviando", tentado_em=self.agora.isoformat())
        self.gravar()
        try:
            self.aceito(post, numero or self.rede.publicar(post, self.porta(post)))
        except Fechou as erro:
            self.estado["registro"].remove(anotacao)
            post.update(estado="aprovado", aviso=str(erro))
        except NaoPublicou as erro:
            self.nao_saiu(post, str(erro))
        except Exception as erro:
            self.parar(post, str(erro) if isinstance(erro, Duvida) else type(erro).__name__, "duvida")

    def aceito(self, post, numero):
        post.update(estado="confirmando", numero=numero)
        post.pop("aviso", None)
        self.anotacao(post)["id"] = numero

    def nao_saiu(self, post, motivo):
        self.anotacao(post)["situacao"] = "nao_saiu"
        post.pop("midia", None)
        self.parar(post, motivo)

    def tirar_duvidas(self):
        for post in self.com("enviando"):
            self.parar(post, "o processo caiu no meio do envio", "duvida")
        for post in self.com("duvida"):
            if self.agora - datetime.fromisoformat(post["tentado_em"]) < ESPERA_PARA_CONFIAR_NA_AUSENCIA:
                continue
            try:
                numero = self.rede.achar(post)
            except Exception as erro:
                self.lembrar(post, f"ainda em dúvida, não consegui ler a rede ({type(erro).__name__})")
                continue
            if numero:
                self.aceito(post, numero)
            else:
                self.nao_saiu(post, "conferi na rede e não saiu")

    def confirmar(self):
        for post in self.com("confirmando"):
            try:
                situacao, detalhe = self.rede.conferir(post)
            except Exception as erro:
                situacao, detalhe = "", f"não consegui ler a rede ({type(erro).__name__})"
            if situacao == NO_AR:
                self.no_ar(post, detalhe)
            elif situacao == FALHOU:
                self.nao_saiu(post, detalhe)
            elif self.agora - datetime.fromisoformat(post["tentado_em"]) > DEMORA_NORMAL:
                self.lembrar(post, f"a rede aceitou e ainda não confirmou que está no ar; {detalhe}".rstrip("; "))

    def no_ar(self, post, link):
        post.update(estado="publicado", publicado_em=self.agora.isoformat(), enviados=[post["numero"]], links=[link])
        self.anotacao(post).update(situacao="saiu", link=link)

    def lembrar(self, post, motivo):
        hoje = self.agora.date().isoformat()
        if post.get("lembrado_em") != hoje:
            post["lembrado_em"] = hoje
            self.avisos.append(f"{self.rede.nome}, post {post['id']}: {motivo}")

    def conferir_acesso(self):
        hoje, vistos = self.agora.date().isoformat(), self.estado.setdefault("acesso", {})
        if vistos.get(self.rede.nome) == hoje:
            return
        try:
            problema = self.rede.acesso(self.agora)
        except Exception as erro:
            problema = str(erro) if isinstance(erro, (NaoPublicou, Duvida)) else type(erro).__name__
        vistos[self.rede.nome] = hoje
        if problema:
            self.avisos.append(f"{self.rede.nome}: o acesso precisa de atenção ({problema})")


def venceu(post, agora):
    return agora - fila.momento(post["quando"]) > ATRASO_MAXIMO_DO_MARCADO


def arquivo_de(post, pasta):
    return Path(post["pacote"]) if post.get("pacote") else item.arquivo(post, pasta)


def _na_vez(pasta, relogio, rede, *passos):
    with guarda.tranca(pasta):
        vez = Vez(fila.ler(pasta), pasta, relogio(), rede, relogio)
        feito = None
        if not (pasta / "PARAR").exists():
            for passo in passos:
                feito = passo(vez)
        vez.gravar()
        vez.avisos += filter(None, [saiu.registrar(vez.estado, pasta)])
    return feito, vez.avisos


def _se_ligada(pasta, nome, passo):
    return lambda vez: passo(vez) if ligada(pasta, nome) else None


def _subir(rede, copia, pasta):
    try:
        return rede.subir(copia, arquivo_de(copia, pasta)), None
    except NaoPublicou as erro:
        return None, erro
    except Exception as erro:
        return None, str(erro) if isinstance(erro, Duvida) else type(erro).__name__


def _uma_rede(pasta, relogio, rede):
    def se_ligada(passo):
        return _se_ligada(pasta, rede.nome, passo)

    passos = [Vez.vencer, Vez.tirar_duvidas, Vez.confirmar, se_ligada(Vez.conferir_acesso)]
    copia, avisos = _na_vez(pasta, relogio, rede, *passos, se_ligada(Vez.para_subir))
    if copia:
        midia, falha = _subir(rede, copia, pasta)
        avisos += _na_vez(pasta, relogio, rede, lambda vez: vez.depois_de_subir(copia, midia, falha))[1]
    return avisos + _na_vez(pasta, relogio, rede, Vez.vencer, se_ligada(Vez.publicar_o_proximo))[1]


def _ha_trabalho(pasta, nome):
    return ligada(pasta, nome) or bool(fila.com(fila.ler(pasta), "aprovado", *POR_CONFERIR, rede=nome))


def rodar(pasta=fila.PASTA, agora=None, redes=None):
    zona = fila.fuso(pasta)

    def relogio():
        return (agora or datetime.now().astimezone()).astimezone(zona)

    avisos = []
    if (pasta / "PARAR").exists() or not any(_ha_trabalho(pasta, nome) for nome in item.REDES):
        return avisos
    with guarda.tranca(pasta / "rodada"):
        for nome, rede in (redes or as_redes()).items():
            if _ha_trabalho(pasta, nome):
                avisos += _uma_rede(pasta, relogio, rede)
    return avisos
