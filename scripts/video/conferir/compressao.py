import re
from fractions import Fraction
from pathlib import Path

from scripts.video.conferir.base import LIMITES, fluxo
from scripts.video.montar import padrao

BLOCO = 4 * 1024 * 1024
ASSINATURA = re.compile(rb"x264 - core \d+[^\x00]*?options: ([^\x00]*)")


def linha_do_x264(caminho):
    limite = LIMITES["compressao"]["bytes_para_procurar"]
    resto, lido = b"", 0
    with open(caminho, "rb") as arquivo:
        while lido < limite:
            pedaco = arquivo.read(BLOCO)
            if not pedaco:
                return None
            achou = ASSINATURA.search(resto + pedaco)
            if achou:
                return achou.group(1).decode("latin-1").strip()
            resto, lido = pedaco[-4096:], lido + len(pedaco)
    return None


def opcoes_do_x264(linha):
    return dict(p.split("=", 1) for p in linha.split() if "=" in p)


def taxa_do_som(sonda, caminho):
    som = fluxo(sonda, "audio")
    if som and som.get("bit_rate"):
        return int(som["bit_rate"]) / 1000
    return None


def problemas_da_imagem(sonda, em_pe=False):
    lim = LIMITES["compressao"]
    v = fluxo(sonda, "video")
    if v is None:
        return ["o arquivo não tem imagem"]
    achados = []
    if v.get("codec_name") != lim["codec"]:
        achados.append(f"imagem {v.get('codec_name')}, pedido {lim['codec']}")
    if v.get("profile") != lim["perfil"]:
        achados.append(f"perfil {v.get('profile')}, pedido {lim['perfil']}")
    largura, altura = (lim["altura"], lim["largura"]) if em_pe else (lim["largura"], lim["altura"])
    if (v.get("width"), v.get("height")) != (largura, altura):
        achados.append(f"{v.get('width')}x{v.get('height')}, pedido {largura}x{altura}")
    fps = Fraction(v.get("r_frame_rate", "0/1"))
    if fps != lim["quadros"]:
        achados.append(f"{float(fps):.3f} quadros por segundo, pedido {lim['quadros']}")
    return achados


def problemas_do_x264(caminho):
    linha = linha_do_x264(caminho)
    if linha is None:
        return ["não achei no arquivo a linha de opções que o x264 grava (o arquivo não passou pelo x264?)"]
    achadas = opcoes_do_x264(linha)
    return [f"x264 {k}={achadas.get(k)}, pedido {k}={v}" for k, v in LIMITES["compressao"]["x264"].items() if achadas.get(k) != v]


def problemas_do_som(sonda, caminho):
    lim = LIMITES["compressao"]
    s = fluxo(sonda, "audio")
    if s is None:
        return ["o arquivo não tem som"]
    achados = []
    if s.get("codec_name") != lim["audio_codec"]:
        achados.append(f"som {s.get('codec_name')}, pedido {lim['audio_codec']}")
    if int(s.get("channels", 0)) != lim["canais"]:
        achados.append(f"{s.get('channels')} canais, pedido estéreo")
    if int(s.get("sample_rate", 0)) != lim["taxa_hz"]:
        achados.append(f"{s.get('sample_rate')} Hz, pedido {lim['taxa_hz']}")
    kbps = taxa_do_som(sonda, caminho)
    if kbps is None or kbps < lim["kbps_minimo"]:
        achados.append(f"taxa do som medida {kbps if kbps is None else round(kbps)}k, mínimo {lim['kbps_minimo']}k")
    return achados


def comando_de_montar(opcoes):
    texto = Path(opcoes.comando_montar).read_text(encoding="utf-8") if Path(opcoes.comando_montar).is_file() else opcoes.comando_montar
    return texto, "o comando dado em --comando-montar"


def comando_do_padrao():
    c = padrao.carregar().codificacao
    return " ".join(list(c.final_video) + list(c.final_audio)), "o padrao.json que o montar lê"


def problemas_do_comando(opcoes):
    texto, origem = comando_de_montar(opcoes) if opcoes.comando_montar else comando_do_padrao()
    texto = re.sub(r"\s+", " ", texto.replace("=", " "))
    faltam = [p for p in LIMITES["compressao"]["comando"] if p not in texto]
    return [f"{origem} não traz `{p}`" for p in faltam]


def conferir_compressao(c):
    sonda = c.sonda()
    problemas = problemas_da_imagem(sonda) + problemas_do_x264(c.video)
    c.rel.trava("compressao", "imagem h264 High 1080p30, x264 crf=14.0, slow e tune film", problemas, "lido do arquivo: h264 High, 1920x1080, 30 quadros, crf=14.0 e os valores do slow e do tune film")
    c.rel.trava("compressao", "som AAC estéreo 48 kHz com 256k ou mais medidos", problemas_do_som(sonda, c.video), "AAC estéreo, 48 kHz, taxa medida acima de 256k")
    c.rel.trava("compressao", "os 320k, o slow, o crf 14 e o tune film pedidos no comando do montar", problemas_do_comando(c.op), "o comando traz -preset slow, -crf 14, -tune film e -b:a 320k")
