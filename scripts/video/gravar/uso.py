import argparse
import base64
import os
import shutil
import sys
import time

from scripts.video import candidatas_entrada, registro, voz, voz_congelar
from scripts.video.gravar import ambiente, base, obs
from scripts.video.gravar.base import LIMITES, ErroDaGravacao, errado, certo

NA_CAIXA = "GRAVAR_NA_CAIXA"
MEMORIA_MAXIMA = "2G"
USO = "python -m scripts.video gravar"
INTENCOES = ("segura", "conversacional", "expressiva")


def escrever(texto, destino=None):
    (destino or sys.stdout).write(texto + "\n")


def construir_parser():
    parser = argparse.ArgumentParser(prog=USO, description="Checagens da gravação (docs/video/travas/gravacao.md)")
    comandos = parser.add_subparsers(dest="comando", required=True)
    antes = comandos.add_parser("checar-antes", help="confere o OBS do PC pelo obs-websocket e o teste de 10 s, antes da primeira tomada")
    antes.add_argument("--cena", help=f"a cena do OBS (padrão: {LIMITES['ambiente']['cena']!r})")
    antes.add_argument("--microfone", help="nome da fonte do microfone no OBS, se houver mais de uma")
    antes.add_argument("--camera", help="nome da fonte da câmera no OBS, se houver mais de uma")
    antes.add_argument("--nome", help="o formato do nome do arquivo do OBS (padrão do sf-v3)")
    antes.add_argument("--gravar-teste", action="store_true", help="manda o OBS gravar 10 s e diz o caminho do arquivo no PC, para puxar para a VPS")
    antes.add_argument("--teste", help="o arquivo do teste de 10 s, já puxado do PC")
    antes.add_argument("--faixa-da-voz", type=int, default=1, help="faixa de áudio do microfone (padrão 1: 0:a:1 do sf-v3)")
    antes.add_argument("--guardar-tela", help="grava neste PNG a tela da cena do OBS, a referência da checagem da tomada")
    antes.add_argument("--parte", help="pasta da parte: grava a linha de ambiente no registro")
    tomada = comandos.add_parser("checar-tomada", help="a checagem de 30 s sobre o arquivo de uma tomada, já puxado do PC")
    tomada.add_argument("arquivo", help="o mp4 da tomada")
    tomada.add_argument("--roteiro", required=True, help="o mapa_fala.json da parte, ou o roteiro com cenas")
    tomada.add_argument("--cena", type=int, required=True, help="o número da cena gravada")
    tomada.add_argument("--prosodia", required=True, help="roteiro/prosodia.json, o mapa de prosódia aprovado")
    tomada.add_argument("--intencao", required=True, choices=INTENCOES, help="a intenção anunciada da tomada")
    tomada.add_argument("--termos", default="", help="os termos difíceis da parte, separados por vírgula")
    tomada.add_argument("--tela", help="o PNG da tela esperada (checar-antes --guardar-tela)")
    tomada.add_argument("--parte", help="pasta da parte: conta as tomadas da cena e grava a linha da tomada no registro")
    tomada.add_argument("--tomada", type=int, help="o número desta tomada, quando não há --parte")
    tomada.add_argument("--ponto", help="o ponto da cena, no jeito ponto a ponto: as 3 tomadas contam por ponto")
    tomada.add_argument("--variante", help="o lado do teste do jeito de gravar: cena-inteira ou ponto-a-ponto")
    tomada.add_argument("--faixa-da-voz", type=int, default=1, help="faixa de áudio do microfone (padrão 1)")
    tomada.add_argument("--faixa-do-computador", type=int, help="faixa do som do computador (padrão: a que menos se parece com o microfone; no sf-v3 é a 2)")
    tomada.add_argument("--threads", type=int, default=2, help="threads do faster-whisper (no máximo 2)")
    bloco = comandos.add_parser("checar-bloco", help="no fim do bloco gravado: transcreve as sessões, lista as frases sem tomada completa e a tela errada de cada cena, e escreve o regravar.md")
    bloco.add_argument("arquivos", nargs="+", help="os mp4 das sessões do bloco, já puxados do PC")
    bloco.add_argument("--roteiro", required=True, help="o roteiro com cenas (o texto e a tela de cada cena); as cenas com cena_N.json no kit usam as frases do kit")
    bloco.add_argument("--cenas", required=True, help="as cenas do bloco, separadas por vírgula (9,10,11,12)")
    bloco.add_argument("--saida", required=True, help="pasta que recebe o regravar.md e a transcrição de cada sessão (o garimpo lê de lá)")
    bloco.add_argument("--telas", help="JSON {\"9\": \"tela.png\"} com o PNG da tela esperada de cada cena (checar-antes --guardar-tela)")
    bloco.add_argument("--kit", help="a pasta com os cena_N.json do kit; sem ela, só vale o roteiro")
    bloco.add_argument("--faixa-da-voz", type=int, default=1, help="faixa de áudio do microfone (padrão 1)")
    bloco.add_argument("--threads", type=int, default=2, help="threads do faster-whisper (no máximo 2)")
    return parser


