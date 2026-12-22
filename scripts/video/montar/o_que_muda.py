import contextlib
import io
import json
import re
import tempfile
from collections import Counter
from pathlib import Path

from scripts.video.montar import pular
from scripts.video.montar.ass import legendas
from scripts.video.montar.base import dizer
from scripts.video.montar.compor import e_de_mapa
from scripts.video.montar.filtro import _clipe_de
from scripts.video.montar.final_blocos import _ass_do_bloco, _blocos, _chave, _limites, camadas_dos_blocos
from scripts.video.montar.geo import chave_do_trecho
from scripts.video.montar.plano import plano
from scripts.video.montar.selo import com_selo

FONTE = re.compile(r"(.+-\d{6}-\d{4})-[0-9a-f]{10}")
CHAVE_DE = {"mapa": "mapa (geo, tempo, mapa pronto ou estilo)", "cob": "cobertura (imagem, caixas ou tempo)", "mot": "motion (desenho ou tempo)"}
GEO = "geo ainda não calculado (o clipe de mapa só pode ser comparado depois do geo)"
SELO = "selo (código que desenha, ffmpeg ou arquivo de origem)"


def _motivo_do_clipe(base, cache):
    if any(re.fullmatch(re.escape(base) + r"-[0-9a-f]{8}\.mp4", n) for n in cache):
        return SELO
    fonte = FONTE.fullmatch(base)
    if fonte:
        existe = any(n.startswith(fonte.group(1) + "-") for n in cache)
        return "filtro (zoom ou arquivo de origem)" if existe else "tempo (início ou tamanho do clipe)"
    return CHAVE_DE.get(base.split("-")[0], "chave do clipe")


def _legendas_novas(P):
    antes = P.trab
    with tempfile.TemporaryDirectory() as d, contextlib.redirect_stdout(io.StringIO()):
        P.trab = Path(d)
        try:
            legendas(P)
        finally:
            P.trab = antes
        return (Path(d) / "legendas.ass").read_text(encoding="utf-8")


def _legenda_mudou(P, quadros, ass, antigo):
    fps = P.pd.quadro.fps
    return antigo is not None and _ass_do_bloco(antigo, *quadros, fps) != _ass_do_bloco(ass, *quadros, fps)


def _campos_do_bloco(motivos, legenda_mudou):
    campos = [f"{n} clipe(s): {m}" for m, n in Counter(motivos).items()]
    if legenda_mudou:
        campos.append("legenda")
    return campos or ["tempo, velocidade, codificação ou código do bloco (o cache guarda só o hash)"]


def _geo_so_lendo(P):
    g = json.loads(P.geo_arq.read_text()) if P.geo_arq.exists() else {}
    P._geo = g
    return [t["i"] for t in P.trechos if P.telas[t["tela"]].get("zoom") == "dono" and chave_do_trecho(P, t) not in g]


def _etapa(P, nome):
    selo = P.trab / f"{nome}.chave"
    return "em dia" if selo.exists() and selo.read_text(encoding="utf-8") == pular.chave(P, nome) else "seria refeita"


def o_que_muda(P):
    sem_geo = _geo_so_lendo(P)
    segs, total = plano(P)
    cache = {a.name for a in P.clipes_dir.iterdir()} if P.clipes_dir.is_dir() else set()
    motivos = {}
    for p in segs:
        clipe = _clipe_de(P, p)
        p["arq"] = com_selo(P, p, clipe)
        if p["arq"].name not in cache:
            motivos[id(p)] = GEO if p["k"] in sem_geo and e_de_mapa(P, p) else _motivo_do_clipe(clipe[0].stem, cache)
    ass, velho = _legendas_novas(P), P.trab / "legendas.ass"
    antigo = velho.read_text(encoding="utf-8") if velho.exists() else None
    dizer(f"o que muda em {P.nome} (só leitura: nada foi gravado em {P.trab})")
    if sem_geo:
        dizer(f"geo seria calculado: {len(sem_geo)} trecho(s) (nada foi calculado nem gravado)")
    dizer(f"clipes: {len(motivos)} de {len(segs)} seriam refeitos" + "".join(f"\n  {n} por {m}" for m, n in Counter(motivos.values()).most_common()))
    blocos, refeitos = _blocos(P, segs), 0
    limites = _limites(P, blocos, total)
    camadas_dos_blocos(P, list(zip(blocos, limites)), ass, False)
    for i, (bloco, quadros) in enumerate(zip(blocos, limites), 1):
        if (P.trab / "final-blocos" / f"{_chave(P, bloco, quadros, ass)}.mp4").exists():
            dizer(f"  bloco {i} (cena {P.trechos[bloco[0]['k']]['cena']}, {len(bloco)} clipes): igual")
            continue
        refeitos += 1
        dizer(f"  bloco {i} (cena {P.trechos[bloco[0]['k']]['cena']}, {len(bloco)} clipes): refeito por " + "; ".join(_campos_do_bloco([motivos[id(p)] for p in bloco if id(p) in motivos], _legenda_mudou(P, quadros, ass, antigo))))
    dizer(f"blocos: {refeitos} de {len(blocos)} seriam refeitos")
    dizer(f"etapas: legendas {_etapa(P, 'legendas')}, som {_etapa(P, 'som')}")
