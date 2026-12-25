import contextlib
import fcntl
import json
import re
import subprocess
import sys
import threading
import time
from datetime import datetime, timedelta
from pathlib import Path

from scripts.coletor import guarda
from scripts.posts_x import checks, fila, mao, marcar, revisar, sonda_pc

ROBO = Path.home() / "video-dados" / "robo-pc"
SIMULADO = "robo-simulado"
ESTADO = "robo-pc.json"
TRAVA = "robo-pc.trava"
REGISTRO = "robo-pc.log"
PRAZO = timedelta(minutes=10)
INTERVALO = 20.0
NASCENDO = timedelta(seconds=40)
MONTANDO = timedelta(seconds=30)
LIMITE_DA_CHAMADA = 360
ANDANDO = ("esperando", "chamando")
NADA_FEITO = "nao cliquei; tirei a anotacao"
CAIU_ANTES = "o robô caiu antes de chegar ao seu PC"
LARGUE = "Largue o mouse: o robô começa depois de 1 min parado"
FAZENDO = "Montando no seu PC, costuma levar uns 3 min"
LINK = r"https://x\.com/fromvinicius/status/\d+"
RECUSAS = (
    ("o selo aprovado nao bate", "nao_saiu", "o post mudou depois do seu toque"),
    ("ha PARA", "nao_saiu", "o botão de parar está ligado"),
    ("ja houve uma tentativa", "duvida", "o robô já tentou este post antes"),
    ("ja consta no saiu", "duvida", "consta que este post já saiu"),
    ("o X esta aberto", "nao_saiu", "você abriu o X para postar este à mão"),
    (r"o \S+ tem entrada na fila", "nao_saiu", "este post está na fila da API"),
)
PARADAS = (
    ("PAREI: ele mexeu no PC", "você mexeu no PC enquanto o robô montava"),
    ("PAREI: janelas do alvo", "não achei a janela do X no Opera do seu PC"),
)
VEZ = threading.Lock()


def _agora():
    return datetime.now().astimezone()


def _robo(pasta):
    return ROBO if pasta.resolve() == fila.PASTA.resolve() else pasta / SIMULADO


def instalado(pasta):
    return (_robo(pasta) / "postar.py").exists()


def _todas(pasta):
    arquivo = pasta / ESTADO
    return json.loads(arquivo.read_text(encoding="utf-8")) if arquivo.exists() else {}


def _anotar(pasta, numero, **campos):
    with guarda.tranca(pasta):
        fichas = _todas(pasta)
        fichas[numero] = fichas.get(numero, {}) | campos | {"batida": _agora().isoformat()}
        guarda.trocar(pasta / ESTADO, json.dumps(fichas, ensure_ascii=False))


@contextlib.contextmanager
def _trava(pasta, modo):
    with open(pasta / TRAVA, "a", encoding="utf-8") as trava:
        try:
            fcntl.flock(trava, modo | fcntl.LOCK_NB)
        except BlockingIOError:
            yield False
        else:
            yield True


def _vivo(pasta):
    with _trava(pasta, fcntl.LOCK_SH) as ninguem:
        return not ninguem


def ver(pasta, numero):
    ficha = _todas(pasta).get(numero)
    if not ficha or ficha["fase"] not in ANDANDO or _vivo(pasta):
        return ficha
    if _agora() - datetime.fromisoformat(ficha["batida"]) < NASCENDO:
        return ficha
    ficha = _todas(pasta)[numero]
    if ficha["fase"] == "chamando":
        return ficha | {"fase": "duvida", "motivo": "o robô caiu no meio da montagem"}
    if ficha["fase"] == "esperando":
        return ficha | {"fase": "nao_saiu", "motivo": CAIU_ANTES}
    return ficha


def _em_fase(pasta, fases):
    return next((n for n in _todas(pasta) if ver(pasta, n)["fase"] in fases), None)


def prende(pasta, numero, fases):
    ficha = ver(pasta, numero)
    return bool(ficha) and ficha["fase"] in fases


def frase(ficha):
    fase = ficha["fase"]
    if fase == "chamando" and _agora() - datetime.fromisoformat(ficha["chamada"]) >= MONTANDO:
        return FAZENDO
    if fase in ANDANDO:
        return LARGUE
    if fase == "saiu":
        return "Saiu"
    if fase == "duvida":
        return f"NÃO SEI: confira no X, não repita ({ficha['motivo']})"
    return f"Não saiu, porque {ficha['motivo']}"


def da_tela(pasta, numero, selo):
    ficha = ver(pasta, numero)
    if not ficha or (ficha["fase"] == "nao_saiu" and ficha["selo"] != selo):
        return None
    campos = {"estado": ficha["fase"], "andando": ficha["fase"] in ANDANDO, "frase": frase(ficha)}
    return campos | {"links": ficha.get("links", []), "quando": ficha["batida"]}


def sondar(pasta):
    if _robo(pasta) == ROBO:
        return sonda_pc.motivo()
    arquivo = pasta / SIMULADO / "sonda.txt"
    return arquivo.read_text(encoding="utf-8").strip() if arquivo.exists() else ""


def _sem_clique(linhas):
    dito = next((n for n in linhas if n.startswith(("ESPERA:", "PAREI:"))), "")
    if dito.startswith("ESPERA:"):
        return "esperar", "você estava usando o PC", []
    conhecido = next((frase for comeco, frase in PARADAS if dito.startswith(comeco)), "")
    return "nao_saiu", conhecido or f"o robô parou antes de clicar: {dito or 'sem dizer por quê'}", []


