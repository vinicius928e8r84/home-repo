import os
from pathlib import Path

from scripts.video.montar.base import ErroDeMontagem

AO_LADO_DA_SAIDA = ("-lista-de-cortes.md", ".tmp.mp4", "-amostra.tmp.mp4")


def _na_sobra_de_um_render(pasta, caminho):
    return any(p.suffix == ".tmp" for p in caminho.relative_to(pasta).parents)


def _com_os_links_de_dentro(pasta):
    return [pasta, *sorted(c for c in pasta.rglob("*") if c.is_symlink() and not _na_sobra_de_um_render(pasta, c))]


def onde_grava(P, comando):
    pastas = [P.trab, P.trab.parent / P.saida.stem, P.raiz / "folhas" / P.nome]
    if comando == "preparar":
        from scripts.video.montar.preparar import _todas_as_fontes
        pastas += [f.pasta for f in _todas_as_fontes(P).values()]
    ao_lado = [P.saida.with_name(P.saida.stem + fim) for fim in AO_LADO_DA_SAIDA]
    return [P.saida, *ao_lado, *(c for pasta in pastas for c in _com_os_links_de_dentro(pasta))]


def _sai_por_link(raiz, caminho):
    if not caminho.is_relative_to(raiz):
        return False
    onde, saiu = raiz, False
    for parte in caminho.relative_to(raiz).parts:
        dentro = onde.is_relative_to(raiz)
        onde = Path(os.path.realpath(onde / parte))
        saiu = saiu or (dentro and parte != ".." and not onde.is_relative_to(raiz))
    return saiu and not onde.is_relative_to(raiz)


def conferir(P, comando):
    fora = [c for c in dict.fromkeys(onde_grava(P, comando)) if _sai_por_link(P.raiz, c)]
    if fora:
        raise ErroDeMontagem(f"parei antes de gravar: um link leva para fora da pasta de trabalho {P.raiz}, e o montar gravaria la:\n  "
                             + "\n  ".join(f"{c.relative_to(P.raiz)} -> {os.path.realpath(c)}" for c in fora)
                             + "\ntroque o link por uma pasta de verdade ou por uma copia")