def abrir_obs():
    return obs.Ponte().abrir()


def guardar_tela(pedir, destino):
    cena = pedir("GetCurrentProgramScene")["currentProgramSceneName"]
    imagem = pedir("GetSourceScreenshot", {"sourceName": cena, "imageFormat": "png", "imageWidth": 640, "imageHeight": 360})["imageData"]
    pasta = os.path.dirname(os.path.abspath(destino))
    os.makedirs(pasta, exist_ok=True)
    with open(destino, "wb") as arquivo:
        arquivo.write(base64.b64decode(imagem.split(",", 1)[-1]))
    return certo("tela_de_referencia", f"a tela da cena {cena!r} está em {destino}")


def gravar_teste(pedir):
    pedir("StartRecord")
    time.sleep(LIMITES["ambiente"]["teste_s"])
    caminho = pedir("StopRecord").get("outputPath")
    return certo("teste_gravado", f"o OBS gravou {LIMITES['ambiente']['teste_s']} s no PC: {caminho}; puxe para a VPS e rode com --teste")


def teste_de_10s(args):
    from scripts.video.gravar import som

    if not args.teste:
        return [errado("teste_de_10s", "falta o teste de 10 s", "rode com --gravar-teste, puxe o arquivo do PC e rode de novo com --teste ARQUIVO")]
    if not os.path.isfile(args.teste):
        return [errado("teste_de_10s", f"o arquivo {args.teste} não existe", "puxe o teste do PC para a VPS")]
    try:
        return som.teste_de_10s(args.teste, args.faixa_da_voz)
    except ErroDaGravacao as erro:
        return [errado("teste_de_10s", str(erro), "regrave o teste de 10 s com o microfone na segunda faixa")]


def do_obs(args):
    try:
        ponte = abrir_obs()
    except ErroDaGravacao as erro:
        return [errado("obs", str(erro), "abra o OBS no PC e confira o túnel e a senha (OBSPW)")]
    try:
        achados = ambiente.todas(ponte.pedir, {"cena": args.cena, "microfone": args.microfone, "camera": args.camera, "padrao": args.nome})
        extras = [(args.guardar_tela, guardar_tela), (args.gravar_teste, lambda p, _: gravar_teste(p))]
        for pedido, funcao in extras:
            if pedido:
                achados.append(funcao(ponte.pedir, pedido))
    except ErroDaGravacao as erro:
        achados = [errado("obs", str(erro), "veja a mensagem e rode de novo")]
    finally:
        ponte.fechar()
    return achados


def registrar(parte, tipo, dados):
    linha = registro.montar(parte, {"etapa": "gravacao", "tipo": tipo, "quem": "dono"}, dados)
    erros = registro.anexar(parte, linha)
    for erro in erros:
        escrever(f"registro reprovado: {erro}", sys.stderr)
    return not erros


def comando_antes(args):
    achados = do_obs(args) + teste_de_10s(args)
    for linha in base.linhas(achados):
        escrever(linha)
    escrever(base.veredito(achados))
    if args.parte:
        dados = {"checagem": base.checagem_do_registro(achados), "segundos": round(sum(a.segundos for a in achados), 2)}
        if not registrar(args.parte, "ambiente", dados):
            return 2
    return 0 if base.passou(achados) else 1


def ler_mapa(caminho):
    try:
        entradas = voz.ler_prosodia(caminho, True)
    except SystemExit as erro:
        raise ErroDaGravacao(str(erro)) from erro
    mudou = voz_congelar.conferir(caminho, entradas)
    if mudou:
        raise ErroDaGravacao(f"o mapa de prosódia mudou depois de aprovado: {mudou[0].detalhe}")
    if not os.path.exists(voz_congelar.caminho_da_aprovacao(caminho)):
        escrever(f"gravar: o mapa de prosódia {caminho} ainda não foi aprovado (voz --aprovar)", sys.stderr)
    return entradas


