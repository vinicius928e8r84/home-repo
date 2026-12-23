from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from scripts.video.montar.base import dizer, mmss, rodar
from scripts.video.montar.final import FONTES
from scripts.video.montar.imagem import quadro_rgb
from scripts.video.montar.plano import plano
from scripts.video.montar.velocidade import saida, uniforme

QUADROS_JUNTOS = 4
CABECA = ["| # | Cena | Original | De – até (no original) | Entra em (vídeo final) | Tela | Zoom | Emenda | Fala |", "|---|---|---|---|---|---|---|---|---|"]


def _linha_do_trecho(P, segs, t):
    fps = P.pd.quadro.fps
    meus = [p for p in segs if p["k"] == t["i"]]
    a, b = meus[0]["f0"] / fps, (meus[-1]["f0"] + meus[-1]["n"]) / fps
    zs = "/".join(dict.fromkeys(f"{round(p['zoom'] * 100)}%" for p in meus))
    telas = "/".join(dict.fromkeys(p["tela"] for p in meus))
    return f"| {t['i'] + 1} | {t['cena']} | `{P.fontes[t['fonte']].video}` | {mmss(a)} – {mmss(b)} | {mmss(saida(P, meus[0]['t']))} | {telas} | {zs} | `{t['emenda']}` | {t['texto']} |"


def _guardados(P):
    if not P.guardados:
        return []
    return ["", "## Trechos guardados (fora deste corte, prontos para entrar)", ""] + [
        f"- cena {g['cena']}, `{g['arquivo']}`, {mmss(float(g['inicio']))} – {mmss(float(g['fim']))}: {g.get('texto', '')} ({g.get('nota', 'sem nota')})" for g in P.guardados]


def lista(P):
    segs, total = plano(P)
    vel = uniforme(P)
    a_quanto = f"a {vel}x" if vel is not None else "com a velocidade de cada trecho"
    ls = [f"# {P.cfg.get('titulo', P.nome)}: lista de cortes de `{P.saida.name}`", "",
          f"Gerada por `python -m scripts.video montar {P.arq_curto} lista`. {len(P.trechos)} trechos de {len(P.fontes)} originais, {len(segs)} peças, "
          f"{mmss(saida(P, total))} {a_quanto}. A imagem e o som de cada trecho vêm do arquivo da coluna **Original**; os tempos são os do original.", "",
          *CABECA]
    ls += [_linha_do_trecho(P, segs, t) for t in P.trechos]
    ls += _guardados(P)
    dest = P.saida.with_name(P.saida.stem + "-lista-de-cortes.md")
    dest.write_text("\n".join(ls) + "\n", encoding="utf-8")
    dizer(str(dest))


def _duracao(arq):
    r = rodar(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(arq)], capture_output=True, text=True)
    return float(r.stdout)


def _folha(P, arq, lote, fonte):
    f = Image.new("RGB", (1920, 270 * ((len(lote) + 3) // 4)))
    with ThreadPoolExecutor(QUADROS_JUNTOS) as ex:
        quadros = list(ex.map(lambda t: quadro_rgb(P.pd, arq, t, (480, 270)), lote))
    for j, (t, q) in enumerate(zip(lote, quadros)):
        if q is None:
            continue
        im = Image.fromarray(q)
        d = ImageDraw.Draw(im)
        d.rectangle((0, 0, 64, 24), fill=(0, 0, 0))
        d.text((5, 0), f"{int(t // 60)}:{int(t % 60):02d}", font=fonte, fill=(255, 220, 60))
        f.paste(im, ((j % 4) * 480, (j // 4) * 270))
    return f


def folha(P, arq=None, passo=None):
    arq = Path(arq) if arq else P.saida
    dur = _duracao(arq)
    fl = P.pd.folha
    passo = passo or (fl.passo_longo if dur > fl.passo_longo_acima_de else fl.passo_curto)
    fonte = ImageFont.truetype(str(FONTES / "NotoSans-SemiBold.ttf"), 18)
    ts = [passo / 2 + i * passo for i in range(int(dur / passo))] or [dur / 2]
    pasta = P.raiz / "folhas" / P.nome
    pasta.mkdir(parents=True, exist_ok=True)
    feitas = []
    for n in range(0, len(ts), 24):
        dest = pasta / f"{arq.stem}-{n // 24 + 1:02d}.jpg"
        _folha(P, arq, ts[n:n + 24], fonte).save(dest, quality=88)
        feitas.append(dest)
    dizer(f"{len(feitas)} folhas de contato em {pasta} (um quadro a cada {passo:g} s)")
    return feitas
