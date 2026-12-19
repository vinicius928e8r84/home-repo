import argparse
import json
import os
import sys

from scripts.freios import saida_utf8
from scripts.video import pronto_cenas, pronto_faixa, pronto_mapa, pronto_pc, votar_navegador

USO = """Confere se o que a gravação precisa está pronto, sem modelo de IA: o mapa de fala (ponto com ideia, o que aparece e ponte; tela, aponte
e marque com a imagem da tela no disco; em inglês), as cenas iguais em todo lugar, a mesa do bloco no abrir-no-pc.json e a faixa flutuante aberta no Chromium.

A faixa é a página da faixa (pi/kit-faixa2: #rolo, .frase, #onde e o botão #cena-depois) ou qualquer página com [data-faixa-cena="N"] em cada cena (só uma visível por vez),
[data-faixa-frase] em cada frase, [data-faixa-linha] em cada linha da frase e [data-faixa-proxima] no botão que troca a cena; as opções --seletor-* e --botao-cena trocam os seletores CSS.
Aberta no tamanho de abertura, 720x200 (?janela=1), cada frase leva letra de 24 px ou mais, cabe inteira na janela e tem de 2 a 5 palavras por linha (as marcas de ligação e de pronúncia não contam),
e o botão de cena (a tecla --tecla só se a página não tiver o botão) troca a cena. --guardado põe no localStorage o tamanho de letra guardado pelo A+/A-, em JSON: '{"kit-bloco-d-faixa": {"letra": 30}}'.
O Chromium pesado roda assim:
  systemd-run --user --scope -q -p MemoryMax=2G nice -n 19 python -m scripts.video pronto <mapa_fala.json> --faixa <url, pasta ou arquivo>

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
    analisador.add_argument("--faixa", help="URL, pasta ou arquivo da faixa")
    analisador.add_argument("--botao-cena", default=pronto_faixa.BOTAO, help="seletor CSS do botão que troca a cena da faixa")
    analisador.add_argument("--tecla", default=pronto_faixa.TECLA, help="a tecla que avança a cena, se a página não tiver o botão")
    analisador.add_argument("--seletor-cena", default=pronto_faixa.CENA, help="seletor CSS da cena visível da faixa")
    analisador.add_argument("--seletor-frase", default=pronto_faixa.FRASE, help="seletor CSS de cada frase dentro da cena")
    analisador.add_argument("--seletor-numero", default=pronto_faixa.NUMERO, help="seletor CSS do texto com o número da cena, quando a cena não tem data-faixa-cena")
    analisador.add_argument("--guardado", help="JSON com o que o localStorage guarda (o tamanho de letra do A+/A-)")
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


def fontes_de_cenas(argumentos, mapa, telas_da_faixa):
    fontes = {"mapa de fala": pronto_cenas.do_roteiro_ou_mapa(mapa)}
    if argumentos.roteiro:
        fontes["roteiro"] = pronto_cenas.do_roteiro_ou_mapa(pronto_cenas.ler(argumentos.roteiro))
    if argumentos.prosodia:
        fontes["mapa de prosódia"] = pronto_cenas.da_prosodia(mapa, pronto_cenas.ler(argumentos.prosodia))
    if argumentos.treino:
        fontes["treino"] = pronto_cenas.do_treino(pronto_cenas.ler(argumentos.treino))
    if argumentos.mapa_pt:
        fontes["mapa em português"] = pronto_cenas.do_roteiro_ou_mapa(pronto_cenas.ler(argumentos.mapa_pt))
    if telas_da_faixa is not None:
        fontes["faixa"] = pronto_faixa.cenas_da_faixa(telas_da_faixa)
    return fontes


def pagina_da_faixa(origem):
    if os.path.isdir(origem) and os.path.isfile(os.path.join(origem, "faixa.html")):
        return os.path.join(origem, "faixa.html")
    return origem


def ler_faixa(argumentos):
    guardado = json.loads(argumentos.guardado) if argumentos.guardado else None
    opcoes = pronto_faixa.Opcoes(argumentos.seletor_cena, argumentos.seletor_frase, argumentos.seletor_numero, argumentos.botao_cena, argumentos.tecla, guardado)
    with votar_navegador.endereco_da_pagina(pagina_da_faixa(argumentos.faixa)) as endereco:
        return pronto_faixa.medir(endereco, opcoes)


def conferir(argumentos):
    mapa = pronto_cenas.ler(argumentos.mapa)
    pasta = argumentos.imagens or os.path.dirname(os.path.abspath(argumentos.mapa))
    achados = pronto_mapa.conferir(mapa, pasta)
    telas = ler_faixa(argumentos) if argumentos.faixa else None
    if telas is not None:
        achados += pronto_faixa.defeitos(telas)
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
