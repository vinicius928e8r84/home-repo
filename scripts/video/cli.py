import argparse
import json
import os
import sys

from scripts import pessoal
from scripts.video import (
    candidatas,
    candidatas_entrada,
    cobertura,
    comentarios,
    decisao,
    folhas,
    folhas_imagem,
    inventario,
    log_etapas,
    medir,
    mudou,
    portao,
    pronto,
    prosodia_texto,
    rascunho,
    registro,
    rodadas,
    roteiro_trava,
    sessoes_uso,
    voz,
    voz_congelar,
)
from scripts.video.conferir import uso as conferir_uso
from scripts.aprender import atualizada as voz_atualizada
from scripts.video.escrita import comparar as comparar_revisores
from scripts.video.escrita import uso as escrita_uso
from scripts.video.juntar import comando as juntar
from scripts.video.montar.uso import COMANDOS as COMANDOS_DE_MONTAR
from scripts.video.montar.uso import USO as USO_DE_MONTAR
from scripts.video.observa import uso as observar_uso
from scripts.video.publicar import uso as publicar_uso
from scripts.video.revisar import entrega as entrega_uso
from scripts.video.revisar import neon as neon_uso
from scripts.video.revisar import uso as revisar_uso
from scripts.video.revisar_roteiro import mudou as roteiro_mudou
from scripts.video.revisar_roteiro import uso as revisar_roteiro_uso
from scripts.video.tela import nome as nome_na_tela

USO = "python -m scripts.video"
DO_LACO = {"mudou": mudou, "comentarios": comentarios, "decisao": decisao, "entregar": entrega_uso, "escrita": escrita_uso, "comparar-revisores": comparar_revisores, "juntar": juntar, "neon": neon_uso, "nome-na-tela": nome_na_tela, "portao": portao, "publicar": publicar_uso, "rascunho": rascunho, "revisar": revisar_uso, "revisar-roteiro": revisar_roteiro_uso, "rodadas": rodadas, "voz-hoje": voz_atualizada, "roteiro-mudou": roteiro_mudou}
AJUDA_DO_LACO = {
    "mudou": "janelas de vídeo e áudio que mudaram de A.mp4 para B.mp4, no tempo de B (mudou --help)",
    "decisao": "o que o garimpo não sabe vai para o dono: confere as perguntas abertas, reaproveita decisão antiga e dá o placar (decisao <pasta>)",
    "comentarios": "comentário do dono numa página de roteiro vira regra candidata (comentarios --help)",
    "portao": "roda o voz no mapa e dá o selo que o votar exige na página de roteiro (portao --help)",
    "escrita": escrita_uso.AJUDA + " (escrita --help)",
    "voz-hoje": "a voz do dono foi atualizada hoje? Mostra a data da última vez e sai com 1 se não for de hoje",
    "comparar-revisores": comparar_revisores.AJUDA + " (comparar-revisores --help)",
    "publicar": publicar_uso.AJUDA + " (publicar --help)",
    "rascunho": "rascunho do roteiro a partir da fala do dono e do plano de cenas, com o relatório das travas (rascunho --help)",
    "rodadas": "rodadas e minutos de leitura do roteiro por parte (rodadas --help)",
    "entregar": "confere que a versão nova tem a página revisar certa antes de ir ao dono (entregar --help)",
    "juntar": "junta partes já montadas num vídeo só: música contínua, legendas e lista de cortes do vídeo inteiro (juntar --help)",
    "neon": "revisão do Neon (agy): o vídeo inteiro, ou só os trechos mudados ±2 s (neon --help)",
    "nome-na-tela": "lê a tela de uma gravação uma vez e diz onde aparece um nome da lista local (nome-na-tela --help)",
    "revisar": "página de revisão do vídeo no Lavish: notas no segundo, no quadro e na fala exatos (revisar --help)",
    "roteiro-mudou": "página da versão nova do roteiro que abre no que mudou por causa das notas do dono (roteiro-mudou --help)",
    "revisar-roteiro": "página de revisão do roteiro no Lavish: nota em qualquer trecho, cena aprovada e o que mudou (revisar-roteiro --help)",
}


