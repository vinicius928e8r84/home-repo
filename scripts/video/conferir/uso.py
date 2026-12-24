import argparse
import os
import sys

from scripts.video.montar import previa

USO = "conferir"
DO_RASCUNHO = ("som", "piscada")
GRUPOS_DAS_EXPERIMENTAIS = ("regras", "fala", "soltas", "dono", "aprovado", "animacoes", "visuais")


def adicionar(comandos):
    p = comandos.add_parser("conferir", help="confere o vídeo pronto contra as travas de docs/video/travas/")
    p.add_argument("video", nargs="?", help="o mp4 final (não se passa com --congelar: o vídeo é a edição aprovada do aprovado.json)")
    p.add_argument("--parte", help="lista de cortes da parte (JSON), a mesma do montar; sem ela só vale o que o arquivo mostra")
    p.add_argument("--raiz", default=".", help="pasta de trabalho do montar (partes/, trabalho/)")
    p.add_argument("--comando-montar", help="o comando (ou arquivo com o comando) que gravou o vídeo; sem ele vale o padrao.json do montar")
    p.add_argument("--prosodia", help="roteiro/prosodia.json, o mapa de prosódia aprovado")
    p.add_argument("--so", default="", help="só estes grupos, separados por vírgula: compressao, som, regras, sincronia, estilo, fala, prosodia, soltas, fundo, revelacao, dono, aprovado, material, animacoes, visuais, piscada. Um rascunho só passa pela conferência curta (som, piscada), que não aprova o vídeo")
    p.add_argument("--soltas", help="JSON com a decisão de cada fala fora do roteiro (fica ou sai, quem decidiu, motivo); sem ele vale \"soltas\" da lista de cortes")
    p.add_argument("--aprovado", help="roteiro/aprovado.json: toda fala da edição aprovada e toda fala solta tem de estar no vídeo (nada some), todo material de animacoes e visuais tem de existir (material-presente) e toda animação aprovada tem de estar na edição (animacao-aprovada) e todo visual citado tem a peça na tela na hora da deixa (visual-da-mencao)")
    p.add_argument("--congelar", action="store_true", help="transcreve a edição aprovada do --aprovado uma vez e grava as falas dela; não confere nenhum vídeo")

    p.add_argument("--ouvido", help="arquivo JSON onde guardar (ou de onde ler) a transcrição do vídeo")
    p.add_argument("--legendas", help="o legendas.ass do montar (padrão: trabalho/<parte>/legendas.ass)")
    p.add_argument("--trechos", help="pasta onde cortar os 10 trechos de 5 s para o ouvido do dono")
    p.add_argument("--relatorio", help="grava o relatório em Markdown neste arquivo")
    p.add_argument("--saida", help="grava o relatório em JSON neste arquivo")
    p.add_argument("--cache", default=None, help="pasta do cache das medidas pesadas (transcrição, varredura do mapa, amostra de imagem); padrão: $CONFERIR_CACHE ou ~/.cache/home-repo/conferir")
    p.add_argument("--sem-cache", action="store_true", help="mede tudo de novo e não guarda nada no cache")
    p.add_argument("--medidas", help="grava neste arquivo JSON o tempo, a CPU e o pico de memória de cada checagem")
    p.add_argument("--experimentais", action="store_true", help="rodada das travas experimentais (as que dizem \"reprovaria\" e não mudam o código de saída), para depois da entrega; sem a flag elas não rodam. Sem --so, confere os grupos que têm travas experimentais")
    p.add_argument("--threads", type=int, default=2, help="threads do faster-whisper (no máximo 2)")
    p.add_argument("--paralelo", type=int, default=3, help="quantos grupos rodam ao mesmo tempo, cada um num processo com MemoryMax=2G (a transcrição, 4G); 1 roda tudo num processo só, um grupo depois do outro; o relatório sai igual")
    p.add_argument("--pedacos", type=int, default=None, help="quantos processos medem os quadros do mapa ao mesmo tempo (padrão: 4; 1 mede no processo principal)")
    p.add_argument("--tempos", help="grava neste arquivo JSON o tempo e o pico de memória de cada processo do --paralelo")
    p.add_argument("--antes", help="o mp4 da versão anterior: re-check só nas janelas mudadas (precisa de --antes-saida e --janelas)")
    p.add_argument("--antes-saida", help="o --saida JSON da conferência completa do --antes")
    p.add_argument("--janelas", help="JSON [{\"t0\":..,\"t1\":..}] com as janelas do vídeo novo que mudaram (de video mudou), em segundos")
    p.add_argument("--neon", metavar="PASTA", help="dispara a revisão do Neon (vídeo inteiro) em segundo plano ao mesmo tempo que o conferir, porque os dois leem o mesmo arquivo; as notas ficam em PASTA/notas.json (para só os trechos mudados, rode `neon --mudou`)")
    p.add_argument("--fase", default="", choices=("", "imagem", "ouvido", "amostra", "decodificar", "mapa_parado", "plano"), help=argparse.SUPPRESS)
    p.add_argument("--sem-mapa-parado", action="store_true", help=argparse.SUPPRESS)


def mapa_aprovado(caminho, escrever):
    from scripts.video import voz, voz_congelar
    entradas = voz.ler_prosodia(caminho, True)
    mudou = voz_congelar.conferir(caminho, entradas)
    if mudou:
        return None, f"conferir: {mudou[0].detalhe}"
    if not os.path.exists(voz_congelar.caminho_da_aprovacao(caminho)):
        escrever(f"conferir: o mapa de prosódia {caminho} ainda não foi aprovado (voz --aprovar)", sys.stderr)
    return tuple(entradas), None


