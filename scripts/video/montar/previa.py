from pathlib import Path

SUFIXO = "-rascunho"
ALTURA, LARGURA = 720, 1280
MEMORIA_MB = 1024
VIDEO = ["-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p", "-profile:v", "high"]
AVISO = "rascunho: compressão do final pendente (só o final em 1080p, x264 slow crf14, vai ao dono como entrega)"


def com_sufixo(caminho):
    caminho = Path(caminho)
    return caminho if caminho.stem.endswith(SUFIXO) else caminho.with_name(caminho.stem + SUFIXO + caminho.suffix)


def sem_sufixo(caminho):
    caminho = Path(caminho)
    return caminho.with_name(caminho.stem.removesuffix(SUFIXO) + caminho.suffix)


def e_rascunho(caminho):
    from scripts.video.conferir.compressao import linha_do_x264

    caminho = Path(caminho)
    if caminho.stem.endswith(SUFIXO):
        return True
    linha = linha_do_x264(caminho) if caminho.is_file() else None
    return linha is not None and {"crf=20.0", "subme=2"} <= set(linha.split())


def escala(P):
    return f",scale={LARGURA}:{ALTURA}" if getattr(P, "rascunho", False) else ""


def pasta_dos_blocos(P):
    return P.trab / ("final-blocos" + SUFIXO if getattr(P, "rascunho", False) else "final-blocos")


def aplicar(P):
    P.rascunho = True
    P.saida = com_sufixo(P.saida)
    P.pd.codificacao.final_video = list(VIDEO)
    P.clipes_leves = not any(c.get("camada") for c in P.cenas.values())
    if P.clipes_leves:
        P.clipes_dir = P.trab / ("clipes" + SUFIXO)
        P.pd.codificacao.fios_final, P.pd.codificacao.memoria_clipe_mb = 1, MEMORIA_MB