def veredito(saida):
    linhas = [n.strip() for n in saida.splitlines() if n.strip()]
    fim = linhas[-1] if linhas else ""
    if fim.startswith("SAIU:"):
        return "saiu", "", re.findall(LINK, fim)
    if "CLIQUE" in linhas:
        return "duvida", "o robô clicou e não conseguiu confirmar", []
    if fim == NADA_FEITO:
        return _sem_clique(linhas)
    sabida = next(((fase, motivo, []) for padrao, fase, motivo in RECUSAS if re.match(padrao, fim)), None)
    return sabida or ("duvida", "o robô não respondeu direito", [])


def _chamar(pasta, numero, selo):
    comando = [sys.executable, "-I", "-B", str(_robo(pasta) / "postar.py"), numero, selo]
    try:
        feito = subprocess.run(comando, capture_output=True, text=True, timeout=LIMITE_DA_CHAMADA, check=False)
    except (OSError, subprocess.TimeoutExpired):
        return "duvida", "o robô não respondeu a tempo", []
    with open(pasta / REGISTRO, "a", encoding="utf-8") as registro:
        registro.write(f"{_agora().isoformat()} {numero}\n{feito.stdout}{feito.stderr}\n")
    return veredito(feito.stdout)


def _impedido(pasta, numero, ficha):
    if (pasta / "PARAR").exists() or (pasta / "PARADO-site").exists():
        return "o botão de parar está ligado"
    post = revisar._achar(revisar.ler(pasta), numero)
    if post["estado"] in ("recusado", "mudando") or marcar.selo_da_tela(pasta, post["versoes"][-1]) != ficha["selo"]:
        return "o post mudou depois do seu toque"
    return ""


def _tentar(pasta, numero, prazo, intervalo):
    motivo = sondar(pasta)
    if motivo:
        return "nao_saiu", motivo, []
    ficha = _todas(pasta)[numero]
    limite = datetime.fromisoformat(ficha["desde"]) + prazo
    while True:
        motivo = _impedido(pasta, numero, ficha)
        if motivo:
            return "nao_saiu", motivo, []
        _anotar(pasta, numero, fase="chamando", chamada=_agora().isoformat())
        fase, motivo, links = _chamar(pasta, numero, ficha["selo_robo"])
        if fase != "esperar":
            return fase, motivo, links
        _anotar(pasta, numero, fase="esperando")
        if _agora() + timedelta(seconds=intervalo) >= limite:
            return "nao_saiu", "o PC não ficou parado em 10 minutos", []
        time.sleep(intervalo)


def _pegar_a_vez(pasta, trava):
    for _ in range(50):
        try:
            fcntl.flock(trava, fcntl.LOCK_EX | fcntl.LOCK_NB)
            return True
        except BlockingIOError:
            time.sleep(0.1)
    return False


def rodar(pasta, numero, prazo=PRAZO, intervalo=INTERVALO):
    with open(pasta / TRAVA, "a", encoding="utf-8") as trava:
        ficha = _pegar_a_vez(pasta, trava) and _todas(pasta).get(numero)
        if not ficha or ficha["fase"] != "esperando":
            return
        tarde = _agora() - datetime.fromisoformat(ficha["batida"]) >= NASCENDO
        fase, motivo, links = ("nao_saiu", CAIU_ANTES, []) if tarde else _tentar(pasta, numero, prazo, intervalo)
        _anotar(pasta, numero, fase=fase, motivo=motivo, links=links)
    if _robo(pasta) == ROBO:
        mao.avisar(f"x-posts: ROBÔ do PC, {numero}: {frase(_todas(pasta)[numero])} {' '.join(links)}")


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


def _conferir_pedido(pasta, numero, pedido):
    post = revisar._achar(revisar.ler(pasta), numero)
    if post["estado"] not in ("aprovado", "para revisar"):
        raise revisar.Recusa("este post não está aprovado, ou já saiu")
    marcar._conferir_tela(pasta, post["versoes"][-1], pedido["selo"])
    checks.barrar(pasta, numero, pedido.get("ciente") is True)
    vista = checks.de_agora(pasta, fila.ler(pasta))
    vaga = checks.vaga(vista, numero, len(marcar.partes_de(post["versoes"][-1])))
    if not vaga["agora"]:
        raise revisar.Recusa(f"há outro post perto demais (30 minutos entre eles). Toque de novo às {vaga['hora']}")
    return post["estado"]


def _abrir(pasta, numero, pedido):
    _livre(pasta, numero)
    if _conferir_pedido(pasta, numero, pedido) == "para revisar":
        revisar.agir(pasta, "aprovar", {"id": numero, "versao": pedido.get("versao")})
    selo_robo = _selo_do_robo(pasta, numero)
    marcar._conferir_tela(pasta, revisar._achar(revisar.ler(pasta), numero)["versoes"][-1], pedido["selo"])
    ficha = {"fase": "esperando", "selo": pedido["selo"], "selo_robo": selo_robo, "desde": _agora().isoformat()}
    _anotar(pasta, numero, **ficha, motivo="", links=[])
    if not lancar(pasta, numero):
        _anotar(pasta, numero, fase="nao_saiu", motivo="não consegui ligar o robô na VPS")
        raise revisar.Recusa("não consegui ligar o robô na VPS. Nada foi enviado")


def pelo_app(pasta, acao, pedido):
    numero = pedido.get("id")
    if acao != "agora":
        raise revisar.Recusa("hora marcada com o Robô: ainda não")
    if not pedido.get("selo"):
        raise revisar.Recusa("pedido ilegível")
    resposta = {"publicado": False, "links": [], "aviso": LARGUE}
    with VEZ:
        if prende(pasta, numero, ANDANDO):
            return resposta, ""
        _abrir(pasta, numero, pedido)
    return resposta, f"x-posts: o dono mandou POSTAR AGORA {numero} pelo robô do PC"


if __name__ == "__main__":
    rodar(Path(sys.argv[1]), sys.argv[2])
