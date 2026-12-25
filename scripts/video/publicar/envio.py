import contextlib
import fcntl
import functools
import hashlib
import json
import os
from datetime import UTC, datetime, timedelta
from pathlib import Path

from scripts.video.publicar import acesso, pacote as pacotes
from scripts.video.publicar.api import SUBIDA, ErroDeEnvio, FalhaPassageira, Pedido, TENTATIVAS

PEDACO = 8 * 1024 * 1024
JSON_UTF8 = "application/json; charset=UTF-8"
IDIOMA = "en"
CATEGORIA_TECNOLOGIA = "28"
VOLTAS_DE_LEITURA = 30
ESPERA_DA_LEITURA_S = 20
LINK = "https://youtu.be/"
FOLGA_DO_RELOGIO = timedelta(minutes=2)


class Diario:
    def __init__(self, caminho, dados):
        self.caminho, self.dados = caminho, dados

    def anotar(self, **novos):
        self.dados.update(novos)
        acesso.gravar(self.caminho, self.dados)


def assinatura(pacote):
    partes = [pacote.dados["titulo"], pacote.descricao(), pacote.dados["canal"]]
    partes += [pacotes.sha256(pacote.arquivo(c)) for c in ("miniatura", "legenda") if pacote.dados.get(c)]
    return hashlib.sha256(json.dumps(partes).encode()).hexdigest()


