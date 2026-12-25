import argparse
import hashlib
import json
import sys
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

from scripts.coletor import guarda
from scripts.posts_x import mao
from scripts.video.publicar import acesso, envio, unico
from scripts.video.publicar.api import ErroDeEnvio, FalhaPassageira

DO_DONO = ZoneInfo("America/Fortaleza")
DA_VPS = ZoneInfo("Europe/Berlin")
MAIOR_ESPERA = timedelta(days=1)
CAMPOS = ("codigo", "quando", "limite", "liberados", "rascunho", "palavras")


def agora():
    return datetime.now(UTC)


def nos_dois(momento):
    return f"{momento.astimezone(DO_DONO):%d/%m %H:%M:%S} do dono ({momento.astimezone(DA_VPS):%d/%m %H:%M:%S} na VPS)"


def selo(dados):
    return hashlib.sha256(json.dumps([dados[campo] for campo in CAMPOS]).encode()).hexdigest()


def horario(escrito):
    momento = datetime.fromisoformat(escrito)
    if momento.tzinfo:
        raise ErroDeEnvio("escreva a hora do dono, sem fuso: 2026-12-26T00:00")
    return momento.replace(tzinfo=DO_DONO).astimezone(UTC)


def armar(codigo, args):
    quando, limite = horario(args.quando), horario(args.ate)
    if not agora() < quando < limite or quando - agora() > MAIOR_ESPERA:
        raise ErroDeEnvio("a hora precisa estar no futuro, em até um dia, e antes do limite")
    dados = {"codigo": codigo, "quando": quando.isoformat(), "limite": limite.isoformat(), "liberados": args.libera_repetido}
    dados |= {"rascunho": args.aceita_rascunho_720p, "palavras": args.ordem_do_dono}
    unico.abrir(codigo, lambda: None)
    destino = unico.PASTA / codigo / "agenda.json"
    if destino.exists():
        raise ErroDeEnvio("este conteúdo já foi agendado uma vez; não agendo de novo")
    acesso.gravar(destino, {**dados, "selo": selo(dados)})
    return quando, limite


def valendo(pasta):
    dados = json.loads((pasta / "agenda.json").read_text(encoding="utf-8"))
    if selo(dados) != dados["selo"] or dados["codigo"] != pasta.name:
        raise ErroDeEnvio("a agenda mudou depois de armada")
    if (pasta / "CANCELADO").exists():
        raise ErroDeEnvio("cancelado")
    return dados


def conferir_a_vez(pasta):
    dados, momento = valendo(pasta), agora()
    if momento < datetime.fromisoformat(dados["quando"]):
        raise ErroDeEnvio("ainda não é a hora marcada")
    if momento >= datetime.fromisoformat(dados["limite"]):
        raise ErroDeEnvio("passou do limite sem terminar; desisti")
    return dados


def no_canal(api, titulo):
    canal = envio.ler_canal(api)
    linhas = []
    for video in envio.com_o_titulo(api, canal, titulo):
        item = api.ler("videos", part="snippet,status,contentDetails", id=video)[0]
        situacao, detalhe = item["status"], item["contentDetails"]
        legendas = [faixa.get("status") for faixa in envio.legendas_do_idioma(api, video)]
        linhas.append(
            f"{envio.LINK}{video}: {situacao.get('privacyStatus')}, {situacao.get('uploadStatus')}, "
            f"publishAt {situacao.get('publishAt')}, duração {detalhe.get('duration')}, "
            f"capa própria {detalhe.get('hasCustomThumbnail')}, legenda {legendas}"
        )
    return linhas or ["nenhum vídeo novo com este título no canal"]


def horas(pasta):
    diarios = list((pasta / "diario" / "envios").glob("*.json"))
    dados = json.loads(diarios[0].read_text(encoding="utf-8")) if diarios else {}
    marcos = (("começou", "aberta_em"), ("terminou de subir", "subiu_em"))
    return [f"{nome} {nos_dois(datetime.fromisoformat(dados[campo]))}" for nome, campo in marcos if dados.get(campo)]


