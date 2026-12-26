import contextlib
import fcntl
import json
import subprocess
import sys
import threading
import time
import traceback
from datetime import datetime, timedelta
from math import ceil
from pathlib import Path

from scripts.coletor import guarda
from scripts.posts_x import checks, fila, mao, marcar, marcas_do_robo, midia, revisar, sonda_pc
from scripts.posts_x.veredito_do_robo import VALE_ESPERAR, veredito

ROBO = Path.home() / "video-dados" / "robo-pc"
SIMULADO = "robo-simulado"
ACEITA = "aceita.txt"
SEM_VIDEO = "o Robô ainda não posta vídeo"
TRAVA = "robo-pc.trava"
REGISTRO = "robo-pc.log"
PRAZO = timedelta(minutes=10)
INTERVALO = 20.0
NASCENDO = timedelta(seconds=40)
MONTANDO = timedelta(seconds=30)
LIMITE_DA_CHAMADA = 360
ANDANDO = ("esperando", "chamando")
RESERVADO = "PC ligado e desbloqueado nessa hora"
NAO_DISPAROU = "o servidor não disparou o robô no horário"
AVISAR_ANTES = timedelta(minutes=15)
PASSO_DO_RELOGIO = 15.0
MOSTRAR_A_CONTAGEM = 60
CAIU_ANTES = "o robô caiu antes de chegar ao seu PC"
LARGUE = "Largue o mouse: o robô começa depois de 1 min parado"
FAZENDO = "Montando no seu PC, costuma levar uns 3 min"
VEZ = threading.Lock()


def _agora():
    return datetime.now().astimezone()


def _robo(pasta):
    return ROBO if pasta.resolve() == fila.PASTA.resolve() else pasta / SIMULADO


def instalado(pasta):
    return (_robo(pasta) / "postar.py").exists()


def aceita_video(pasta):
    try:
        return "video" in (_robo(pasta) / ACEITA).read_text(encoding="utf-8").split()
    except (OSError, UnicodeDecodeError):
        return False


def sem_video(pasta, versao):
    return SEM_VIDEO if marcar.tem_video(versao) and not aceita_video(pasta) else ""


def _barrar_tipo(pasta, post):
    if midia.eh_artigo(post):
        raise revisar.Recusa(midia.ARTIGO_NAO_SAI)
    if sem_video(pasta, post["versoes"][-1]):
        raise revisar.Recusa(f"{SEM_VIDEO}. Escolha outro caminho. Nada foi enviado")


def _gravar(pasta, fichas):
    guarda.trocar(pasta / marcas_do_robo.ESTADO, json.dumps(fichas, ensure_ascii=False))


def _anotar(pasta, numero, **campos):
    with guarda.tranca(pasta):
        fichas = marcas_do_robo.ler(pasta)
        fichas[numero] = fichas.get(numero, {}) | campos | {"batida": _agora().isoformat()}
        _gravar(pasta, fichas)


@contextlib.contextmanager
def _trava(pasta, modo):
    with open(pasta / TRAVA, "a", encoding="utf-8") as trava:
        try:
            fcntl.flock(trava, modo | fcntl.LOCK_NB)
        except BlockingIOError:
            yield False
        else:
            yield True


def _anotar_se(pasta, numero, fases, **campos):
    with guarda.tranca(pasta):
        fichas = marcas_do_robo.ler(pasta)
        if fichas.get(numero, {}).get("fase") not in fases:
            return False
        fichas[numero] |= campos | {"batida": _agora().isoformat()}
        _gravar(pasta, fichas)
    return True


def _vivo(pasta):
    with _trava(pasta, fcntl.LOCK_SH) as ninguem:
        return not ninguem


def ver(pasta, numero):
    ficha = marcas_do_robo.ler(pasta).get(numero)
    if ficha and ficha["fase"] == "marcado" and marcas_do_robo.vencida(ficha, _agora()):
        return ficha | {"fase": "nao_saiu", "motivo": NAO_DISPAROU}
    if not ficha or ficha["fase"] not in ANDANDO or _vivo(pasta):
        return ficha
    if _agora() - datetime.fromisoformat(ficha["batida"]) < NASCENDO:
        return ficha
    ficha = marcas_do_robo.ler(pasta)[numero]
    if ficha["fase"] == "chamando":
        return ficha | {"fase": "duvida", "motivo": "o robô caiu no meio da montagem"}
    if ficha["fase"] == "esperando":
        return ficha | {"fase": "nao_saiu", "motivo": CAIU_ANTES}
    return ficha