@contextlib.contextmanager
def trancar(caminho, motivo):
    with open(caminho, "w", encoding="utf-8") as trava:
        try:
            fcntl.flock(trava, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as erro:
            raise ErroDeEnvio(motivo) from erro
        yield


@contextlib.contextmanager
def abrir_diario(pasta, pacote):
    pasta = Path(pasta) / "envios"
    pasta.mkdir(parents=True, exist_ok=True, mode=0o700)
    caminho = pasta / f"{pacotes.sha256(pacote.arquivo('video'))}.json"
    do_canal = pasta / f"canal-{hashlib.sha256(pacote.dados['canal'].encode()).hexdigest()}.trava"
    with (
        trancar(caminho.with_suffix(".trava"), "este vídeo já está sendo enviado por outro processo"),
        trancar(do_canal, "outro vídeo está sendo enviado para este canal; espere terminar"),
    ):
        marca = assinatura(pacote)
        dados = acesso.ler_segredo(caminho, "") if caminho.exists() else {"pacote": marca}
        if dados.get("pacote") != marca:
            raise ErroDeEnvio("este vídeo já começou a subir com outro título, descrição, miniatura, legenda ou canal")
        yield Diario(caminho, dados)


def ler_canal(api):
    itens = api.ler("channels", part="id,snippet,status,contentDetails", mine="true")
    if len(itens) != 1:
        raise ErroDeEnvio("a conta que entrou não tem canal no YouTube")
    return itens[0]


def conferir_canal(api, pacote):
    canal = ler_canal(api)
    if canal["id"] != pacote.dados["canal"]:
        raise ErroDeEnvio(f"a conta que entrou é do canal {canal['id']}, o pacote pede {pacote.dados['canal']}")
    situacao = canal.get("status", {}).get("longUploadsStatus")
    if situacao != "allowed":
        raise ErroDeEnvio(f"o canal não está liberado para vídeo longo ({situacao}); confirme o telefone em youtube.com/verify")
    return canal


def com_o_titulo(api, canal, titulo):
    lista = canal["contentDetails"]["relatedPlaylists"]["uploads"]
    itens = api.ler("playlistItems", part="snippet", playlistId=lista, maxResults=50)
    return [item["snippet"]["resourceId"]["videoId"] for item in itens if item["snippet"]["title"] == titulo]


def recusar(video):
    raise ErroDeEnvio(f"o canal já tem um vídeo com este título ({LINK}{video}); não envio outro")


def recusar_repetido(api, canal, titulo):
    for video in com_o_titulo(api, canal, titulo):
        recusar(video)


def e_este_envio(api, pacote, diario, video):
    itens = api.ler("videos", part="snippet,status", id=video)
    if not itens or not diario.dados.get("aberta_em") or itens[0].get("status", {}).get("uploadStatus") != "uploaded":
        return False
    criado = datetime.fromisoformat(itens[0]["snippet"]["publishedAt"])
    return criado >= datetime.fromisoformat(diario.dados["aberta_em"]) - FOLGA_DO_RELOGIO and not diferencas(itens[0], pacote)


def recusar_outro(api, pacote, diario, canal):
    achados = com_o_titulo(api, canal, pacote.dados["titulo"])
    fixado = diario.dados.get("chegando") or achados
    nossos = [video for video in achados if video in fixado and e_este_envio(api, pacote, diario, video)]
    for video in [video for video in achados if video not in nossos] + nossos[1:]:
        recusar(video)
    if nossos:
        diario.anotar(chegando=nossos)


def recurso_do_video(pacote):
    return {
        "snippet": {
            "title": pacote.dados["titulo"], "description": pacote.descricao(), "categoryId": CATEGORIA_TECNOLOGIA,
            "defaultLanguage": IDIOMA, "defaultAudioLanguage": IDIOMA,
        },
        "status": {"privacyStatus": pacotes.privacidade(pacote), "selfDeclaredMadeForKids": False},
    }


def abrir_sessao(api, pacote, diario):
    corpo = json.dumps(recurso_do_video(pacote), ensure_ascii=False).encode()
    tamanho = pacote.arquivo("video").stat().st_size
    cabecalhos = (("Content-Type", JSON_UTF8), ("X-Upload-Content-Length", str(tamanho)), ("X-Upload-Content-Type", "video/mp4"))
    pedido = Pedido("POST", api.endereco(SUBIDA + "videos", uploadType="resumable", part="snippet,status", notifySubscribers="false"), corpo, cabecalhos)
    resposta = api.insistir(lambda: api.pedir(pedido))
    sessao = resposta.cabecalhos.get("location")
    if resposta.codigo != 200 or not sessao:
        raise ErroDeEnvio(f"o YouTube não abriu o envio: {resposta.motivo()}")
    api.conferir_destino("PUT", sessao)
    diario.anotar(sessao=sessao, ultimo_pedaco=False, chegando=[], aberta_em=datetime.now(UTC).isoformat())


def mandar(api, sessao, faixa, corpo=b""):
    resposta = api.pedir(Pedido("PUT", sessao, corpo, (("Content-Range", f"bytes {faixa}"),)))
    if resposta.codigo in (200, 201):
        video = resposta.json().get("id")
        if not video:
            raise ErroDeEnvio("o YouTube aceitou o envio sem dizer o id do vídeo; confira no canal antes de tentar de novo")
        return None, video
    if resposta.codigo == 308:
        recebido = resposta.cabecalhos.get("range")
        return (int(recebido.rsplit("-", 1)[1]) + 1 if recebido else 0), None
    if resposta.codigo in (404, 410):
        return None, None
    raise ErroDeEnvio(f"o envio parou: {resposta.motivo()}")


def mandar_pedaco(api, diario, arquivo, faixa):
    posicao, total = faixa
    arquivo.seek(posicao)
    corpo = arquivo.read(min(PEDACO, total - posicao))
    fim = posicao + len(corpo)
    if not corpo:
        raise ErroDeEnvio("o arquivo do vídeo mudou de tamanho durante o envio")
    if fim == total:
        diario.anotar(ultimo_pedaco=True)
    return mandar(api, diario.dados["sessao"], f"{posicao}-{fim - 1}/{total}", corpo)


def subir_na_sessao(api, diario, arquivo, conferir):
    total = os.fstat(arquivo.fileno()).st_size
    posicao, falhas, perguntar = 0, 0, True
    while True:
        try:
            if not perguntar and posicao + PEDACO >= total:
                conferir()
            if perguntar:
                nova, video = mandar(api, diario.dados["sessao"], f"*/{total}")
            else:
                nova, video = mandar_pedaco(api, diario, arquivo, (posicao, total))
        except FalhaPassageira:
            falhas, perguntar = falhas + 1, True
            if falhas >= TENTATIVAS:
                raise
            api.dormir(2 ** falhas)
            continue
        if nova is None:
            return video
        falhas = 0 if posicao < nova < total else falhas + (not perguntar or nova == total)
        if falhas >= TENTATIVAS:
            raise FalhaPassageira("o YouTube parou de receber o arquivo; rode de novo para continuar do mesmo ponto")
        posicao, perguntar = nova, nova == total


def subir_video(api, pacote, diario, canal):
    caminho = pacote.arquivo("video")
    conferir = functools.partial(recusar_outro, api, pacote, diario, canal)
    if not diario.dados.get("sessao"):
        recusar_repetido(api, canal, pacote.dados["titulo"])
        abrir_sessao(api, pacote, diario)
    with open(caminho, "rb") as arquivo:
        video = subir_na_sessao(api, diario, arquivo, conferir)
    if video is None and diario.dados["ultimo_pedaco"]:
        conferir()
        raise ErroDeEnvio("a sessão venceu depois do último pedaço: o vídeo pode já estar no canal; confira no Studio, não envio outro")
    if video is None:
        diario.anotar(sessao=None)
        raise ErroDeEnvio("a sessão de envio venceu antes do fim; rode de novo para recomeçar, nada ficou no canal")
    diario.anotar(video=video, subiu_em=datetime.now(UTC).isoformat())
    if diario.dados.get("chegando") not in (None, [], [video]):
        raise ErroDeEnvio(f"podem existir dois vídeos no canal: {LINK}{video} e {LINK}{diario.dados['chegando'][0]}; confira no Studio")


def por_miniatura(api, pacote, diario):
    caminho = pacote.arquivo("miniatura")
    endereco = api.endereco(SUBIDA + "thumbnails/set", videoId=diario.dados["video"], uploadType="media")
    pedido = Pedido("POST", endereco, caminho.read_bytes(), (("Content-Type", pacotes.tipo_da_imagem(caminho)),))
    resposta = api.insistir(lambda: api.pedir(pedido))
    if resposta.codigo != 200:
        raise ErroDeEnvio(f"a miniatura não entrou: {resposta.motivo()}")
    diario.anotar(miniatura=True)


def legendas_do_idioma(api, video):
    itens = api.ler("captions", part="snippet", videoId=video)
    return [i["snippet"] for i in itens if i["snippet"].get("language") == IDIOMA and i["snippet"].get("trackKind", "").lower() != "asr"]


def corpo_da_legenda(video, srt):
    recurso = {"snippet": {"videoId": video, "language": IDIOMA, "name": "", "isDraft": False}}
    limite = hashlib.sha256(srt).hexdigest()
    cabeca = f"--{limite}\r\nContent-Type: {JSON_UTF8}\r\n\r\n{json.dumps(recurso)}\r\n--{limite}\r\nContent-Type: application/octet-stream\r\n\r\n"
    return cabeca.encode() + srt + f"\r\n--{limite}--\r\n".encode(), f"multipart/related; boundary={limite}"


def por_legenda(api, pacote, diario):
    video = diario.dados["video"]
    corpo, tipo = corpo_da_legenda(video, pacote.arquivo("legenda").read_bytes())
    pedido = Pedido("POST", api.endereco(SUBIDA + "captions", part="snippet", uploadType="multipart"), corpo, (("Content-Type", tipo),))

    def tentar():
        return None if legendas_do_idioma(api, video) else api.pedir(pedido)

    resposta = api.insistir(tentar)
    if resposta is not None and resposta.codigo != 200:
        raise ErroDeEnvio(f"a legenda não entrou: {resposta.motivo()}")
    diario.anotar(legenda=True)


def diferencas(item, pacote):
    texto, situacao = item["snippet"], item["status"]
    pares = {
        "canal": (texto.get("channelId"), pacote.dados["canal"]),
        "título": (texto.get("title"), pacote.dados["titulo"]),
        "descrição": (texto.get("description"), pacote.descricao()),
        "privacidade": (situacao.get("privacyStatus"), pacotes.privacidade(pacote)),
        "não é para crianças": (situacao.get("selfDeclaredMadeForKids"), False),
    }
    return [f"{nome}: o YouTube diz {lido!r}, o pacote pede {pedido!r}" for nome, (lido, pedido) in pares.items() if lido != pedido]


def pendencias(item, legendas, dados):
    espera = []
    if item["status"].get("uploadStatus") != "processed":
        espera.append("o YouTube ainda processa o vídeo")
    if "miniatura" in dados and not item["contentDetails"].get("hasCustomThumbnail"):
        espera.append("a miniatura ainda não aparece")
    if "legenda" in dados and [t.get("status") for t in legendas] != ["serving"]:
        espera.append("a legenda ainda não está no ar")
    return espera


def ler_de_volta(api, pacote, video):
    itens = api.ler("videos", part="snippet,status,contentDetails", id=video)
    if len(itens) != 1:
        return [], ["o vídeo ainda não aparece na leitura"]
    legendas = legendas_do_idioma(api, video)
    erros = diferencas(itens[0], pacote)
    if itens[0]["status"].get("uploadStatus") in ("failed", "rejected", "deleted"):
        motivo = itens[0]["status"].get("failureReason") or itens[0]["status"].get("rejectionReason")
        erros.append(f"o YouTube recusou o vídeo: {itens[0]['status']['uploadStatus']} {motivo}")
    erros += [f"a legenda falhou: {t.get('failureReason')}" for t in legendas if t.get("status") == "failed"]
    return erros, pendencias(itens[0], legendas, pacote.dados)


def esperar_leitura(api, pacote, video, voltas):
    for volta in range(voltas):
        erros, espera = ler_de_volta(api, pacote, video)
        if erros or not espera:
            break
        if volta < voltas - 1:
            api.dormir(ESPERA_DA_LEITURA_S)
    return erros, espera


def enviar(api, pacote, pasta=acesso.PASTA, voltas=VOLTAS_DE_LEITURA):
    achados = pacotes.problemas(pacote)
    if achados:
        raise ErroDeEnvio("o pacote foi reprovado:\n  " + "\n  ".join(achados))
    with abrir_diario(pasta, pacote) as diario:
        canal = conferir_canal(api, pacote)
        if not diario.dados.get("video"):
            subir_video(api, pacote, diario, canal)
        if "miniatura" in pacote.dados and not diario.dados.get("miniatura"):
            por_miniatura(api, pacote, diario)
        if "legenda" in pacote.dados and not diario.dados.get("legenda"):
            por_legenda(api, pacote, diario)
        erros, espera = esperar_leitura(api, pacote, diario.dados["video"], voltas)
        return LINK + diario.dados["video"], erros, espera
