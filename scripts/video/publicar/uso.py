import argparse
import json
import sys
from pathlib import Path

from scripts.video.escrita import conferencia
from scripts.video.publicar import acesso, envio, pacote, unico
from scripts.video.publicar.api import Api, ErroDeEnvio

CHAVE = Path(__file__).with_name("ligado.json")
AJUDA = "envia o vídeo final ao YouTube como não listado, com miniatura e legenda (desligado)"


def ligado():
    return json.loads(CHAVE.read_text(encoding="utf-8")).get("ligado") is True


def dizer(*linhas):
    sys.stdout.write("\n".join(linhas) + "\n")


def avisos_de_escrita(lido):
    textos = [("título", lido.dados["titulo"])]
    if lido.arquivo("descricao").is_file():
        textos.append(("descrição", pacote.CAPITULO.sub("", lido.descricao())))
    return [linha for nome, texto in textos for linha in conferencia.linhas(conferencia.do_texto(texto, "post", nome, fora=("ponto-final",)))]


def comando_checar(args):
    lido = pacote.ler(args.pacote)
    achados = pacote.problemas(lido)
    dizer(*(achados or ["pacote aprovado; nada foi enviado"]), *avisos_de_escrita(lido))
    return 1 if achados else 0


def comando_entrar(args):
    if not args.volta:
        dizer(acesso.comecar())
        return 0
    acesso.terminar(sys.stdin.readline())
    dizer("acesso guardado; agora rode publicar canal")
    return 0


def comando_canal(args):
    canal = envio.ler_canal(Api(acesso.Credencial()))
    situacao = canal.get("status", {}).get("longUploadsStatus")
    dizer(f"canal: {canal['snippet']['title']} ({canal['id']})", f"vídeo com mais de 15 minutos: {situacao}")
    if situacao == "allowed":
        dizer("pronto: o telefone está confirmado")
        return 0
    dizer("falta confirmar o telefone em youtube.com/verify" if situacao == "eligible" else "o canal não pode enviar vídeo longo; veja Feature eligibility no Studio")
    return 1


def comando_enviar(args):
    if not ligado():
        raise ErroDeEnvio("o envio está desligado (scripts/video/publicar/ligado.json); nada foi enviado")
    return contar(*envio.enviar(Api(acesso.Credencial()), pacote.ler(args.pacote)))


def contar(link, erros, espera):
    dizer(f"não listado: {link}", *erros, *espera)
    if erros:
        return 1
    dizer("rode de novo mais tarde: só falta a leitura" if espera else "tudo lido de volta e igual ao pacote")
    return 3 if espera else 0


def comando_preparar(args):
    codigo = unico.congelar(args.pacote)
    guardado, _ = unico.abrir(codigo)
    dizer(f"guardado: {codigo}", "nada foi enviado; a pergunta para o dono:", json.dumps(unico.pergunta(guardado, codigo), ensure_ascii=False, indent=1))
    return 0


def comando_pronto(args):
    _, conferir = unico.abrir(args.codigo)
    conferir()
    dizer("o sim do dono vale para este conteúdo; nada foi enviado")
    return 0


def comando_unico(args):
    return contar(*unico.enviar(args.codigo, unico.ApiComSim(acesso.Credencial())))


def construir_unico(comandos):
    do_unico = comandos.add_parser("unico", help="um vídeo só, com o sim do dono preso ao conteúdo").add_subparsers(dest="passo", required=True)
    for nome, campo, funcao, ajuda in (
        ("preparar", "pacote", comando_preparar, "guarda uma cópia do pacote e escreve a pergunta para o dono"),
        ("pronto", "codigo", comando_pronto, "só lê: diz se o sim já vale"),
        ("enviar", "codigo", comando_unico, "envia ou continua o mesmo envio, só com o sim"),
    ):
        p = do_unico.add_parser(nome, help=ajuda)
        p.add_argument(campo)
        p.set_defaults(funcao=funcao)


def construir_parser():
    parser = argparse.ArgumentParser(prog="python -m scripts.video publicar", description=AJUDA)
    comandos = parser.add_subparsers(dest="comando", required=True)
    for nome, funcao, ajuda in (
        ("checar", comando_checar, "confere o pacote sem usar a internet"),
        ("enviar", comando_enviar, "envia ou continua o mesmo envio"),
    ):
        p = comandos.add_parser(nome, help=ajuda)
        p.add_argument("pacote", help="o pacote.json do vídeo")
        p.set_defaults(funcao=funcao)
    construir_unico(comandos)
    entrar = comandos.add_parser("entrar", help="mostra o endereço do login único do dono")
    entrar.add_argument("--volta", action="store_true", help="lê da entrada padrão o endereço em que o navegador parou")
    entrar.set_defaults(funcao=comando_entrar)
    canal = comandos.add_parser("canal", help="só lê: diz se o canal existe e se o telefone está confirmado")
    canal.set_defaults(funcao=comando_canal)
    return parser


def main(argv):
    args = construir_parser().parse_args(argv)
    try:
        return args.funcao(args)
    except (ErroDeEnvio, OSError) as erro:
        sys.stderr.write(f"publicar: {erro}\n")
        return 1