def pedido_da_tomada(args):
    from scripts.video.gravar import tomada, texto

    ausentes = [a for a in (args.arquivo, args.roteiro, args.prosodia, args.tela) if a and not os.path.isfile(a)]
    if ausentes:
        raise ErroDaGravacao(f"o arquivo {ausentes[0]} não existe")
    try:
        frases = texto.frases_da_cena(candidatas_entrada.ler_roteiro(args.roteiro), args.cena)
    except ValueError as erro:
        raise ErroDaGravacao(str(erro)) from erro
    if not frases:
        raise ErroDaGravacao(f"o roteiro {args.roteiro} não tem a cena {args.cena}")
    mapa = texto.mapa_da_cena(ler_mapa(args.prosodia), frases)
    numero = args.tomada or (tomada.tomadas_anteriores(args.parte, args.cena, args.ponto) + 1 if args.parte else None)
    return {
        "arquivo": args.arquivo, "frases": frases, "mapa": mapa, "cena": args.cena, "numero": numero, "tela": args.tela,
        "termos": [t.strip() for t in args.termos.split(",") if t.strip()], "intencao": args.intencao, "ponto": args.ponto,
        "variante": args.variante, "faixa_da_voz": args.faixa_da_voz, "faixa_do_computador": args.faixa_do_computador,
        "threads": max(1, min(args.threads, 2)),
    }


def na_caixa(argv):
    if os.environ.get(NA_CAIXA) or not shutil.which("systemd-run"):
        return
    ambiente_novo = {**os.environ, NA_CAIXA: "1"}
    comando = ["systemd-run", "--user", "--scope", "-q", "-p", f"MemoryMax={MEMORIA_MAXIMA}", "nice", "-n", "19", sys.executable, "-m", "scripts.video", "gravar", *argv]
    os.execvpe(comando[0], comando, ambiente_novo)


def comando_tomada(args):
    from scripts.video.gravar import tomada

    try:
        pedido = pedido_da_tomada(args)
    except ErroDaGravacao as erro:
        escrever(f"gravar: {erro}", sys.stderr)
        return 2
    achados, resultado = tomada.checar(pedido)
    for linha in base.linhas(achados):
        escrever(linha)
    escrever(base.veredito(achados))
    gravada = pedido["numero"] is not None and pedido["numero"] <= LIMITES["tomada"]["tomadas_maximas"]
    if args.parte and gravada and not registrar(args.parte, "tomada", tomada.linha_do_registro(pedido, achados, resultado)):
        return 2
    return 0 if base.passou(achados) else 1


def pedido_do_bloco(args):
    ausentes = [a for a in (*args.arquivos, args.roteiro, args.telas) if a and not os.path.isfile(a)]
    if ausentes:
        raise ErroDaGravacao(f"o arquivo {ausentes[0]} não existe")
    telas = candidatas_entrada.ler_json(args.telas) if args.telas else {}
    base_das_telas = os.path.dirname(os.path.abspath(args.telas or ""))
    os.makedirs(args.saida, exist_ok=True)
    return {
        "arquivos": args.arquivos, "roteiro": args.roteiro, "cenas": [int(c) for c in args.cenas.split(",")], "saida": args.saida,
        "telas": {c: os.path.join(base_das_telas, png) for c, png in telas.items()}, "kit": args.kit, "faixa": args.faixa_da_voz,
    }


def comando_bloco(args):
    from scripts.video import audio, transcricao
    from scripts.video.gravar import bloco

    try:
        pedido = pedido_do_bloco(args)
        achados = bloco.checar(pedido, lambda: bloco.escolher_motor(max(1, min(args.threads, 2))))
    except (ErroDaGravacao, ValueError, audio.ErroDeAudio, transcricao.ErroDeTranscricao) as erro:
        escrever(f"gravar: {erro}", sys.stderr)
        return 2
    for linha in base.linhas(achados):
        escrever(linha)
    escrever(base.veredito(achados))
    return 0 if base.passou(achados) else 1


def main(argv):
    args = construir_parser().parse_args(argv)
    if args.comando == "checar-bloco":
        na_caixa(argv)
        return comando_bloco(args)
    if args.comando == "checar-tomada":
        na_caixa(argv)
        return comando_tomada(args)
    return comando_antes(args)
