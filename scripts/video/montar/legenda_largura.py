import struct
from functools import lru_cache
from pathlib import Path

from PIL import ImageFont

from scripts.video.montar.base import ErroDeMontagem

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


def margens(pd, centro):
    meio = pd.quadro.largura // 2
    esq, dir_ = (0, pd.quadro.largura - 2 * centro) if centro <= meio else (2 * centro - pd.quadro.largura, 0)
    sobra = max(0, (pd.quadro.largura - esq - dir_ - 2 * pd.legenda.margem_lado - pd.legenda.largura_max) // 2)
    return esq + pd.legenda.margem_lado + sobra, dir_ + pd.legenda.margem_lado + sobra


def largura_livre(pd, centro=None):
    esq, dir_ = margens(pd, pd.quadro.largura // 2 if centro is None else int(centro))
    return pd.quadro.largura - esq - dir_


def conferir_estilo(pd):
    lg = pd.legenda
    erros = [f"{nome} {valor} passa de {teto}" for nome, valor, teto in (("tamanho", lg.tamanho, lg.tamanho_maximo), ("largura_max", lg.largura_max, lg.largura_maxima), ("piso", lg.piso, lg.piso_maximo)) if valor > teto + 1e-9]
    if erros:
        raise ErroDeMontagem("legenda fora do estilo do dono (uma linha segura para o corte vertical 9:16, piso 0,40 s, decisao do chief de 18/12): " + "; ".join(erros) + ". Conserto: volte legenda.tamanho, legenda.largura_max e legenda.piso para o padrao")