def _em_fase(pasta, fases):
    return next((n for n in marcas_do_robo.ler(pasta) if ver(pasta, n)["fase"] in fases), None)


def prende(pasta, numero, fases):
    ficha = ver(pasta, numero)
    return bool(ficha) and ficha["fase"] in fases


def _ate(ficha):
    return f"{datetime.strptime(ficha['hora'], '%H:%M') + marcas_do_robo.TOLERANCIA:%H:%M}"


def _andando(ficha):
    if ficha["fase"] == "chamando":
        montando = _agora() - datetime.fromisoformat(ficha["chamada"]) >= MONTANDO
        return FAZENDO if montando else LARGUE
    if ficha.get("quando") and ficha.get("motivo"):
        return f"Esperando o seu PC: {ficha['motivo']}. Tento até {_ate(ficha)}"
    return LARGUE


def frase(ficha):
    fase = ficha["fase"]
    if fase in ANDANDO:
        return _andando(ficha)
    if fase == "saiu":
        return "Saiu"
    if fase == "duvida":
        return f"NÃO SEI: confira no X, não repita ({ficha['motivo']})"
    return f"Não saiu, porque {ficha['motivo']}"


def _cancelavel(ficha):
    return ficha["fase"] == "marcado" or (ficha["fase"] == "esperando" and bool(ficha.get("quando")))


def da_tela(pasta, numero, selo):
    ficha = ver(pasta, numero)
    if ficha and ficha["fase"] == "marcado":
        if ficha["selo"] == selo:
            return None
        ficha = ficha | {"fase": "nao_saiu", "motivo": "o post mudou depois que você marcou", "selo": selo}
    if not ficha or (ficha["fase"] == "nao_saiu" and ficha["selo"] != selo):
        return None
    campos = {"estado": ficha["fase"], "andando": ficha["fase"] in ANDANDO, "frase": frase(ficha)}
    campos |= {"cancelavel": _cancelavel(ficha)}
    return campos | {"links": ficha.get("links", []), "quando": ficha["batida"]}


def _segura(pasta, numero, ficha):
    versao = revisar._achar(revisar.ler(pasta), numero)["versoes"][-1]
    return sem_video(pasta, versao) or _barra_mudou(pasta, numero, ficha)


def agenda(pasta, numero, selo):
    ficha = ver(pasta, numero)
    if not ficha or ficha["fase"] != "marcado" or ficha["selo"] != selo:
        return None
    falta = max(ceil((datetime.fromisoformat(ficha["quando"]) - _agora()).total_seconds() / 60), 0)
    campos = {"estado": "marcado", "dia": ficha["dia"], "hora": ficha["hora"], "total": ficha["partes"]}
    campos |= {"em_min": falta if falta <= MOSTRAR_A_CONTAGEM else None, "aviso": ficha.get("falta", "")}
    return campos | {"no_ar": 0, "links": [], "sai_sozinho": True, "segura": _segura(pasta, numero, ficha)}


def _anular(pasta, pedido):
    if pedido:
        estado = fila.ler(pasta)
        marcar._lembrar_pedido(estado, pedido)
        fila.gravar(estado, pasta)


def cancelar(pasta, numero, anula=None):
    with VEZ, guarda.tranca(pasta):
        _anular(pasta, anula)
        fichas = marcas_do_robo.ler(pasta)
        ficha = fichas.get(numero)
        if not ficha or ficha["fase"] not in ("marcado", *ANDANDO):
            return False
        if not _cancelavel(ficha):
            raise revisar.Recusa("o robô já está postando: não dá mais para cancelar")
        _anular(pasta, ficha.get("pedido"))
        del fichas[numero]
        _gravar(pasta, fichas)
    return True


def marcada(pasta, numero):
    return numero in marcas_do_robo.marcadas(pasta)


def sondar(pasta):
    if _robo(pasta) == ROBO:
        return sonda_pc.motivo()
    arquivo = pasta / SIMULADO / "sonda.txt"
    return arquivo.read_text(encoding="utf-8").strip() if arquivo.exists() else ""


def _chamar(pasta, numero, selo):
    comando = [sys.executable, "-I", "-B", str(_robo(pasta) / "postar.py"), numero, selo]
    try:
        feito = subprocess.run(comando, capture_output=True, text=True, timeout=LIMITE_DA_CHAMADA, check=False)
    except (OSError, subprocess.TimeoutExpired):
        return "duvida", "o robô não respondeu a tempo", []
    with open(pasta / REGISTRO, "a", encoding="utf-8") as registro:
        registro.write(f"{_agora().isoformat()} {numero}\n{feito.stdout}{feito.stderr}\n")
    return veredito(feito.stdout)


