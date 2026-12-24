import argparse
import functools
import os
import sys
import tempfile

from scripts.video import portao, votar_cego, votar_navegador, votar_regras, votar_roteiro
from scripts.video.votar_mutantes import DEFEITOS, FIXTURES, GABARITO_DO_CEGO, MAPA_DO_ROTEIRO, PASTA, mutante

USO = "python -m scripts.video.votar"


def escrever(texto, destino=None):
    (destino or sys.stdout).write(texto + "\n")


def percorrer(alvo, roteiro=False, mapa=None, gabarito=None):
    do_cego, avisos = votar_cego.conferir(alvo, gabarito)
    itens = votar_regras.ler_itens(alvo.itens_bruto())[0] if gabarito else []
    resultado = votar_regras.percorrer(alvo)
    if gabarito:
        do_cego += votar_cego.faltas_das_versoes(gabarito, itens, alvo.telas, resultado["votos"])
    resultado["problemas"] = resultado["problemas"] + votar_roteiro.faltas(alvo, roteiro, mapa) + do_cego
    resultado["avisos"] = avisos
    return resultado


def verificar(origem, **opcoes):
    funcao = functools.partial(percorrer, **opcoes)
    with votar_navegador.endereco_da_pagina(origem) as url:
        resultado = votar_navegador.com_pagina(url, funcao, not votar_navegador.escrita_permitida(origem))
    resultado["problemas"] += votar_cego.faltas_da_pasta(origem, opcoes.get("gabarito"))
    return resultado


def relatorio(origem, resultado):
    linhas = [f"votar: {origem}", f"  itens no contrato: {resultado['itens']}; votos dados: {resultado['votos']}"]
    if resultado["escritas_barradas"]:
        linhas.append(f"  {len(resultado['escritas_barradas'])} envio(s) ao servidor barrados (a trava nunca grava voto de verdade)")
    linhas += [f"  aviso: {aviso}" for aviso in resultado.get("avisos", [])]
    for problema in resultado["problemas"]:
        linhas.append(f"  reprovado: {problema}")
    if resultado["problemas"] and resultado["escritas_barradas"]:
        linhas.append("  dica: se o resumo depende da resposta do servidor, rode a trava numa cópia local da página (http://127.0.0.1:<porta>/...), onde o envio passa")
    linhas.append("reprovado" if resultado["problemas"] else "aprovado: votou até o fim e o resumo lista todos os itens")
    return "\n".join(linhas)


def comando_verificar(origens, opcoes=None):
    saida = 0
    for origem in origens:
        try:
            resultado = verificar(origem, **(opcoes or {}))
        except (FileNotFoundError, votar_navegador.AmbienteSemNavegador) as erro:
            escrever(f"votar: {erro}", sys.stderr)
            return 2
        escrever(relatorio(origem, resultado))
        saida = max(saida, 1 if resultado["problemas"] else 0)
    return saida


def casos_do_autoteste(pasta):
    for nome, texto in FIXTURES.items():
        yield f"{nome} (página boa)", os.path.join(pasta, f"{nome}.html"), texto, True
        for indice, (rotulo, trocas) in enumerate(DEFEITOS[nome].items()):
            yield f"{nome} ({rotulo})", os.path.join(pasta, f"{nome}-mutante{indice}.html"), mutante(texto, trocas), False


def opcoes_do_caso(descricao):
    if descricao.startswith("cego "):
        return {"gabarito": GABARITO_DO_CEGO}
    return {"roteiro": True, "mapa": portao.selo_do_mapa(MAPA_DO_ROTEIRO)} if descricao.startswith("roteiro ") else {}


def comando_autoteste():
    erros = 0
    with tempfile.TemporaryDirectory() as pasta:
        for descricao, arquivo, texto, deve_passar in casos_do_autoteste(pasta):
            with open(arquivo, "w", encoding="utf-8") as saida:
                saida.write(texto)
            resultado = verificar(arquivo, **opcoes_do_caso(descricao))
            passou = not resultado["problemas"]
            certo = passou == deve_passar
            erros += 0 if certo else 1
            escrever(f"{'ok ' if certo else 'ERRO'} {descricao}: {'passou' if passou else 'reprovou'}; esperado: {'passar' if deve_passar else 'reprovar'}")
    escrever("autoteste: tudo certo" if not erros else f"autoteste: {erros} caso(s) errado(s)")
    return 1 if erros else 0


def opcoes_da_pagina(args):
    cego = {"gabarito": args.gabarito} if args.gabarito else {}
    if not (args.roteiro or args.mapa):
        return cego
    return {**cego, "roteiro": True, "mapa": portao.selo_do_mapa(args.mapa) if args.mapa else None}


def construir_parser():
    parser = argparse.ArgumentParser(prog=USO, description="Vota até o fim numa página de voto do dono e exige o resumo (docs/pagina-de-voto.md)")
    parser.add_argument("origens", nargs="*", help="URL, pasta (com index.html) ou arquivo .html da página de voto")
    parser.add_argument("--roteiro", action="store_true", help="a página é de roteiro: exige o resultado do voz com 0 acusações (as que têm data-pagina=\"roteiro\" já são tratadas assim)")
    parser.add_argument("--mapa", help="mapa_fala.json da página de roteiro: o votar roda o voz nele (exige 0 acusações) e o sha256 do selo precisa ser o dele; sem ele, página de roteiro reprova")
    parser.add_argument("--gabarito", help="gabarito do teste cego, {\"item\": {\"A\": \"nome\"}}: quem está nele tem de ser quem a página declara em data-voto-concorrentes")
    parser.add_argument("--autoteste", action="store_true", help=f"prova a trava no Chromium com as páginas de {PASTA}: a boa passa e o defeito de 16/12 reprova")
    return parser


def main(argv):
    os.nice(19)
    args = construir_parser().parse_args(argv)
    if not args.autoteste and not args.origens:
        escrever(f"votar: diga a página ({USO} <url|pasta>) ou use --autoteste", sys.stderr)
        return 2
    try:
        return comando_autoteste() if args.autoteste else comando_verificar(args.origens, opcoes_da_pagina(args))
    except (votar_navegador.AmbienteSemNavegador, FileNotFoundError) as erro:
        escrever(f"votar: {erro}", sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
