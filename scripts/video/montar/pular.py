import hashlib
import json
from pathlib import Path

from scripts.video.montar.base import caminho_de, dizer
from scripts.video.montar.plano import plano
from scripts.video.montar.selo import _visto, versao_do_codigo

ETAPAS = {"legendas": ("ass", True), "som": ("som", False)}
ARQUIVOS_DA_FONTE = ("palavras.json", "db10ms.npy", "mic48k.wav")


def _musica(P):
    ext = P.cfg.get("musica") or P.pd.som.musica_faixa
    return caminho_de(P.raiz, ext) if ext else None


def _entradas(P):
    achados = [f.pasta / a for f in P.fontes.values() for a in ARQUIVOS_DA_FONTE]
    achados.append(_musica(P))
    return [_visto(a) for a in achados if a]


def _serie(o):
    return o.name if isinstance(o, Path) else vars(o)


def chave(P, nome):
    modulo, com_texto = ETAPAS[nome]
    pd = {k: v for k, v in vars(P.pd).items() if k != "codificacao"}
    trechos = [t if com_texto else {k: v for k, v in t.items() if k != "texto"} for t in P.trechos]
    dados = [versao_do_codigo(modulo), pd, P.cfg if com_texto else P.cfg.get("musica"), trechos, P.telas, P.cenas, plano(P), _entradas(P)]
    return hashlib.sha1(json.dumps(dados, sort_keys=True, default=_serie).encode()).hexdigest()


def etapa(P, nome, saidas, fazer):
    selo = P.trab / f"{nome}.chave"
    atual = chave(P, nome)
    em_dia = selo.exists() and selo.read_text(encoding="utf-8") == atual
    if em_dia and all((P.trab / s).exists() for s in saidas):
        dizer(f"{nome}: entrada igual, pulei")
        return
    selo.unlink(missing_ok=True)
    fazer()
    P.trab.mkdir(parents=True, exist_ok=True)
    selo.write_text(atual, encoding="utf-8")
