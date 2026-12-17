import os
import sys

USO = "conferir"


def adicionar(comandos):
    p = comandos.add_parser("conferir", help="confere o vídeo pronto contra as travas de docs/video/travas.md")
    p.add_argument("video", help="o mp4 final")
    p.add_argument("--parte", help="lista de cortes da parte (JSON), a mesma do montar; sem ela só vale o que o arquivo mostra")
    p.add_argument("--raiz", default=".", help="pasta de trabalho do montar (partes/, trabalho/)")
    p.add_argument("--comando-montar", help="o comando (ou arquivo com o comando) que gravou o vídeo; sem ele vale o padrao.json do montar")
    p.add_argument("--prosodia", help="roteiro/prosodia.json, o mapa de prosódia aprovado")
    p.add_argument("--so", default="", help="só estes grupos, separados por vírgula: compressao, som, regras, sincronia, estilo, fala, prosodia, soltas")
    p.add_argument("--soltas", help="JSON com a decisão de cada fala fora do roteiro (fica ou sai, quem decidiu, motivo); sem ele vale \"soltas\" da lista de cortes")
    p.add_argument("--ouvido", help="arquivo JSON onde guardar (ou de onde ler) a transcrição do vídeo")
    p.add_argument("--legendas", help="o legendas.ass do montar (padrão: trabalho/<parte>/legendas.ass)")
    p.add_argument("--trechos", help="pasta onde cortar os 10 trechos de 5 s para o ouvido do dono")
    p.add_argument("--relatorio", help="grava o relatório em Markdown neste arquivo")
    p.add_argument("--saida", help="grava o relatório em JSON neste arquivo")
    p.add_argument("--threads", type=int, default=2, help="threads do faster-whisper (no máximo 2)")


def mapa_aprovado(caminho, escrever):
    from scripts.video import voz, voz_congelar
    entradas = voz.ler_prosodia(caminho, True)
    mudou = voz_congelar.conferir(caminho, entradas)
    if mudou:
        return None, f"conferir: {mudou[0].detalhe}"
    if not os.path.exists(voz_congelar.caminho_da_aprovacao(caminho)):
        escrever(f"conferir: o mapa de prosódia {caminho} ainda não foi aprovado (voz --aprovar)", sys.stderr)
    return tuple(entradas), None


def comando(args, escrever):
    from scripts.video.conferir import principal
    from scripts.video.conferir.base import ErroDeConferencia

    pedidos = [a for a in (args.video, args.parte, args.prosodia, args.legendas, args.soltas) if a]
    ausentes = [a for a in pedidos if not os.path.isfile(a)]
    if ausentes:
        escrever(f"o arquivo {ausentes[0]} não existe", sys.stderr)
        return 2
    mapa = ()
    if args.prosodia:
        mapa, erro = mapa_aprovado(args.prosodia, escrever)
        if erro:
            escrever(erro, sys.stderr)
            return 2
    op = principal.Opcoes(args.parte, args.raiz, args.comando_montar, mapa, tuple(g for g in args.so.split(",") if g), args.ouvido, args.legendas, args.trechos, min(args.threads, 2), args.soltas)
    try:
        rel = principal.conferir(args.video, op)
    except ErroDeConferencia as erro:
        escrever(f"conferir: {erro}", sys.stderr)
        return 2
    texto = principal.texto_do_relatorio(rel, args.video)
    if args.relatorio:
        with open(args.relatorio, "w", encoding="utf-8") as arquivo:
            arquivo.write(texto + "\n")
    if args.saida:
        principal.gravar(rel, args.video, args.saida)
    escrever(texto, sys.stdout)
    return 1 if rel.falhas() else 0
