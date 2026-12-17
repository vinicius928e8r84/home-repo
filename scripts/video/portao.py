import argparse
import html
import json
import os
import sys
from collections import Counter

from scripts.video import voz, voz_congelar, votar_roteiro

USO = "python -m scripts.video.portao"
SELO = votar_roteiro.SELO


def conferir_mapa(caminho, caminho_prosodia=None, meta=None, completa=False):
    prosodia_em = caminho_prosodia or os.path.join(os.path.dirname(os.path.abspath(caminho)), voz.PROSODIA_PADRAO)
    prosodia = voz.ler_prosodia(prosodia_em, bool(caminho_prosodia))
    resultado = voz.conferir(voz._ler(caminho), None, prosodia, meta, completa=completa)
    resultado.achados.extend(voz_congelar.conferir(prosodia_em, prosodia))
    return resultado


def selo_do_mapa(caminho, caminho_prosodia=None, meta=None, completa=False):
    return selo_do_resultado(caminho, conferir_mapa(caminho, caminho_prosodia, meta, completa))


def selo_do_resultado(caminho, resultado):
    return {
        "acusacoes": len(resultado.achados),
        "por_regra": dict(sorted(Counter(a.regra for a in resultado.achados).items())),
        "frases": resultado.n_frases,
        "mapa": os.path.basename(caminho),
        "sha256": votar_roteiro.sha256_do_arquivo(caminho),
    }


def trecho_da_pagina(selo):
    texto = f"voz: {selo['acusacoes']} acusações · {selo['frases']} frases · mapa {selo['mapa']} · sha256 {selo['sha256'][:12]}"
    return (
        f'<p {SELO} {votar_roteiro.ACUSACOES}="{selo["acusacoes"]}" {votar_roteiro.SHA}="{selo["sha256"]}">'
        f"{html.escape(texto)}</p>"
    )


def relatorio(selo):
    linhas = [f"portao: {selo['frases']} frases em {selo['mapa']}, {selo['acusacoes']} acusações do voz"]
    linhas += [f"  {regra}: {n}" for regra, n in selo["por_regra"].items()]
    linhas.append(f"  sha256 do mapa: {selo['sha256']}")
    if selo["acusacoes"]:
        linhas.append("reprovado: o roteiro não vai ao dono; conserte o mapa e rode de novo")
    else:
        linhas += ["aprovado: o roteiro pode ir ao dono; cole este trecho na página:", trecho_da_pagina(selo)]
    return "\n".join(linhas)


def construir_parser():
    parser = argparse.ArgumentParser(prog=USO, description="Portão do roteiro: roda o voz e dá o selo (0 acusações e o sha256 do mapa) que o votar exige na página")
    parser.add_argument("mapa", help="mapa_fala.json da parte")
    parser.add_argument("--prosodia", help="mapa de prosódia (padrão: prosodia.json ao lado do mapa)")
    parser.add_argument("--meta", nargs=2, type=float, metavar=("MIN", "MAX"), help="meta de duração da parte, em minutos")
    parser.add_argument("--prosodia-completa", action="store_true", help="exige também palavra forte, blocos, entonação e intenção (desligado por padrão: só a fala corrida é pedida)")
    parser.add_argument("--saida", help="grava o selo neste arquivo JSON")
    return parser


def main(argv):
    args = construir_parser().parse_args(argv)
    if not os.path.isfile(args.mapa):
        sys.stderr.write(f"portao: o arquivo {args.mapa} não existe\n")
        return 2
    selo = selo_do_mapa(args.mapa, args.prosodia, args.meta, args.prosodia_completa)
    if args.saida:
        with open(args.saida, "w", encoding="utf-8") as arquivo:
            arquivo.write(json.dumps(selo, ensure_ascii=False, indent=1) + "\n")
    sys.stdout.write(relatorio(selo) + "\n")
    return 1 if selo["acusacoes"] else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
