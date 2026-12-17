import argparse
import json
import os
import sys

from scripts.video import portao, rascunho_notas, rascunho_plano, registro, rodadas

USO = "python -m scripts.video.rascunho"
EXEMPLOS_POR_REGRA = 2
MAPA = "mapa_fala.json"
RELATORIO = "rascunho.md"
SELO = "selo.json"


def montar_mapa(cenas, por_cena):
    mapa = []
    for cena, frases in zip(cenas, por_cena):
        ponto = {"titulo": cena["nome"], "ideia": "", "modelo": frases, "ponte": cena["ponte"], "en": {"say": []}}
        mapa.append({"cena": cena["cena"], "titulo": cena["nome"], "tela": cena["tela"], "situacao": "", "pontos": [ponto] if frases else []})
    return mapa


def cenas_sem_fala_dele(cenas, por_cena):
    return [c["cena"] for c, frases in zip(cenas, por_cena) if not frases]


def exemplos(resultado):
    por_regra = {}
    for achado in resultado.achados:
        por_regra.setdefault(achado.regra, []).append(achado)
    return {regra: lista[:EXEMPLOS_POR_REGRA] for regra, lista in sorted(por_regra.items())}


def texto_do_relatorio(cenas, por_cena, checagem, rodada):
    selo, resultado = checagem
    linhas = [f"# Script draft, round {rodada} of {rodadas.LIMITE}", "", "Built from your own words, scene by scene. No AI wrote a sentence here.", ""]
    linhas += ["| Scene | Name | Sentences of yours |", "|---|---|---|"]
    linhas += [f"| {c['cena']} | {c['nome']} | {len(f)} |" for c, f in zip(cenas, por_cena)]
    vazias = cenas_sem_fala_dele(cenas, por_cena)
    if vazias:
        linhas += ["", f"Scenes with nothing of yours yet: {', '.join(str(n) for n in vazias)}. Say them out loud and the next draft fills them."]
    linhas += ["", f"## Checks before you see it: {selo['acusacoes']} accusations", ""]
    for regra, lista in exemplos(resultado).items():
        linhas.append(f"- **{regra}**: {selo['por_regra'][regra]}")
        linhas += [f"  - {a.onde}: {a.detalhe}" for a in lista]
    linhas += ["", f"Map sha256: `{selo['sha256']}`", ""]
    linhas.append("The draft goes to you only when the accusations are 0." if selo["acusacoes"] else "0 accusations: the draft can go to you.")
    return "\n".join(linhas) + "\n"


def rodada_da_parte(pasta):
    if not pasta:
        return 1, None
    feitas = rodadas.rodadas_da_parte(rodadas.linhas_do_arquivo(os.path.join(pasta, rodadas.ARQUIVO)), *registro.serie_e_parte(pasta))
    if len(feitas) >= rodadas.LIMITE:
        return None, f"a parte já tem {len(feitas)} rodadas de roteiro (o limite é {rodadas.LIMITE}): faça a retro da rodada antes de um rascunho novo"
    return len(feitas) + 1, None


def escrever(pasta, nome, texto):
    with open(os.path.join(pasta, nome), "w", encoding="utf-8") as arquivo:
        arquivo.write(texto)


def gerar(notas, plano, saida, opcoes):
    rodada, recusa = rodada_da_parte(opcoes.get("parte"))
    if recusa:
        raise rascunho_notas.ErroDeNotas(recusa)
    cenas = rascunho_plano.ler_plano(plano)
    frases = rascunho_notas.frases_das_notas(rascunho_notas.ler_texto(notas, opcoes.get("faixa", 0), opcoes.get("threads", 2)))
    por_cena = rascunho_plano.distribuir(frases, cenas)
    os.makedirs(saida, exist_ok=True)
    caminho = os.path.join(saida, MAPA)
    escrever(saida, MAPA, json.dumps(montar_mapa(cenas, por_cena), ensure_ascii=False, indent=1) + "\n")
    resultado = portao.conferir_mapa(caminho)
    selo = portao.selo_do_resultado(caminho, resultado)
    escrever(saida, SELO, json.dumps(selo, ensure_ascii=False, indent=1) + "\n")
    escrever(saida, RELATORIO, texto_do_relatorio(cenas, por_cena, (selo, resultado), rodada))
    return selo, len(frases), cenas_sem_fala_dele(cenas, por_cena)


def construir_parser():
    parser = argparse.ArgumentParser(prog=USO, description="Rascunho do roteiro a partir do que o dono falou (áudio ou notas) e do plano de cenas, com o relatório das travas")
    parser.add_argument("notas", help="o que ele disse: áudio (.wav .m4a .mp3 .mp4), transcrição (.txt, .md, .json)")
    parser.add_argument("plano", help="plano de cenas: roteiro/parte-N.json ou um mapa_fala.json")
    parser.add_argument("--saida", required=True, help="pasta que recebe mapa_fala.json, selo.json e rascunho.md")
    parser.add_argument("--parte", help="pasta da parte (video-dados/<serie>/parte-<n>): recusa o rascunho depois de duas rodadas")
    parser.add_argument("--faixa", type=int, default=0, help="faixa de áudio da voz (padrão 0; a do sf-v3 é 1)")
    parser.add_argument("--threads", type=int, default=2, help="threads do faster-whisper (no máximo 2)")
    return parser


def main(argv):
    args = construir_parser().parse_args(argv)
    try:
        selo, n_frases, vazias = gerar(args.notas, args.plano, args.saida, {"parte": args.parte, "faixa": args.faixa, "threads": min(args.threads, 2)})
    except (rascunho_notas.ErroDeNotas, rascunho_plano.ErroDePlano, OSError, ValueError) as erro:
        sys.stderr.write(f"rascunho: {erro}\n")
        return 2
    sys.stdout.write(f"rascunho: {n_frases} frases dele; {len(vazias)} cena(s) sem fala dele ({args.saida})\n")
    sys.stdout.write(portao.relatorio(selo) + "\n")
    return 1 if selo["acusacoes"] else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
