import base64
import io

from scripts.video.mapa import desenho


def decodificar(url):
    from PIL import Image

    return Image.open(io.BytesIO(base64.b64decode(url.split(",", 1)[1]))).convert("RGBA")


def sobre_o_fundo(imagem, estilo_do_mapa=None):
    from PIL import Image

    estilo = estilo_do_mapa or desenho.estilo()
    fundo = Image.new("RGBA", imagem.size, (*estilo["fundo"]["rgb"], 255))
    return Image.alpha_composite(fundo, imagem).convert("RGB")


def exportar_passo(pagina, passo, caminho):
    quadro = desenho.estilo()["quadro"]
    url, largura, altura = pagina.evaluate("([n, q]) => window.exportar(n, q)", [passo, [quadro["largura"], quadro["altura"]]])
    if (largura, altura) != (quadro["largura"], quadro["altura"]):
        raise ValueError(f"o export do tldraw saiu com {largura}x{altura}, esperado {quadro['largura']}x{quadro['altura']}")
    sobre_o_fundo(decodificar(url)).save(caminho)