def construir_parser():
    parser = argparse.ArgumentParser(prog=USO, description="Ferramenta do processo de vídeo (docs/video/processo.md)")
    comandos = parser.add_subparsers(dest="comando", required=True)
    reg = comandos.add_parser("registrar", help="grava uma linha no registro.jsonl da parte, depois de validá-la")
    reg.add_argument("parte", help="pasta da parte: video-dados/<serie>/parte-<n>")
    reg.add_argument("--etapa", required=True)
    reg.add_argument("--tipo", required=True)
    reg.add_argument("--quem", required=True)
    reg.add_argument("--json", default="{}", help="os outros campos da linha, em JSON; '-' lê da entrada padrão")
    reg.add_argument("--serie", help="quando a pasta não se chama parte-<n> dentro da série")
    reg.add_argument("--parte-n", type=int, help="o número da parte, quando a pasta não se chama parte-<n>")
    inv = comandos.add_parser("inventario", help="lista os originais sf-v3 (1920x1080) de uma pasta de gravação, com duração, resolução e sha256")
    inv.add_argument("pasta", help="pasta da gravação: uma subpasta por sessão")
    inv.add_argument("--saida", help="grava o inventário neste arquivo (originais.json da parte)")
    inv.add_argument("--cena", type=int, help="confere se cada frase do kit desta cena tem peça na tabela de --pecas")
    inv.add_argument("--pecas", help="tabela de peças (pecas.json) da cena")
    inv.add_argument("--copia", help="pasta onde está a cópia; confere tamanho e sha256 de cada arquivo")
    mon = comandos.add_parser("montar", help="monta uma parte do vídeo a partir da lista de cortes", description=USO_DE_MONTAR,
                              formatter_class=argparse.RawDescriptionHelpFormatter)
    mon.add_argument("parte", help="lista de cortes da parte (JSON), por exemplo partes/parte-1.json")
    mon.add_argument("etapa", nargs="?", choices=COMANDOS_DE_MONTAR, metavar="comando")
    mon.add_argument("extras", nargs="*", help="amostra: A B (segundos da saída); folha: [arquivo] [passo]")
    mon.add_argument("--raiz", default=".", help="pasta de trabalho com partes/, trabalho/ e folhas/ (padrão: a atual)")
    mon.add_argument("--padrao", default=None, help="JSON com valores que trocam os do padrao.json (só as chaves a trocar)")
    mon.add_argument("--quantos", action="store_true", help="com o comando video: diz quantos clipes seriam refeitos e não renderiza nada")
    mon.add_argument("--rascunho", action="store_true", help="prévia leve para revisão: 720p, x264 veryfast crf20, em <parte>-rascunho.mp4; o final de entrega continua 1080p slow crf14")
    mon.add_argument("--sem-pre-voo", metavar="MOTIVO", default=None, help="pula o pré-voo (checagens da lista antes de video/tudo); o motivo vai para trabalho/<parte>/pre-voo.log")
    mon.add_argument("--o-que-muda", action="store_true", help="sem comando: lista os clipes e blocos que seriam refeitos e por qual campo da chave; só lê, não renderiza")
    mon.add_argument("--seguir", action="store_true", help="monta mesmo com violação das regras do dono")
    mon.add_argument("--depois-conferir", dest="depois_conferir", action="store_true", default=True, help="com tudo: ao gravar o mp4 final, dispara sozinho o conferir (do repo principal) e o Neon, e avisa o chief (padrão)")
    mon.add_argument("--sem-depois-conferir", dest="depois_conferir", action="store_false", help="com tudo: não dispara o conferir e o Neon depois do render")
    med = comandos.add_parser("medir", help="mede a fala de um trecho (ppm, recomeços, pausas, ênfase, gramática)")
    med.add_argument("arquivos", nargs="+", help="gravação(ões); com várias, as medidas somam os tempos de fala")
    med.add_argument("--faixa", type=int, default=1, help="faixa de áudio da voz (padrão 1: 0:a:1 do sf-v3)")
    med.add_argument("--inicio", type=float, default=0.0, help="início do trecho, em segundos")
    med.add_argument("--fim", type=float, help="fim do trecho, em segundos")
    med.add_argument("--fortes", default="", help="palavras que devem sair fortes, separadas por vírgula")
    med.add_argument("--roteiro", help="arquivo de texto com as frases que ele devia dizer; dá as trocas (palavra do roteiro x palavra dita)")
    med.add_argument("--termos", default="", help="termos difíceis da parte, separados por vírgula (precisam estar no --roteiro)")
    med.add_argument("--prosodia", help="roteiro/prosodia.json, o mapa de prosódia aprovado; dá a cor de cada frase")
    med.add_argument("--threads", type=int, default=medir.transcricao.THREADS, help="threads do faster-whisper")
    med.add_argument("--saida", help="grava o resultado completo (com as palavras) neste arquivo JSON")
    cand = comandos.add_parser("candidatas", help="acha todas as tentativas de cada frase do roteiro na transcrição de uma gravação")
    cand.add_argument("roteiro", help="o mapa_fala.json da parte, ou o roteiro com cenas, falas e texto")
    cand.add_argument("palavras", help="a transcrição por palavra: a lista {s, e, w, p} ou o resultado de medir --saida")
    cand.add_argument("--soltas", help="roteiro/aprovado.json: as falas de soltas entram na lista, e candidatas acha as tentativas delas como as das frases do roteiro")
    cand.add_argument("--arquivo", help="nome do original de onde vêm as palavras, para o registro")
    cand.add_argument("--saida", help="grava o resultado neste arquivo JSON (candidatas.json da parte)")
    sessoes_uso.adicionar_trava(cand)
    fol = comandos.add_parser("folhas", help="uma folha de comparação por frase, com quadros e medidas de cada tentativa")
    fol.add_argument("candidatas", help="o candidatas.json (o de candidatas ou o antigo da parte 1)")
    fol.add_argument("palavras", help="a mesma transcrição por palavra que deu as tentativas")
    fol.add_argument("--video", required=True, help="a cópia leve (480p) da gravação, de onde saem os quadros")
    fol.add_argument("--pasta", required=True, help="pasta das folhas; recebe cNN-f01.jpg e folhas.json")
    fol.add_argument("--parte", help="pasta da parte: grava uma linha candidata de cada tentativa no registro")
    sessoes_uso.adicionar(comandos)
    conferir_uso.adicionar(comandos)
    observar_uso.adicionar(comandos)
    comandos.add_parser("voz", help="confere o roteiro e o mapa de fala da parte (voz --help)", add_help=False)
    for nome, ajuda in AJUDA_DO_LACO.items():
        comandos.add_parser(nome, help=ajuda, add_help=False)
    comandos.add_parser("pronto", help="confere o mapa de fala, as cenas, o abrir-no-pc e a faixa antes de gravar (pronto --help)", add_help=False)
    comandos.add_parser("gravar", help="confere a gravação: checar-antes (OBS e teste de 10 s) e checar-tomada (a checagem de 30 s) (gravar --help)", add_help=False)
    comandos.add_parser("roteiro", help="confere termo explicado antes, explicação repetida e partes no roteiro (roteiro --help)", add_help=False)
    return parser


