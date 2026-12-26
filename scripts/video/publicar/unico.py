import hashlib
import json
import re
import shutil
import tempfile
from pathlib import Path

from scripts.video.publicar import acesso, envio, pacote as pacotes
from scripts.video.publicar.api import Api, ErroDeEnvio, FalhaPassageira

PASTA = Path.home() / "video-dados/persona/envio-unico"
POSTS = Path.home() / "video-dados/persona/posts"
RESPOSTAS = Path("/home/factory/home-repo/state/crew/_mesa/respostas-do-dono.jsonl")
ARQUIVOS = {"video": "video.mp4", "descricao": "descricao.txt", "miniatura": "capa", "legenda": "legenda.srt"}
SIM = "Sim, subir não listado"
NAO = "Agora não"
FREIOS = ("PARAR", "PARADO-youtube")
VOLTAS_SEM_INTERNET = 120
ESPERA_SEM_INTERNET_S = 60
FOLGA_DA_DURACAO_S = 1.5
DURACAO = re.compile(r"PT(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?")


def arquivos(pacote):
    return {campo: nome for campo, nome in ARQUIVOS.items() if campo in pacote.dados}


def marca(pacote):
    somas = {campo: pacotes.sha256(pacote.arquivo(campo)) for campo in arquivos(pacote)}
    textos = {campo: valor for campo, valor in pacote.dados.items() if campo not in ARQUIVOS}
    return hashlib.sha256(json.dumps([somas, textos], sort_keys=True).encode()).hexdigest()


def retrato(pacote):
    fotos = [pacote.arquivo(campo).stat() for campo in arquivos(pacote)]
    return [(foto.st_ino, foto.st_size, foto.st_mtime_ns) for foto in fotos]


def pergunta(pacote, codigo):
    minutos, segundos = divmod(round(pacote.dados["duracao_s"]), 60)
    titulo = pacote.dados["titulo"]
    return {
        "pergunta": f"Subir «{titulo}» no seu YouTube, só para quem tiver o link?",
        "opcoes": [{"nome": SIM, "aprova": True}, {"nome": NAO, "aprova": False}],
        "tipo": "publicar",
        "efeito": (
            f"Sobe 1 vídeo no seu canal, «{titulo}», de {minutos} min {segundos} s, como não listado, "
            f"com a capa, a legenda e a descrição que você viu. Nada vai para as outras redes. Código {codigo}."
        ),
    }


def id_da_pergunta(feita):
    chave = [feita["pergunta"], feita["efeito"], [opcao["nome"] for opcao in feita["opcoes"]], None]
    return hashlib.sha256(json.dumps(chave, ensure_ascii=False).encode()).hexdigest()[:12]


def ultima_resposta(numero):
    try:
        linhas = [json.loads(linha) for linha in RESPOSTAS.read_text(encoding="utf-8").splitlines() if linha.strip()]
        return next((linha for linha in reversed(linhas) if linha.get("id") == numero), {})
    except (OSError, ValueError, AttributeError) as erro:
        raise ErroDeEnvio("não consegui ler as respostas do dono; sem elas nada sobe") from erro


def conferir_sim(feita):
    ultima = ultima_resposta(id_da_pergunta(feita))
    if (ultima.get("tipo"), ultima.get("resposta"), ultima.get("aprovou")) != ("resposta", SIM, feita["efeito"]):
        raise ErroDeEnvio("falta o sim do dono para este vídeo com esta capa, esta legenda e estes textos")


def conferir_freios():
    puxados = [nome for nome in FREIOS if (POSTS / nome).exists()]
    if puxados:
        raise ErroDeEnvio(f"a postagem está parada: {', '.join(puxados)}")


class ApiComSim(Api):
    liberados = ()

    def vigiar(self, conferir):
        self.conferir = conferir
        return self

    def pedir(self, pedido):
        if pedido.metodo != "GET":
            self.conferir()
        return super().pedir(pedido)

    def ler(self, recurso, **consulta):
        itens = super().ler(recurso, **consulta)
        if recurso != "playlistItems":
            return itens
        return [item for item in itens if item["snippet"]["resourceId"]["videoId"] not in self.liberados]


def congelar(caminho, da_agenda=False, rascunho=False):
    original = pacotes.ler(caminho, da_agenda)
    PASTA.mkdir(parents=True, exist_ok=True, mode=0o700)
    provisoria = Path(tempfile.mkdtemp(prefix=".novo-", dir=PASTA))
    try:
        for campo, nome in arquivos(original).items():
            shutil.copyfile(original.arquivo(campo), provisoria / nome)
            (provisoria / nome).chmod(0o400)
        dados = {campo: valor for campo, valor in original.dados.items() if campo != pacotes.PARES}
        acesso.gravar(provisoria / "pacote.json", {**dados, **arquivos(original)})
        copia = pacotes.ler(provisoria / "pacote.json", da_agenda)._replace(rascunho=rascunho, privado=da_agenda)
        achados = pacotes.problemas(copia)
        if achados:
            raise ErroDeEnvio("o pacote foi reprovado:\n  " + "\n  ".join(achados))
        codigo = marca(copia)
        if not (PASTA / codigo).exists():
            provisoria.rename(PASTA / codigo)
        return codigo
    finally:
        shutil.rmtree(provisoria, ignore_errors=True)


def abrir(codigo, sim=None):
    if not re.fullmatch(r"[0-9a-f]{64}", codigo):
        raise ErroDeEnvio("o código tem 64 letras e números; ele sai do preparar")
    pacote = pacotes.ler(PASTA / codigo / "pacote.json", bool(sim))
    foto = retrato(pacote)
    if marca(pacote) != codigo:
        raise ErroDeEnvio("o vídeo, a capa, a legenda ou o texto guardado mudou; prepare de novo e peça outro sim")
    feita = pergunta(pacote, codigo)

    def conferir():
        if retrato(pacote) != foto:
            raise ErroDeEnvio("um arquivo guardado mudou durante o envio; parei")
        sim() if sim else conferir_sim(feita)
        conferir_freios()

    return pacote, conferir


def segundos_lidos(duracao):
    achado = DURACAO.fullmatch(duracao or "")
    return sum(int(valor or 0) * peso for valor, peso in zip(achado.groups(), (3600, 60, 1))) if achado else None


def problemas_da_duracao(api, video, esperada):
    itens = api.ler("videos", part="contentDetails", id=video)
    lida = segundos_lidos(itens[0]["contentDetails"].get("duration")) if itens else None
    if lida is not None and abs(lida - esperada) <= FOLGA_DA_DURACAO_S:
        return []
    return [f"duração: o YouTube diz {lida} s, o pacote pede {esperada} s"]


def esperar_a_internet(api, acao):
    for volta in range(VOLTAS_SEM_INTERNET):
        try:
            return acao()
        except FalhaPassageira:
            if volta == VOLTAS_SEM_INTERNET - 1:
                raise
            api.dormir(ESPERA_SEM_INTERNET_S)


def enviar(codigo, api, pasta=acesso.PASTA):
    pacote, conferir = abrir(codigo)
    conferir()
    api.vigiar(conferir)

    def tentar():
        link, erros, espera = envio.enviar(api, pacote, pasta)
        if not erros and not espera:
            erros = problemas_da_duracao(api, link.removeprefix(envio.LINK), pacote.dados["duracao_s"])
        return link, erros, espera

    return esperar_a_internet(api, tentar)
