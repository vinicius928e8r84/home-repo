import os
import shutil
import subprocess
import tempfile

FONTE = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
QUADROS = 10
LARGURA_DO_QUADRO = 256
ALTURA_DO_QUADRO = 144
ALTURA_DO_ROTULO = 64
THREADS_DO_FFMPEG = 2


class ErroDeFolha(Exception):
    pass


def rodar_ffmpeg(argumentos):
    comando = ["nice", "-n", "19", "ffmpeg", "-nostdin", "-loglevel", "error", "-y", "-threads", str(THREADS_DO_FFMPEG), *argumentos]
    resposta = subprocess.run(comando, capture_output=True, text=True, check=False)
    if resposta.returncode != 0:
        motivo = (resposta.stderr.strip().splitlines() or ["o ffmpeg falhou sem mensagem"])[-1]
        raise ErroDeFolha(motivo)


def filtro_da_linha(arquivo_do_rotulo, duracao):
    largura = QUADROS * LARGURA_DO_QUADRO
    altura = ALTURA_DO_QUADRO + ALTURA_DO_ROTULO
    ritmo = QUADROS / max(duracao, 1.0)
    return (
        f"fps={ritmo:.6f},scale={LARGURA_DO_QUADRO}:{ALTURA_DO_QUADRO},tile={QUADROS}x1,"
        f"pad={largura}:{altura}:0:{ALTURA_DO_ROTULO},"
        f"drawtext=fontfile={FONTE}:textfile={arquivo_do_rotulo}:fontcolor=white:fontsize=20:line_spacing=8:x=10:y=8"
    )


def linha_de_quadros(video, trecho, rotulo, destino):
    inicio, fim = trecho
    with tempfile.TemporaryDirectory(prefix="video-rotulo-") as pasta:
        arquivo = os.path.join(pasta, "rotulo.txt")
        with open(arquivo, "w", encoding="utf-8") as saida:
            saida.write(rotulo)
        rodar_ffmpeg([
            "-ss", f"{inicio:.3f}", "-t", f"{fim - inicio:.3f}", "-i", video,
            "-vf", filtro_da_linha(arquivo, fim - inicio), "-frames:v", "1", "-q:v", "3", destino,
        ])
    return destino


def empilhar(linhas, destino):
    if len(linhas) == 1:
        shutil.copyfile(linhas[0], destino)
        return destino
    entradas = [parte for linha in linhas for parte in ("-i", linha)]
    ligacao = "".join(f"[{i}:v]" for i in range(len(linhas))) + f"vstack=inputs={len(linhas)}"
    rodar_ffmpeg([*entradas, "-filter_complex", ligacao, "-frames:v", "1", "-q:v", "3", destino])
    return destino


def gerar_folha(video, rotulos_e_trechos, destino):
    if not os.path.isfile(FONTE):
        raise ErroDeFolha(f"falta a fonte {FONTE} (pacote fonts-dejavu-core) para escrever as medidas na folha")
    os.makedirs(os.path.dirname(os.path.abspath(destino)), exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="video-folha-") as pasta:
        linhas = [
            linha_de_quadros(video, trecho, rotulo, os.path.join(pasta, f"linha-{i}.jpg"))
            for i, (rotulo, trecho) in enumerate(rotulos_e_trechos)
        ]
        return empilhar(linhas, destino)
