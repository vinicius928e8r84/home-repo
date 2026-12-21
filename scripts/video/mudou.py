import argparse
import json
import subprocess
import sys
from collections import defaultdict
from fractions import Fraction

HZ = 48000
JANELA = HZ // 50
PISO = 3e-4
RELATIVO = 0.2


def extrair(arquivo, *opcoes):
    return subprocess.check_output(["ffmpeg", "-v", "error", "-xerror", "-copyts", "-i", arquivo, *opcoes, "-"])


def exibicao(arquivo):
    campos = "stream=width,height,sample_aspect_ratio,display_aspect_ratio,pix_fmt,color_space,color_range:stream_side_data"
    bruto = subprocess.check_output(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", campos, "-of", "json", arquivo])
    return json.loads(bruto)["streams"]


def pacotes(arquivo):
    saida = extrair(arquivo, "-map", "0:v:0", "-c", "copy", "-f", "framemd5").decode().splitlines()
    base, lista = None, []
    for linha in saida:
        if linha.startswith("#tb 0:"):
            base = Fraction(linha.split()[-1])
        elif not linha.startswith("#"):
            _, _, pts, duracao, tamanho, soma = [c.strip() for c in linha.split(",")]
            lista.append((int(pts) * base, (int(pts) + int(duracao)) * base, (tamanho, soma)))
    if not lista:
        raise ValueError(f"{arquivo}: sem vídeo")
    return sorted(lista)


def juntar(lista, inicio, fim, valor):
    if lista and lista[-1][1] == inicio and lista[-1][2] == valor:
        lista[-1] = (lista[-1][0], fim, valor)
    elif fim > inicio:
        lista.append((inicio, fim, valor))


def blocos_de_video(a, b):
    onde = defaultdict(set)
    for inicio, _, chave in a:
        onde[chave].add(inicio)
    blocos, anterior = [], 0
    for inicio, fim, chave in b:
        locais = onde[chave]
        if inicio + anterior in locais:
            delta = anterior
        elif len(locais) == 1:
            delta = next(iter(locais)) - inicio
        else:
            delta = None
        juntar(blocos, inicio, fim, delta)
        anterior = delta if delta is not None else anterior
    return blocos


def decodificar(arquivo):
    import numpy as np
    bruto = extrair(arquivo, "-map", "0:a:0", "-af", "aresample=48000:async=1:first_pts=0", "-ac", "2", "-f", "f32le")
    return np.frombuffer(bruto, dtype="<f4").reshape(-1, 2)


def trecho(som, inicio, fim):
    import numpy as np
    saida = np.zeros((fim - inicio, 2), dtype=np.float32)
    ini, fi = max(inicio, 0), min(fim, len(som))
    if fi > ini:
        saida[ini - inicio:fi - inicio] = som[ini:fi]
    return saida


def rms(x):
    import numpy as np
    return np.sqrt((x ** 2).reshape(-1, JANELA * 2).mean(axis=1))


def janelas_de_audio(a, b, blocos, duracao):
    import numpy as np
    total = -(-int(duracao * HZ) // JANELA)
    mudadas = np.zeros(total, dtype=bool)
    delta, pos = 0, 0
    marcos = [(int(i * HZ) // JANELA, int(f * HZ) // JANELA, d) for i, f, d in blocos]
    marcos.append((total, total, None))
    for ini, fim, d in marcos:
        for primeira, ultima, desl in ((pos, min(ini, total), delta), (ini, min(fim, total), delta if d is None else d)):
            if ultima > primeira:
                s = primeira * JANELA
                n = (ultima - primeira) * JANELA
                velho = trecho(a, s + round(desl * HZ), s + n + round(desl * HZ))
                novo = trecho(b, s, s + n)
                mudadas[primeira:ultima] = rms(novo - velho) > np.maximum(RELATIVO * np.maximum(rms(novo), rms(velho)), PISO)
        pos = max(pos, min(fim, total))
        delta = delta if d is None else d
    return mudadas


def em_intervalos(mudadas):
    saida, ini = [], None
    for i, m in enumerate(list(mudadas) + [False]):
        if m and ini is None:
            ini = i
        elif not m and ini is not None:
            saida.append([round(ini * JANELA / HZ, 3), round(i * JANELA / HZ, 3)])
            ini = None
    return saida


def comparar(arq_a, arq_b):
    a, b = pacotes(arq_a), pacotes(arq_b)
    blocos = blocos_de_video(a, b)
    som_a, som_b = decodificar(arq_a), decodificar(arq_b)
    fim_a, fim_b = float(a[-1][1]), float(b[-1][1])
    duracao = max(fim_b, len(som_b) / HZ)
    mudadas_video = [(float(i), float(f)) for i, f, d in blocos if d is None]
    mudou_exibicao = exibicao(arq_a) != exibicao(arq_b)
    if mudou_exibicao:
        mudadas_video = [(0.0, fim_b)]
    removido = [[round(fim_b, 3), round(fim_a, 3)]] if fim_a > fim_b else []
    audio = em_intervalos(janelas_de_audio(som_a, som_b, blocos, max(duracao, len(som_a) / HZ)))
    return {
        "duracao": round(duracao, 3),
        "video_mudado": [[round(i, 3), round(f, 3)] for i, f in mudadas_video],
        "video_deslocado": [[round(float(i), 3), round(float(f), 3), round(float(d), 3)] for i, f, d in blocos if d],
        "video_removido_no_fim": removido,
        "exibicao_mudou": mudou_exibicao,
        "audio_mudado": audio,
    }


def resumo(r):
    def soma(lista):
        return sum(f - i for i, f, *_ in lista)
    return "\n".join([
        f"vídeo de {r['duracao']} s",
        f"vídeo mudado: {len(r['video_mudado'])} trechos, {soma(r['video_mudado']):.2f} s",
        f"áudio mudado: {len(r['audio_mudado'])} trechos, {soma(r['audio_mudado']):.2f} s",
        f"vídeo deslocado no tempo: {len(r['video_deslocado'])} trechos",
        f"vídeo cortado do fim de A: {soma(r['video_removido_no_fim']):.2f} s",
        f"rotação, proporção ou formato do vídeo mudou: {'sim' if r['exibicao_mudou'] else 'não'}",
    ] + [f"  {i:.2f}–{f:.2f} s (áudio)" for i, f in r["audio_mudado"][:20]])


def main(argv):
    p = argparse.ArgumentParser(prog="python -m scripts.video mudou", description="o que mudou de A para B, no tempo de B")
    p.add_argument("a", help="a versão anterior (.mp4)")
    p.add_argument("b", help="a versão nova (.mp4)")
    p.add_argument("--json", action="store_true", help="imprime o resultado em JSON")
    args = p.parse_args(argv)
    try:
        r = comparar(args.a, args.b)
    except (ValueError, subprocess.CalledProcessError, OSError) as erro:
        sys.stderr.write(f"mudou: {erro}\n")
        return 2
    sys.stdout.write((json.dumps(r, ensure_ascii=False) if args.json else resumo(r)) + "\n")
    return 0
