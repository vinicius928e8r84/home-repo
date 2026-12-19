import base64
import io

from scripts.video.gravar.base import LIMITES, ErroDaGravacao, certo, errado

AMB = LIMITES["ambiente"]
TIPOS_DE_MICROFONE = ("wasapi_input_capture", "coreaudio_input_capture", "pulse_input_capture", "alsa_input_capture")
TIPOS_DE_CAMERA = ("dshow_input", "av_capture_input", "av_capture_input_v2", "v4l2_input")


def entradas(pedir):
    return pedir("GetInputList").get("inputs", [])


def escolher(lista, tipos, nome, alvo):
    rotulo, opcao = alvo
    if nome:
        achada = [e for e in lista if e["inputName"] == nome]
        if not achada:
            raise ErroDaGravacao(f"o OBS não tem {rotulo} chamado {nome!r}; veja os nomes no OBS ou tire {opcao}")
        return nome
    achadas = [e["inputName"] for e in lista if e["inputKind"] in tipos or (rotulo == "câmera" and "droid" in e["inputName"].lower())]
    if len(achadas) != 1:
        quantas = "nenhuma" if not achadas else f"{len(achadas)} ({', '.join(achadas)})"
        raise ErroDaGravacao(f"achei {quantas} fonte de {rotulo} no OBS; diga qual com {opcao}")
    return achadas[0]


def cena(pedir, esperada=None):
    esperada = esperada or AMB["cena"]
    atual = pedir("GetCurrentProgramScene").get("currentProgramSceneName")
    if atual == esperada:
        return certo("cena", f"o OBS está na cena {atual!r}")
    return errado("cena", f"o OBS está na cena {atual!r} e a gravação pede {esperada!r}", f"troque para a cena {esperada!r} no OBS")


def video(pedir):
    d = pedir("GetVideoSettings")
    saida = (d.get("outputWidth"), d.get("outputHeight"))
    fps = d["fpsNumerator"] / d["fpsDenominator"] if d.get("fpsDenominator") else None
    quer = (AMB["largura"], AMB["altura"])
    if saida == quer and fps == AMB["fps"]:
        return certo("video", f"{saida[0]}x{saida[1]} a {fps:g} quadros por segundo")
    visto = f"{saida[0]}x{saida[1]} a {fps:g} quadros" if fps else f"{saida[0]}x{saida[1]}"
    return errado("video", f"o OBS grava {visto}", f"em Configurações > Vídeo, ponha a resolução de saída em {quer[0]}x{quer[1]} e {AMB['fps']} FPS")


def nome_do_arquivo(pedir, padrao=None):
    padrao = padrao or AMB["nome_do_arquivo"]
    d = pedir("GetProfileParameter", {"parameterCategory": "Output", "parameterName": "FilenameFormatting"})
    valor = d.get("parameterValue") or d.get("defaultParameterValue")
    if valor == padrao:
        return certo("nome_do_arquivo", f"o nome sai como {valor!r}")
    return errado("nome_do_arquivo", f"o nome sai como {valor!r}, o padrão é {padrao!r}", f"em Configurações > Avançado > Gravação, ponha o formato do nome em {padrao!r}")


def microfone(pedir, nome=None):
    nome = escolher(entradas(pedir), TIPOS_DE_MICROFONE, nome, ("microfone", "--microfone"))
    mudo = pedir("GetInputMute", {"inputName": nome}).get("inputMuted")
    db = pedir("GetInputVolume", {"inputName": nome}).get("inputVolumeDb")
    if mudo:
        return errado("microfone", f"{nome!r} está mudo no OBS", f"desmute {nome!r} no mixer de áudio do OBS")
    if db is None or db <= AMB["microfone_db_minimo"]:
        return errado("microfone", f"o volume de {nome!r} está em {db} dB", f"suba o volume de {nome!r} no mixer do OBS (acima de {AMB['microfone_db_minimo']:g} dB)")
    return certo("microfone", f"{nome!r} ativo, a {db:g} dB")


def estatistica_da_imagem(dados):
    import numpy
    from PIL import Image

    bruto = base64.b64decode(dados.split(",", 1)[-1])
    cinza = numpy.asarray(Image.open(io.BytesIO(bruto)).convert("L"), dtype=numpy.float32)
    return float(cinza.mean()), float(cinza.std())


def camera(pedir, nome=None):
    nome = escolher(entradas(pedir), TIPOS_DE_CAMERA, nome, ("câmera", "--camera"))
    pedido = {"sourceName": nome, "imageFormat": "png", "imageWidth": 320, "imageHeight": 180}
    brilho, desvio = estatistica_da_imagem(pedir("GetSourceScreenshot", pedido)["imageData"])
    if brilho < AMB["camera_brilho_minimo"]:
        return errado("camera", f"{nome!r} manda imagem preta (brilho {brilho:.0f})", f"abra a câmera, tire a tampa e confira a fonte {nome!r} no OBS")
    if desvio < AMB["camera_desvio_minimo"]:
        return errado("camera", f"{nome!r} manda imagem lisa, sem nada nela (desvio {desvio:.1f})", f"a câmera travou: reconecte o celular ou reative a fonte {nome!r}")
    return certo("camera", f"{nome!r} com imagem (brilho {brilho:.0f}, desvio {desvio:.1f})")


def disco(pedir):
    livre = pedir("GetStats").get("availableDiskSpace")
    if livre is None:
        return errado("disco", "o OBS não informou o espaço livre", "confira o disco do PC à mão")
    if livre < AMB["disco_livre_mb"]:
        return errado("disco", f"{livre:.0f} MB livres no disco da gravação", f"libere espaço: a sessão pede ao menos {AMB['disco_livre_mb']} MB")
    return certo("disco", f"{livre / 1024:.1f} GB livres")


def todas(pedir, nomes=None):
    nomes = nomes or {}
    checagens = (
        ("cena", lambda: cena(pedir, nomes.get("cena"))), ("video", lambda: video(pedir)),
        ("nome_do_arquivo", lambda: nome_do_arquivo(pedir, nomes.get("padrao"))),
        ("microfone", lambda: microfone(pedir, nomes.get("microfone"))), ("camera", lambda: camera(pedir, nomes.get("camera"))),
        ("disco", lambda: disco(pedir)),
    )
    achados = []
    for nome, funcao in checagens:
        try:
            achados.append(funcao())
        except ErroDaGravacao as erro:
            achados.append(errado(nome, str(erro), "veja a mensagem e rode de novo"))
        except (KeyError, TypeError, ValueError) as erro:
            achados.append(errado(nome, f"a resposta do OBS veio fora do formato ({type(erro).__name__}: {erro})", "confira a versão do obs-websocket (5.x)"))
    return achados