def _barra_mudou(pasta, numero, ficha):
    try:
        barra = revisar.selo_da_barra(pasta, numero)
    except (OSError, ValueError):
        return "não consegui ler as suas anotações da barra"
    return "" if barra == ficha.get("barra") else "você anotou na barra depois do seu sim"


def _impedido(pasta, numero, ficha):
    if (pasta / "PARAR").exists() or (pasta / "PARADO-site").exists():
        return "o botão de parar está ligado"
    if fila.com(fila.ler(pasta), "duvida") or _em_fase(pasta, ("duvida",)):
        return "há um post em dúvida, e nada sai até a gente conferir"
    post = revisar._achar(revisar.ler(pasta), numero)
    if post["estado"] in ("recusado", "mudando") or marcar.selo_da_tela(pasta, post["versoes"][-1]) != ficha["selo"]:
        return "o post mudou depois do seu toque"
    return sem_video(pasta, post["versoes"][-1]) or _barra_mudou(pasta, numero, ficha)


def _ainda_nao(pasta):
    if checks.saiu_perto(checks.de_agora(pasta, fila.ler(pasta)), _agora()):
        return "outro post saiu há menos de 30 minutos"
    return sondar(pasta)


def _uma_vez(pasta, numero, ficha):
    motivo = _impedido(pasta, numero, ficha)
    if motivo:
        return ("nao_saiu", motivo, []), ""
    falta = _ainda_nao(pasta) if ficha.get("quando") else ""
    if falta:
        return None, falta
    if not _anotar_se(pasta, numero, ("esperando",), fase="chamando", chamada=_agora().isoformat()):
        return None, ""
    fase, motivo, links = _chamar(pasta, numero, ficha["selo_robo"])
    if fase != "esperar" and not (ficha.get("quando") and motivo in VALE_ESPERAR):
        return (fase, motivo, links), ""
    _anotar(pasta, numero, fase="esperando")
    return None, motivo


def _limite(ficha, prazo):
    if ficha.get("quando"):
        return datetime.fromisoformat(ficha["quando"]) + marcas_do_robo.TOLERANCIA
    return datetime.fromisoformat(ficha["desde"]) + prazo


def _desisti(ficha, falta):
    if ficha.get("quando"):
        return f"o seu PC não ficou pronto em 20 minutos ({falta})"
    return "o PC não ficou parado em 10 minutos"


def _tentar(pasta, numero, prazo, intervalo):
    motivo = "" if marcas_do_robo.ler(pasta)[numero].get("quando") else sondar(pasta)
    if motivo:
        return "nao_saiu", motivo, []
    while True:
        ficha = marcas_do_robo.ler(pasta).get(numero)
        if not ficha or ficha["fase"] != "esperando":
            return None
        fim, falta = _uma_vez(pasta, numero, ficha)
        if fim:
            return fim
        if _agora() + timedelta(seconds=intervalo) >= _limite(ficha, prazo):
            return "nao_saiu", _desisti(ficha, falta), []
        _anotar_se(pasta, numero, ("esperando",), motivo=falta)
        time.sleep(intervalo)


def _pegar_a_vez(pasta, trava):
    for _ in range(50):
        try:
            fcntl.flock(trava, fcntl.LOCK_EX | fcntl.LOCK_NB)
            return True
        except BlockingIOError:
            time.sleep(0.1)
    return False


def _avisar(pasta, mensagem):
    if _robo(pasta) == ROBO:
        mao.avisar(mensagem)


def _contar_o_fim(pasta, numero):
    ficha = marcas_do_robo.ler(pasta)[numero]
    alerta = "" if ficha["fase"] == "saiu" else "AVISE O DONO: "
    _avisar(pasta, f"x-posts: {alerta}ROBÔ do PC, {numero}: {frase(ficha)} {' '.join(ficha.get('links', []))}")


def rodar(pasta, numero, prazo=PRAZO, intervalo=INTERVALO):
    with open(pasta / TRAVA, "a", encoding="utf-8") as trava:
        ficha = _pegar_a_vez(pasta, trava) and marcas_do_robo.ler(pasta).get(numero)
        if not ficha or ficha["fase"] != "esperando":
            return
        tarde = _agora() - datetime.fromisoformat(ficha["batida"]) >= NASCENDO
        fim = ("nao_saiu", CAIU_ANTES, []) if tarde else _tentar(pasta, numero, prazo, intervalo)
        if not fim:
            return
        fase, motivo, links = fim
        if not _anotar_se(pasta, numero, ANDANDO, fase=fase, motivo=motivo, links=links):
            return
    _contar_o_fim(pasta, numero)