def encerrar(pasta, api, resultado):
    try:
        api.liberados = tuple(json.loads((pasta / "agenda.json").read_text(encoding="utf-8"))["liberados"])
        titulo = json.loads((pasta / "pacote.json").read_text(encoding="utf-8"))["titulo"]
        canal = no_canal(api, titulo)
    except (ErroDeEnvio, OSError, ValueError, KeyError, IndexError) as erro:
        canal = [f"não consegui ler o canal ({type(erro).__name__}); confira antes de qualquer coisa"]
    acesso.gravar(pasta / "fim.json", {"quando": agora().isoformat(), "linhas": [resultado, *horas(pasta), *canal, "Não repito este envio."]})
    return avisar(pasta)


def avisar(pasta):
    linhas = json.loads((pasta / "fim.json").read_text(encoding="utf-8"))["linhas"]
    if not (pasta / "avisado").exists() and mao.avisar("vídeo agendado: " + "\n".join(linhas)):
        (pasta / "avisado").touch()
    return linhas[0]


def tentar(pasta, api):
    pacote, conferir = unico.abrir(pasta.name, lambda: conferir_a_vez(pasta))
    conferir()
    dados = conferir_a_vez(pasta)
    api.vigiar(conferir).liberados = tuple(dados["liberados"])
    link, erros, espera = envio.enviar(api, pacote._replace(rascunho=dados["rascunho"], privado=True), pasta / "diario", 1)
    if not erros and not espera:
        erros = unico.problemas_da_duracao(api, link.removeprefix(envio.LINK), pacote.dados["duracao_s"])
    return erros, espera


def bater(pasta, api):
    if (pasta / "fim.json").exists():
        return avisar(pasta)
    try:
        dados = valendo(pasta)
        if agora() < datetime.fromisoformat(dados["quando"]):
            return f"espera {nos_dois(datetime.fromisoformat(dados['quando']))}"
        erros, espera = tentar(pasta, api)
    except FalhaPassageira as erro:
        return f"a próxima batida continua o mesmo envio: {erro}"
    except ErroDeEnvio as erro:
        return encerrar(pasta, api, f"PAROU: {erro}")
    if espera and not erros:
        return f"subiu; a próxima batida lê de novo: {'; '.join(espera)}"
    return encerrar(pasta, api, f"SUBIU, MAS NÃO CONFERE: {'; '.join(erros)}" if erros else "SUBIU e foi lido de volta igual, privado.")


def relogio(codigo, api):
    pasta = unico.PASTA / codigo
    if not (pasta / "agenda.json").exists():
        raise ErroDeEnvio(f"{codigo[:8]} não está agendado")
    with guarda.tranca(pasta):
        return f"{codigo[:8]}: {bater(pasta, api)}"


def comando_armar(args):
    codigo = unico.congelar(args.pacote, True, args.aceita_rascunho_720p)
    quando, limite = armar(codigo, args)
    return [f"armado {codigo}", f"sai {nos_dois(quando)}", f"desiste {nos_dois(limite)}", f"cancelar: touch {unico.PASTA / codigo / 'CANCELADO'}"]


def main(argv=None):
    parser = argparse.ArgumentParser(prog="python -m scripts.video.publicar.agenda", description="um envio privado com hora marcada")
    comandos = parser.add_subparsers(required=True)
    novo = comandos.add_parser("armar", help="guarda o conteúdo e a hora; o relógio do app envia")
    novo.add_argument("pacote")
    for nome in ("--quando", "--ate", "--ordem-do-dono"):
        novo.add_argument(nome, required=True)
    novo.add_argument("--libera-repetido", action="append", default=[], help="id de um vídeo que já está no canal com este título")
    novo.add_argument("--aceita-rascunho-720p", action="store_true")
    novo.set_defaults(funcao=comando_armar)
    batida = comandos.add_parser("relogio", help="uma batida de um envio")
    batida.add_argument("codigo")
    batida.set_defaults(funcao=lambda args: [relogio(args.codigo, unico.ApiComSim(acesso.Credencial()))])
    args = parser.parse_args(argv)
    try:
        sys.stdout.write("\n".join(args.funcao(args)) + "\n")
    except (ErroDeEnvio, OSError, ValueError) as erro:
        sys.exit(f"agenda: {erro}")


if __name__ == "__main__":
    main()
