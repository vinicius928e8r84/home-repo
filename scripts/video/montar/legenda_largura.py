import struct
from functools import lru_cache
from pathlib import Path

from PIL import ImageFont

FONTES = Path(__file__).resolve().parents[1] / "fontes-tipo"


def _tabela(dados, nome):
    for i in range(struct.unpack(">H", dados[4:6])[0]):
        tag, _, inicio, _ = struct.unpack(">4sIII", dados[12 + 16 * i:28 + 16 * i])
        if tag.decode("latin-1") == nome:
            return inicio
    raise ValueError(f"a fonte nao tem a tabela {nome}")


def _altura_do_libass(dados):
    os2 = _tabela(dados, "OS/2")
    acima, abaixo = struct.unpack(">HH", dados[os2 + 74:os2 + 78])
    return acima + abaixo


def _unidades(dados):
    cabeca = _tabela(dados, "head")
    return struct.unpack(">H", dados[cabeca + 18:cabeca + 20])[0]


@lru_cache(maxsize=None)
def _letra(arquivo, tamanho):
    caminho = FONTES / arquivo
    dados = caminho.read_bytes()
    corpo = tamanho * _unidades(dados) / _altura_do_libass(dados)
    return ImageFont.truetype(str(caminho), corpo)


@lru_cache(maxsize=None)
def _medir(texto, arquivo, tamanho):
    return _letra(arquivo, tamanho).getlength(texto)


def largura(texto, lg):
    return _medir(texto, lg.arquivo_da_fonte, lg.tamanho)


def faixa(pd, centro):
    lg, q = pd.legenda, pd.quadro
    if q.altura > q.largura:
        esq, dir_ = lg.margem_lado, q.largura - lg.margem_lado
    else:
        esq, dir_ = lg.corte_vertical[0] + lg.margem_vertical, lg.corte_vertical[1] - lg.margem_vertical
        if centro < q.largura // 2:
            dir_ = min(dir_, lg.camera_x)
    folga = max(0, (dir_ - esq - lg.largura_max) // 2)
    return esq + folga, dir_ - folga


def margens(pd, centro):
    esq, dir_ = faixa(pd, centro)
    return esq, pd.quadro.largura - dir_


def largura_livre(pd, centro=None):
    esq, dir_ = margens(pd, pd.quadro.largura // 2 if centro is None else int(centro))
    return pd.quadro.largura - esq - dir_