def escrever(texto, destino):
    destino.write(texto + "\n")


def comando_registrar(args):
    try:
        bruto = sys.stdin.read() if args.json == "-" else args.json
        dados = json.loads(bruto)
    except json.JSONDecodeError as erro:
        escrever(f"--json não é JSON: {erro}", sys.stderr)
        return 2
    identidade = {"etapa": args.etapa, "tipo": args.tipo, "quem": args.quem}
    linha = registro.montar(args.parte, identidade, dados if isinstance(dados, dict) else {})
    if args.serie:
        linha["serie"] = args.serie
    if args.parte_n:
        linha["parte"] = args.parte_n
    erros = registro.anexar(args.parte, linha) if isinstance(dados, dict) else ["--json precisa ser um objeto"]
    for erro in erros:
        escrever(f"registro reprovado: {erro}", sys.stderr)
    if not erros:
        escrever(json.dumps(linha, ensure_ascii=False), sys.stdout)
    return 1 if erros else 0


def comando_inventario(args):
    if not os.path.isdir(args.pasta):
        escrever(f"a pasta {args.pasta} não existe", sys.stderr)
        return 2
    resultado = inventario.inventariar(args.pasta, args.copia)
    if args.saida:
        inventario.escrever(resultado, args.saida)
    escrever(inventario.resumo(resultado), sys.stdout)
    sem_peca = cobertura.sem_peca_na_tabela(args.cena, args.pecas) if args.pecas and args.cena else []
    for linha in sem_peca:
        escrever(linha, sys.stderr)
    return 1 if sem_peca or inventario.tem_problema(resultado) else 0


def ler_mapa_de_prosodia(caminho):
    entradas = voz.ler_prosodia(caminho, True)
    mudou = voz_congelar.conferir(caminho, entradas)
    if mudou:
        return None, f"medir: {mudou[0].detalhe}"
    if not os.path.exists(voz_congelar.caminho_da_aprovacao(caminho)):
        escrever(f"medir: o mapa de prosódia {caminho} ainda não foi aprovado (voz --aprovar)", sys.stderr)
    return tuple(entradas), None


def comando_montar(args):
    from scripts.video.montar.base import ErroDeMontagem
    from scripts.video.montar.comando import montar
    try:
        return montar(args.parte, args.etapa, args.extras, {"raiz": args.raiz, "seguir": args.seguir, "quantos": args.quantos, "o_que_muda": args.o_que_muda, "sem_pre_voo": args.sem_pre_voo, "padrao": args.padrao, "rascunho": args.rascunho, "depois": args.depois_conferir})
    except ErroDeMontagem as erro:
        escrever(str(erro), sys.stderr)
        return 1
    except ModuleNotFoundError as erro:
        escrever(f"o montar precisa de numpy, scipy e Pillow (falta {erro.name}); use o Python do ambiente de edição", sys.stderr)
        return 2


