import argparse
import os
import sys

from scripts.freios import saida_utf8
from scripts.video import pronto_cenas, pronto_cola, pronto_mapa, pronto_pc, votar_navegador

USO = """Confere se o que a gravação precisa está pronto, sem modelo de IA: o mapa de fala (ponto com ideia, o que aparece e ponte; tela, aponte
e marque com a imagem da tela no disco; em inglês), as cenas iguais em todo lugar, a mesa do bloco no abrir-no-pc.json e a cola aberta no Chromium.

A cola (ou faixa) é uma página com [data-cola-cena="N"] em cada cena (só uma visível por vez) e [data-cola-frase] em cada frase; --seletor-cena e --seletor-frase trocam os seletores CSS. Aberta a 1920x1080, cada
frase leva até 2 linhas e letra de 40 px ou mais, e a tecla de avançar (--tecla, padrão ArrowRight) troca a cena. O Chromium pesado roda assim:
  systemd-run --user --scope -q -p MemoryMax=2G nice -n 19 python -m scripts.video pronto <mapa_fala.json> --cola <url ou pasta>

As cenas que devem estar em tudo vêm de --cenas (9-12) ou de --bloco (D, as cenas do bloco no mapa); sem nenhum dos dois, são as do mapa.
Sai com 0 sem nenhuma acusação e com 1 quando há alguma."""


def montar_parser():
    analisador = argparse.ArgumentParser(prog="pronto", description=USO, formatter_class=argparse.RawDescriptionHelpFormatter)
    analisador.add_argument("mapa", help="mapa_fala.json da parte")
    analisador.add_argument("--imagens", help="pasta com img.json e img/ (padrão: a pasta do mapa)")
    analisador.add_argument("--roteiro", help="roteiro da parte (roteiro/parte-N.json, com cenas e falas)")
    analisador.add_argument("--prosodia", help="mapa de prosódia (roteiro/prosodia.json)")
    analisador.add_argument("--treino", help="dados.json do treino")
    analisador.add_argument("--mapa-pt", help="a versão em português do mapa de fala, que precisa ter as mesmas cenas")
    analisador.add_argument("--abrir-no-pc", help="abrir-no-pc.json")
    analisador.add_argument("--cola", help="URL, pasta ou arquivo da cola")
    analisador.add_argument("--tecla", default=pronto_cola.TECLA, help="a tecla que avança a cena da cola")
    analisador.add_argument("--seletor-cena", default=pronto_cola.CENA, help="seletor CSS da cena visível da cola")
    analisador.add_argument("--seletor-frase", default=pronto_cola.FRASE, help="seletor CSS de cada frase dentro da cena")
    grupo = analisador.add_mutually_exclusive_group()
    grupo.add_argument("--cenas", help="cenas da gravação, por exemplo 9-12")
    grupo.add_argument("--bloco", help="letra do bloco de gravação no mapa de fala, por exemplo D")
    return analisador


def esperadas(argumentos, mapa):
    if argumentos.cenas:
        return pronto_cenas.intervalo(argumentos.cenas)
    if argumentos.bloco:
        return {c["cena"] for c in mapa if c.get("bloco") == argumentos.bloco and c.get("cena")}
    return pronto_cenas.do_roteiro_ou_mapa(mapa)


def fontes_de_cenas(argumentos, mapa, telas_da_cola):
    fontes = {"mapa de fala": pronto_cenas.do_roteiro_ou_mapa(mapa)}
    if argumentos.roteiro:
        fontes["roteiro"] = pronto_cenas.do_roteiro_ou_mapa(pronto_cenas.ler(argumentos.roteiro))
    if argumentos.prosodia:
        fontes["mapa de prosódia"] = pronto_cenas.da_prosodia(mapa, pronto_cenas.ler(argumentos.prosodia))
    if argumentos.treino:
        fontes["treino"] = pronto_cenas.do_treino(pronto_cenas.ler(argumentos.treino))
    if argumentos.mapa_pt:
        fontes["mapa em português"] = pronto_cenas.do_roteiro_ou_mapa(pronto_cenas.ler(argumentos.mapa_pt))
    if telas_da_cola is not None:
        fontes["cola"] = pronto_cola.cenas_da_cola(telas_da_cola)
    return fontes


def ler_cola(argumentos):
    with votar_navegador.endereco_da_pagina(argumentos.cola) as endereco:
        return pronto_cola.medir(endereco, argumentos.tecla, (argumentos.seletor_cena, argumentos.seletor_frase))


def conferir(argumentos):
    mapa = pronto_cenas.ler(argumentos.mapa)
    pasta = argumentos.imagens or os.path.dirname(os.path.abspath(argumentos.mapa))
    achados = pronto_mapa.conferir(mapa, pasta)
    telas = ler_cola(argumentos) if argumentos.cola else None
    if telas is not None:
        achados += pronto_cola.defeitos(telas, argumentos.tecla)
    fontes = fontes_de_cenas(argumentos, mapa, telas)
    achados += pronto_cenas.conferir(esperadas(argumentos, mapa), fontes, iguais=("mapa em português",))
    if argumentos.abrir_no_pc:
        achados += pronto_pc.conferir(pronto_pc.ler(argumentos.abrir_no_pc), mapa)
    return achados, fontes


def relatorio(achados, fontes):
    cenas = "; ".join(f"{nome}: {sorted(cenas)}" for nome, cenas in fontes.items())
    por_regra = {}
    for achado in achados:
        por_regra.setdefault(achado.regra, []).append(achado)
    linhas = [f"cenas por fonte: {cenas}", f"ACUSAÇÕES: {len(achados)}"]
    for regra, lista in sorted(por_regra.items()):
        linhas += [f"{regra}: {len(lista)}"] + [f"  {a.onde}: {a.detalhe}" for a in lista]
    return linhas


def main(argv=None):
    saida_utf8.configurar()
    argumentos = montar_parser().parse_args(argv)
    ausentes = [a for a in (argumentos.mapa, argumentos.roteiro, argumentos.prosodia, argumentos.treino, argumentos.mapa_pt, argumentos.abrir_no_pc) if a and not os.path.isfile(a)]
    if ausentes:
        print(f"o arquivo {ausentes[0]} não existe", file=sys.stderr)
        return 2
    try:
        achados, fontes = conferir(argumentos)
    except (votar_navegador.AmbienteSemNavegador, FileNotFoundError, ValueError) as erro:
        print(f"pronto: {erro}", file=sys.stderr)
        return 2
    print("\n".join(relatorio(achados, fontes)))
    return 1 if achados else 0


if __name__ == "__main__":
    sys.exit(main())
