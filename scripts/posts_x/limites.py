import re
from typing import NamedTuple

from scripts.video.conferir.base import ErroDeConferencia, fluxo, sondar

MEGA = 1000 * 1000
MAIOR_TEXTO = {"youtube": 5000, "facebook": 2200, "instagram": 2200, "tiktok": 2200, "linkedin": 3000}
MAIS_NO_INSTAGRAM = {"#": 30, "@": 20}
FOLGA_DOS_QUADROS = 0.05


class Video(NamedTuple):
    segundos: float
    largura: int
    altura: int
    quadros: float
    tamanho: int


class Limite(NamedTuple):
    menor_s: float
    maior_s: float
    megas: int = 0


VIDEO = {
    "youtube": Limite(0, 180),
    "facebook": Limite(3, 90),
    "instagram": Limite(3, 15 * 60, 300),
    "linkedin": Limite(3, 30 * 60, 500),
}


def tamanho(rede, escrito):
    if rede == "youtube":
        return len(escrito.encode("utf-8"))
    return len(escrito.encode("utf-16-le")) // 2 if rede == "tiktok" else len(escrito)


def problemas_do_texto(rede, escrito):
    letras, maior = tamanho(rede, escrito), MAIOR_TEXTO[rede]
    achados = [f"o texto tem {letras} letras e o limite é {maior}; emoji e acento podem contar mais de uma"] if letras > maior else []
    if rede == "instagram":
        contas = {marca: len(re.findall(rf"(?<!\w){marca}\w", escrito)) for marca in MAIS_NO_INSTAGRAM}
        achados += [f"o texto tem {contas[marca]} {marca} e o Instagram aceita {cabe}" for marca, cabe in MAIS_NO_INSTAGRAM.items() if contas[marca] > cabe]
    return achados


def _quadros(faixa):
    de_cima, _, de_baixo = str(faixa.get("avg_frame_rate", "0/0")).partition("/")
    return float(de_cima) / float(de_baixo) if float(de_baixo or 1) else 0.0


def _deitado(faixa):
    return any(abs(int(dado.get("rotation", 0))) % 180 == 90 for dado in faixa.get("side_data_list", ()))


def medir(caminho):
    try:
        sonda = sondar(caminho)
        faixa = fluxo(sonda, "video")
        lados = int(faixa["width"]), int(faixa["height"])
        largura, altura = reversed(lados) if _deitado(faixa) else lados
        return Video(float(sonda["format"]["duration"]), largura, altura, _quadros(faixa), caminho.stat().st_size)
    except (ErroDeConferencia, KeyError, TypeError, ValueError) as erro:
        raise ValueError("não consegui abrir o vídeo para medir; ele pode estar quebrado") from erro


def _do_facebook(video):
    achados = []
    if min(video.largura, video.altura) < 540:
        achados.append(f"o vídeo tem {video.largura}x{video.altura} e o Facebook pede pelo menos 540x960")
    if not 9 / 16 - 0.01 <= video.largura / video.altura <= 16 / 9 + 0.01:
        achados.append("o vídeo é estreito ou largo demais para o Facebook")
    if not 24 - FOLGA_DOS_QUADROS <= video.quadros <= 60 + FOLGA_DOS_QUADROS:
        achados.append(f"o vídeo tem {video.quadros:.0f} quadros por segundo e o Facebook aceita de 24 a 60")
    return achados


def problemas_do_video(rede, video):
    limite = VIDEO.get(rede)
    if not limite:
        return []
    achados = []
    if not limite.menor_s <= video.segundos <= limite.maior_s:
        achados.append(f"o vídeo tem {video.segundos:.1f} s e aqui cabe de {limite.menor_s} a {limite.maior_s} s")
    if limite.megas and video.tamanho > limite.megas * MEGA:
        achados.append(f"o vídeo tem {video.tamanho / MEGA:.0f} MB e o limite é {limite.megas} MB")
    if rede == "youtube" and video.largura > video.altura:
        achados.append("o vídeo está deitado e o Short precisa ser em pé ou quadrado")
    return achados + (_do_facebook(video) if rede == "facebook" else [])