def comando_medir(args):
    ausentes = [a for a in args.arquivos + [x for x in (args.roteiro, args.prosodia) if x] if not os.path.isfile(a)]
    if ausentes:
        escrever(f"o arquivo {ausentes[0]} não existe", sys.stderr)
        return 2
    mapa, congelado = ler_mapa_de_prosodia(args.prosodia) if args.prosodia else ((), None)
    if congelado:
        escrever(congelado, sys.stderr)
        return 2
    fortes = tuple(f.strip() for f in args.fortes.split(",") if f.strip())
    termos = tuple(t.strip() for t in args.termos.split(",") if t.strip())
    texto = ""
    if args.roteiro:
        with open(args.roteiro, encoding="utf-8") as arquivo:
            texto = arquivo.read()
    opcoes = medir.Opcoes(args.faixa, args.inicio, args.fim, args.threads, fortes, texto, termos, mapa)
    resultado = medir.medir(args.arquivos, opcoes)
    if args.saida:
        medir.escrever(resultado, args.saida)
    escrever(json.dumps(resultado["medidas"], ensure_ascii=False, default=medir.nativo), sys.stdout)
    for linha in prosodia_texto.linhas_das_frases(resultado) if mapa else []:
        escrever(linha, sys.stdout)
    return 1 if resultado["medidas"].get("ppm") is None else 0


def comando_conferir(args):
    return conferir_uso.comando(args, escrever)


def comando_observar(args):
    return observar_uso.comando(args, escrever)


def comando_candidatas(args):
    ausentes = [a for a in (args.roteiro, args.palavras, args.soltas) if a and not os.path.isfile(a)]
    if ausentes:
        escrever(f"o arquivo {ausentes[0]} não existe", sys.stderr)
        return 2
    try:
        recusa = sessoes_uso.recusa(args, args.roteiro)
        if recusa:
            escrever(recusa, sys.stderr)
            return 2
        frases = candidatas_entrada.ler_roteiro(args.roteiro)
        frases = candidatas_entrada.juntar_soltas(frases, args.soltas) if args.soltas else frases
        palavras = candidatas_entrada.ler_palavras(args.palavras)
    except ValueError as erro:
        escrever(str(erro), sys.stderr)
        return 2
    resultado = candidatas.encontrar(frases, palavras, args.arquivo, os.path.abspath(args.palavras))
    if args.saida:
        candidatas.escrever(resultado, args.saida)
    escrever(candidatas.resumo(resultado), sys.stdout)
    return 0


def comando_folhas(args):
    ausentes = [a for a in (args.candidatas, args.palavras, args.video) if not os.path.isfile(a)]
    if ausentes:
        escrever(f"o arquivo {ausentes[0]} não existe", sys.stderr)
        return 2
    try:
        achadas = candidatas_entrada.ler_json(args.candidatas)
        avaliadas = folhas.avaliar(achadas, candidatas_entrada.ler_palavras(args.palavras))
        folhas.gerar(avaliadas, args.video, args.pasta)
    except (ValueError, KeyError, folhas_imagem.ErroDeFolha) as erro:
        escrever(f"folhas: {erro}", sys.stderr)
        return 2
    corpo = folhas.escrever(avaliadas, achadas, args.pasta)
    escrever(folhas.resumo(corpo), sys.stdout)
    erros = folhas.registrar(args.parte, avaliadas, folhas.nome_do_arquivo(achadas)) if args.parte else []
    for erro in erros:
        escrever(f"registro reprovado: {erro}", sys.stderr)
    return 1 if erros else 0


COMANDOS = {
    "registrar": comando_registrar, "inventario": comando_inventario, "medir": comando_medir,
    "candidatas": comando_candidatas, "folhas": comando_folhas, "montar": comando_montar, "conferir": comando_conferir,
    "observar": comando_observar,
    "inventario-pc": lambda args: sessoes_uso.comando(args, escrever),
}


def main(argv):
    with log_etapas.medindo(argv) as saiu:
        return saiu(executar(argv))


def executar(argv):
    os.nice(19)
    try:
        return despachar(argv)
    except pessoal.Falta as erro:
        escrever(str(erro), sys.stderr)
        return 2


def despachar(argv):
    if argv[:1] == ["voz"]:
        return voz.main(argv[1:])
    if argv[:1] and argv[0] in DO_LACO:
        return DO_LACO[argv[0]].main(argv[1:])
    if argv[:1] == ["checar"]:
        return cobertura.main(argv[1:])
    if argv[:1] == ["pronto"]:
        return pronto.main(argv[1:])
    if argv[:1] == ["roteiro"]:
        return roteiro_trava.main(argv[1:])
    if argv[:1] == ["gravar"]:
        from scripts.video.gravar import uso as gravar_uso
        return gravar_uso.main(argv[1:])
    args = construir_parser().parse_args(argv)
    return COMANDOS[args.comando](args)