def congelar(args, escrever):
    from scripts.video.conferir import congelar as congelador
    from scripts.video.conferir.base import ErroDeConferencia

    if not args.aprovado or not os.path.isfile(args.aprovado):
        escrever("conferir --congelar precisa de --aprovado com um arquivo que exista", sys.stderr)
        return 2
    try:
        destino, quantas, feito = congelador.congelar(args.aprovado, min(args.threads, 2), args.ouvido)
    except ErroDeConferencia as erro:
        escrever(f"conferir: {erro}", sys.stderr)
        return 2
    escrever(f"{quantas} falas {'congeladas' if feito else 'já estavam congeladas, não transcrevi de novo'}: {destino}", sys.stdout)
    return 0


def erro_dos_pedidos(args):
    if not args.video:
        return "conferir precisa do mp4 final (ou --congelar com --aprovado)"
    from scripts.video.conferir import janelas

    pedidos = [a for a in (args.video, args.parte, args.prosodia, args.legendas, args.aprovado, args.soltas, *janelas.pedidos(args)) if a]
    ausentes = [a for a in pedidos if not os.path.isfile(a)]
    if ausentes:
        return f"o arquivo {ausentes[0]} não existe"
    if previa.e_rascunho(args.video):
        fora = sorted({g for g in (args.so or "").split(",") if g} - set(DO_RASCUNHO))
        if fora or getattr(args, "experimentais", False):
            return f"conferir: {previa.AVISO}; no rascunho só rodam {' e '.join(DO_RASCUNHO)}; nada foi conferido e o vídeo não está aprovado"
    return janelas.erro_do_pedido(args)


def encurtar_no_rascunho(args, escrever):
    if previa.e_rascunho(args.video):
        args.so = args.so or ",".join(DO_RASCUNHO)
        escrever("conferir: conferência curta do rascunho; ela não aprova o vídeo", sys.stderr)


def cache_pedido(args):
    from scripts.video.conferir import cache

    return "" if getattr(args, "sem_cache", False) else (getattr(args, "cache", None) or cache.pasta_padrao())


def conferir_com_paralelo(args, op, principal, escrever):
    from scripts.video.conferir import medicao

    limite = getattr(args, "paralelo", None)
    if limite is None or op.fase or os.environ.get(medicao.VARIAVEL):
        return principal.conferir(args.video, op)
    from scripts.video.conferir import paralelo

    return paralelo.conferir(args.video, op, args, paralelo.Sessao(principal.GRUPOS, limite, escrever))


def opcoes_do(args, mapa, principal):
    experimentais = bool(getattr(args, "experimentais", False))
    so = tuple(g for g in args.so.split(",") if g) or (GRUPOS_DAS_EXPERIMENTAIS if experimentais else ())
    return principal.Opcoes(args.parte, args.raiz, args.comando_montar, mapa, so, args.ouvido, args.legendas, args.trechos, min(args.threads, 2), args.aprovado, args.soltas, cache_pedido(args), getattr(args, "fase", ""), getattr(args, "pedacos", None) or 1, experimentais, *principal.janelas.pedidos(args), bool(getattr(args, "sem_mapa_parado", False)))


def avisar_das_experimentais(op, escrever):
    if not op.experimentais and not op.fase:
        escrever("conferir: as travas experimentais não rodaram; depois da entrega, rode de novo com --experimentais", sys.stderr)


def disparar_neon(args, op, escrever):
    if not getattr(args, "neon", None) or op.fase:
        return None
    from scripts.video.revisar import neon

    escrever(f"conferir: o Neon revisa em segundo plano; as notas aparecem em {args.neon}/notas.json", sys.stdout)
    return neon.disparar(args.video, args.neon)


def terminar_neon(processo, pasta, escrever, esperar):
    if processo is None or not esperar:
        return
    from scripts.video.revisar import neon

    escrever(neon.como_terminou(processo, pasta), sys.stdout)


def conferir_e_relatar(args, op, escrever, desde):
    from scripts.video.conferir import medicao, principal
    from scripts.video.conferir.base import ErroDeConferencia

    try:
        rel = conferir_com_paralelo(args, op, principal, escrever)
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
    avisar_das_experimentais(op, escrever)
    estourou = medicao.encerrar(rel, escrever, getattr(args, "medidas", None), medicao.Processo(bool(op.fase), "+".join(op.so) + (f", {op.fase}" if op.fase else ""), desde))
    return estourou or (1 if rel.falhas() else 0)


def comando(args, escrever):
    desde = sum(os.times()[:4])
    from scripts.video.conferir import entradas, principal

    if args.congelar:
        return congelar(args, escrever)
    entradas.completar(args, escrever)
    erro_do_pedido = erro_dos_pedidos(args)
    if erro_do_pedido:
        escrever(erro_do_pedido, sys.stderr)
        return 2
    encurtar_no_rascunho(args, escrever)
    mapa = ()
    if args.prosodia:
        mapa, erro = mapa_aprovado(args.prosodia, escrever)
        if erro:
            escrever(erro, sys.stderr)
            return 2
    op = opcoes_do(args, mapa, principal)
    from scripts.video import transcricao_pc
    if not op.fase and transcricao_pc.VARIAVEL not in os.environ:
        padrao = transcricao_pc.ambiente_padrao(os.environ)
        if transcricao_pc.VARIAVEL in padrao:
            os.environ[transcricao_pc.VARIAVEL] = padrao[transcricao_pc.VARIAVEL]
    neon_rodando = disparar_neon(args, op, escrever)
    try:
        codigo = conferir_e_relatar(args, op, escrever, desde)
        terminar_neon(neon_rodando, getattr(args, "neon", None), escrever, codigo != 2)
    finally:
        if neon_rodando is not None:
            from scripts.video.revisar import neon

            neon.encerrar(neon_rodando)
    return codigo