def _disparar(pasta, numero):
    with VEZ:
        ficha = marcas_do_robo.ler(pasta).get(numero)
        if not ficha or ficha["fase"] != "marcado":
            return
        if marcas_do_robo.vencida(ficha, _agora()):
            if _anotar_se(pasta, numero, ("marcado",), fase="nao_saiu", motivo=NAO_DISPAROU):
                _contar_o_fim(pasta, numero)
            return
        if _em_fase(pasta, ANDANDO):
            return
        if _anotar_se(pasta, numero, ("marcado",), fase="esperando", desde=_agora().isoformat(), motivo="") and not lancar(pasta, numero):
            _anotar(pasta, numero, fase="nao_saiu", motivo="não consegui ligar o robô na VPS")
            _contar_o_fim(pasta, numero)


def _conferir_o_pc(pasta, numero, ficha, falta):
    etapa = "perto" if falta <= AVISAR_ANTES else "reserva"
    if ficha.get("sondado") in (etapa, "perto"):
        return
    motivo = sondar(pasta)
    if _anotar_se(pasta, numero, ("marcado",), sondado=etapa, falta=motivo) and motivo and etapa == "perto":
        _avisar(pasta, f"x-posts: AVISE O DONO: o post {numero} está reservado para {ficha['hora']} (hora dele) no robô e o PC não está pronto: {motivo}")


def _vigiar_um(pasta, numero):
    ficha = marcas_do_robo.ler(pasta).get(numero)
    if not ficha or not ficha.get("quando"):
        return
    if ficha["fase"] == "marcado":
        falta = datetime.fromisoformat(ficha["quando"]) - _agora()
        if falta <= timedelta(0):
            _disparar(pasta, numero)
        else:
            _conferir_o_pc(pasta, numero, ficha, falta)
    elif ficha["fase"] in ANDANDO:
        visto = ver(pasta, numero)
        if visto["fase"] not in ANDANDO and _anotar_se(pasta, numero, (ficha["fase"],), fase=visto["fase"], motivo=visto["motivo"]):
            _contar_o_fim(pasta, numero)


def vigiar(pasta):
    for numero in marcas_do_robo.ler(pasta):
        _vigiar_um(pasta, numero)


def relogio(pasta, passo=PASSO_DO_RELOGIO):
    while True:
        try:
            vigiar(pasta)
        except Exception:
            traceback.print_exc()
        time.sleep(passo)


def lancar(pasta, numero):
    raiz = Path(__file__).resolve().parents[2]
    comando = ["systemd-run", "--user", "--collect", "--quiet", f"--unit=robo-pc-{time.time_ns()}", f"--working-directory={raiz}"]
    comando += [sys.executable, "-B", "-m", "scripts.posts_x.robo_pc", str(pasta.resolve()), numero]
    try:
        return subprocess.run(comando, check=False, timeout=30).returncode == 0
    except subprocess.TimeoutExpired:
        return True
    except OSError:
        return False


def _selo_do_robo(pasta, numero):
    comando = [sys.executable, "-I", "-B", str(_robo(pasta) / "partes.py"), numero]
    try:
        return subprocess.run(comando, capture_output=True, text=True, timeout=30, check=True).stdout.split()[0]
    except (OSError, IndexError, subprocess.SubprocessError) as erro:
        raise revisar.Recusa("não consegui preparar o post para o robô. Nada foi enviado") from erro


def _livre(pasta, numero):
    if fila.com(fila.ler(pasta), "duvida") or _em_fase(pasta, ("duvida",)):
        raise revisar.Recusa("há um post em dúvida: nada sai pelo robô até a gente conferir")
    if _em_fase(pasta, ANDANDO):
        raise revisar.Recusa("o robô está ocupado com outro post: espere ele terminar")
    if prende(pasta, numero, ("saiu",)):
        raise revisar.Recusa("este post já saiu")
    if numero in marcar.abertos_a_mao(pasta):
        raise revisar.Recusa("você abriu o X para postar este à mão: diga se postou ou libere")


