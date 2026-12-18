import json
import subprocess
import sys
from pathlib import Path

import numpy as np
from PIL import Image

from scripts.video.montar.base import FF, ErroDeMontagem, sem_perda
from scripts.video.montar.imagem import DE_RGB
from scripts.video.montar.parte import Parte
from scripts.video.montar.plano import palavras_no_corte, plano
from scripts.video.montar.tempo import deixa
from scripts.video.montar.velocidade import velocidade_em

USO = "python -m scripts.video.mapa.clipes PARTE.json RAIZ FOTOS SAIDA"
FIXO, INICIO = "@fixo", "@inicio"


def hora_do_passo(passo, cenas, contexto):
    P, pal, comeco = contexto
    depois = float(passo.get("depois", 0.0))
    if passo["na"] == FIXO:
        return None
    if passo["na"] == INICIO:
        return comeco + depois * velocidade_em(P, comeco)
    horas = [t for t in (deixa(pal, c, passo["na"], passo.get("vez", 1)) for c in cenas) if t is not None]
    if not horas:
        raise ErroDeMontagem(f"mapa em fotos: a deixa {passo['na']!r} não é dita nas cenas {cenas}")
    return min(horas) + depois * velocidade_em(P, min(horas)) - P.pd.revelacao.adianto


def horas_dos_passos(fotos, contexto):
    horas, antes = [], None
    for n, passo in enumerate(fotos["passos"], 1):
        hora = hora_do_passo(passo, fotos["cenas"], contexto)
        if antes is not None and (hora is None or hora < antes - 1e-6):
            raise ErroDeMontagem(f"mapa em fotos: {fotos['chave']}: o passo {n} ({passo['na']!r}) entra antes do passo {n - 1}. "
                                 "Conserto: os passos ficam na ordem em que a fala os diz")
        horas.append(hora)
        antes = hora if hora is not None else antes
    return horas


def pesos(horas, t, duracao):
    alfas = [1.0] + [1.0 if hora is None else round(min(1.0, max(0.0, (t - hora) / duracao)), 3) for hora in horas]
    for n in range(1, len(alfas)):
        alfas[n] = min(alfas[n], alfas[n - 1])
    alfas.append(0.0)
    return tuple(round(alfas[n] - alfas[n + 1], 3) for n in range(len(alfas) - 1))


def misturar(imagens, peso):
    vivos = [(imagens[n], p) for n, p in enumerate(peso) if p > 0]
    if len(vivos) == 1:
        return vivos[0][0].tobytes()
    soma = sum(im.astype(np.float32) * p for im, p in vivos) / sum(p for _, p in vivos)
    return np.rint(soma).astype(np.uint8).tobytes()


def ancoras(pecas, comeco, fps):
    return [[round(p["f0"] / fps, 4), round((p["f0"] + p["n"] - 1) / fps, 4), round(p["t"] - comeco, 4)] for p in pecas]


def gravar(P, fotos_e_horas, janela, destino):
    q, (comeco, fim), (imagens, horas) = P.pd.quadro, janela, fotos_e_horas
    entrada = ["-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{q.largura}x{q.altura}", "-r", str(q.fps), "-i", "-", "-an", "-vf", DE_RGB]
    proc = subprocess.Popen(FF + entrada + sem_perda(P.pd) + [str(destino)], stdin=subprocess.PIPE)
    ultimo, dados = None, None
    for i in range(int(round((fim - comeco) * q.fps)) + 1):
        peso = pesos(horas, comeco + i / q.fps, P.pd.revelacao.duracao)
        if peso != ultimo:
            ultimo, dados = peso, misturar(imagens, peso)
        proc.stdin.write(dados)
    proc.stdin.close()
    if proc.wait() != 0:
        raise ErroDeMontagem(f"mapa em fotos: o ffmpeg não gravou {destino}")


def clipe_da_cena(P, pasta, saida):
    fotos = json.loads((pasta / "fotos.json").read_text(encoding="utf-8"))
    segs, fps = plano(P)[0], P.pd.quadro.fps
    pecas = [s for s in segs if s["cena"] in fotos["cenas"]]
    if not pecas:
        raise ErroDeMontagem(f"mapa em fotos: {fotos['chave']}: as cenas {fotos['cenas']} não estão no corte")
    comeco, fim = pecas[0]["t"], pecas[-1]["t"] + pecas[-1]["n"] / fps
    horas = horas_dos_passos(fotos, (P, palavras_no_corte(P), comeco))
    imagens = [np.asarray(Image.open(pasta / f"{n:02d}.png").convert("RGB")) for n in range(len(horas) + 1)]
    destino = saida / f"{fotos['chave']}.mp4"
    gravar(P, (imagens, horas), (comeco, fim), destino)
    return {"cenas": fotos["cenas"], "mapa": {"arquivo": str(destino), "velocidade": 1.0, "ancoras": ancoras(pecas, comeco, fps)},
            "passos": [None if hora is None else round(hora - comeco, 3) for hora in horas]}


def main(argv=None):
    args = sys.argv[1:] if argv is None else argv
    if len(args) != 4:
        sys.stderr.write(f"uso: {USO}\n")
        return 2
    P, saida = Parte(args[0], args[1]), Path(args[3])
    saida.mkdir(parents=True, exist_ok=True)
    try:
        feitos = [clipe_da_cena(P, pasta, saida) for pasta in sorted(Path(args[2]).iterdir()) if (pasta / "fotos.json").exists()]
    except ErroDeMontagem as erro:
        sys.stderr.write(f"{erro}\n")
        return 1
    (saida / "mapas.json").write_text(json.dumps(feitos, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    for feito in feitos:
        sys.stdout.write(f"{feito['mapa']['arquivo']}: cenas {feito['cenas']}, {len(feito['passos'])} passos, {len(feito['mapa']['ancoras'])} âncoras\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
