import argparse
import json
import sys

from scripts.video.ensaio import conferencia, preparar, servidor

USO = "python -m scripts.video ensaio"


def escrever(texto, destino=sys.stdout):
    destino.write(texto + "\n")


def parser_do_preparar():
    parser = argparse.ArgumentParser(prog=f"{USO} preparar", description="sintetiza a voz modelo nos três jeitos, fatia pelo alinhamento e confere os cortes")
    parser.add_argument("mapa_de_fala", help="o mapa_fala.json da parte (cenas, pontos e frases modelo)")
    parser.add_argument("prosodia", help="o roteiro/prosodia.json aprovado")
    parser.add_argument("--pasta", required=True, help="pasta do ensaio; recebe fatias.json e audio/ (fora do git)")
    parser.add_argument("--trechos", default="", help="só estes trechos, separados por vírgula (por exemplo c1-p1,c3-p2)")
    return parser


def ler_json(caminho):
    with open(caminho, encoding="utf-8") as arquivo:
        dados = json.load(arquivo)
    return dados.get("frases") if isinstance(dados, dict) and "frases" in dados else dados


def resumo(resultado):
    linhas = [f"{'aberta' if resultado['conferida'] else 'FECHADA'}: {sum(t['conferida'] for t in resultado['trechos'])} de {len(resultado['trechos'])} trechos conferidos"]
    for par, d in resultado["diferenca_entre_jeitos"].items():
        medidas = ", ".join(f"{k} {v}" for k, v in d.items() if k not in ("distintos", "trechos"))
        linhas.append(f"jeitos {par}: {'distintos' if d['distintos'] else 'NÃO distintos'} ({medidas})")
    for trecho in resultado["trechos"]:
        linhas += [f"  {f}" for f in trecho["falhas"][:5]]
    return "\n".join(linhas)


def comando_preparar(argv):
    args = parser_do_preparar().parse_args(argv)
    from scripts.video.ensaio import sintese

    escolhidos = {t for t in args.trechos.split(",") if t}
    resultado = preparar.preparar((ler_json(args.mapa_de_fala), ler_json(args.prosodia)), args.pasta, sintese.sintetizar, escolhidos)
    escrever(resumo(resultado))
    return 0 if resultado["conferida"] else 1


def comando_conferir(argv):
    parser = argparse.ArgumentParser(prog=f"{USO} conferir", description="confere de novo as fatias de uma pasta de ensaio")
    parser.add_argument("pasta")
    args = parser.parse_args(argv)
    with open(f"{args.pasta}/{preparar.ARQUIVO}", encoding="utf-8") as arquivo:
        falhas = conferencia.conferir(json.load(arquivo), args.pasta)
    escrever("conferida: toda fatia começa e termina num corte conferido" if not falhas else "\n".join(falhas[:40]))
    return 1 if falhas else 0


def main(argv):
    comandos = {"preparar": comando_preparar, "servir": servidor.main, "conferir": comando_conferir}
    if not argv or argv[0] not in comandos:
        escrever(f"uso: {USO} {{{'|'.join(comandos)}}} ...", sys.stderr)
        return 2
    return comandos[argv[0]](argv[1:])