def _conferir_post(pasta, numero, pedido):
    post = revisar._achar(revisar.ler(pasta), numero)
    if post["estado"] not in ("aprovado", "para revisar"):
        raise revisar.Recusa("este post não está aprovado, ou já saiu")
    _barrar_tipo(pasta, post)
    marcar._conferir_tela(pasta, post["versoes"][-1], pedido["selo"])
    checks.barrar(pasta, numero, pedido.get("ciente") is True)
    return post


def _aprovar(pasta, numero, pedido, post):
    if post["estado"] == "para revisar":
        revisar.agir(pasta, "aprovar", {"id": numero, "versao": pedido.get("versao")})
    selo_robo = _selo_do_robo(pasta, numero)
    marcar._conferir_tela(pasta, revisar._achar(revisar.ler(pasta), numero)["versoes"][-1], pedido["selo"])
    return selo_robo


def _abrir(pasta, numero, pedido):
    _livre(pasta, numero)
    post = _conferir_post(pasta, numero, pedido)
    vista = checks.de_agora(pasta, fila.ler(pasta))
    vaga = checks.vaga(vista, numero, len(marcar.partes_de(post["versoes"][-1])))
    if not vaga["agora"]:
        raise revisar.Recusa(f"há outro post perto demais (30 minutos entre eles). Toque de novo às {vaga['hora']}")
    selo_robo = _aprovar(pasta, numero, pedido, post)
    ficha = {"fase": "esperando", "selo": pedido["selo"], "selo_robo": selo_robo, "desde": _agora().isoformat()}
    ficha |= {"barra": revisar.selo_da_barra(pasta, numero), "pedido": None}
    _anotar(pasta, numero, **ficha, quando=None, motivo="", links=[])
    if not lancar(pasta, numero):
        _anotar(pasta, numero, fase="nao_saiu", motivo="não consegui ligar o robô na VPS")
        raise revisar.Recusa("não consegui ligar o robô na VPS. Nada foi enviado")


def _marcar_hora(pasta, numero, pedido):
    anterior, uid = marcas_do_robo.ler(pasta).get(numero, {}), pedido.get("pedido")
    if uid and anterior.get("pedido") == uid:
        return
    if uid and uid in fila.ler(pasta).get("toques_vistos", []):
        raise revisar.Recusa("esse pedido é antigo: você já trocou a hora ou cancelou. Nada mudou")
    quando = marcar.momento_escolhido(pasta, pedido.get("dia"), pedido.get("hora"))
    if prende(pasta, numero, (*ANDANDO, "saiu", "duvida")):
        raise revisar.Recusa("o robô já está com este post, ou ele já saiu")
    if numero in marcar.abertos_a_mao(pasta):
        raise revisar.Recusa("você abriu o X para postar este à mão: diga se postou ou libere")
    post = _conferir_post(pasta, numero, pedido)
    partes = len(marcar.partes_de(post["versoes"][-1]))
    if not checks.cabe(checks.de_agora(pasta, fila.ler(pasta)), numero, partes, quando):
        raise revisar.Recusa("esse horário não dá: outro post a menos de 30 minutos, ou o dia já está cheio")
    selo_robo = _aprovar(pasta, numero, pedido, post)
    marcar.tirar(pasta, numero)
    with guarda.tranca(pasta):
        _anular(pasta, anterior.get("pedido"))
    ficha = {"barra": revisar.selo_da_barra(pasta, numero), "pedido": uid, "fase": "marcado", "selo": pedido["selo"], "selo_robo": selo_robo, "quando": quando.isoformat()}
    ficha |= {"dia": pedido["dia"], "hora": pedido["hora"], "partes": partes}
    _anotar(pasta, numero, **ficha, motivo="", links=[], sondado=None, falta="")


def pelo_app(pasta, acao, pedido):
    numero = pedido.get("id")
    if not pedido.get("selo"):
        raise revisar.Recusa("pedido ilegível")
    if acao == "agendar":
        with VEZ:
            _marcar_hora(pasta, numero, pedido)
        return {"aviso": RESERVADO}, f"x-posts: o dono RESERVOU {numero} para {pedido['dia']} {pedido['hora']} pelo robô do PC"
    resposta = {"publicado": False, "links": [], "aviso": LARGUE}
    with VEZ:
        if prende(pasta, numero, ANDANDO):
            return resposta, ""
        _abrir(pasta, numero, pedido)
    return resposta, f"x-posts: o dono mandou POSTAR AGORA {numero} pelo robô do PC"


if __name__ == "__main__":
    rodar(Path(sys.argv[1]), sys.argv[2])
