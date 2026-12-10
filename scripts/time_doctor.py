import concurrent.futures
import json
import os
import re
import shutil
import subprocess

Fail = None
crew = None

LIMITE_DO_COMANDO = 60
ALCANCE_DO_MAC = "ssh -o BatchMode=yes -o ConnectTimeout=10 %s true"
PACOTE_DO_BRIDGE = "pi-claude-bridge"
VERSAO_DO_PI = re.compile(r'PI_VERSION="\$\{PI_VERSION:-([^}"]+)\}"')
TABELA_TOML = re.compile(r"^\s*\[([^\[\]]+)\]\s*(#.*)?$")
CHAVE_DO_RESTORE = re.compile(r"^\s*resume_agents_on_restore\s*=\s*(\w+)")


def certo(coisa, estado):
    return dict(coisa=coisa, ok=True, estado=estado)


def falha(coisa, estado, conserto):
    return dict(coisa=coisa, ok=False, estado=estado, conserto=conserto)


def decimal(valor):
    return ("%.1f" % valor).replace(".", ",")


def rodar(argv):
    try:
        feito = subprocess.run(argv, capture_output=True, text=True, encoding="utf-8", errors="replace", stdin=subprocess.DEVNULL,
                               timeout=LIMITE_DO_COMANDO, creationflags=0x08000000 if os.name == "nt" else 0)
    except (OSError, subprocess.TimeoutExpired) as e:
        raise Fail("doctor", "%s: %s" % (os.path.basename(argv[0]), e)) from e
    if feito.returncode != 0:
        raise Fail("doctor", (feito.stderr or feito.stdout).strip() or "exit %d" % feito.returncode)
    return feito.stdout


def ultima_linha(texto):
    linhas = [linha.strip() for linha in texto.splitlines() if linha.strip()]
    return linhas[-1] if linhas else ""


def recursos():
    return crew.module("time_recursos")


def aqui():
    return recursos().aqui()


def ler_a_maquina():
    maquina = aqui()
    if maquina is None:
        raise Fail("doctor", "esta máquina não é o PC, a VPS nem o Mac")
    return recursos().MEDIDORES[maquina](recursos().ler(maquina))


def sem_leitura(coisa, erro):
    return falha(coisa, "não consegui ler: %s" % erro, "rode `python scripts/time_cli.py recursos` e leia o erro dele")


def disco(medida, erro):
    if erro:
        return sem_leitura("disco", erro)
    minimo, livre = recursos().DISCO_MINIMO_GB[0], medida["disco_livre_gb"]
    estado = "%s GB livres (mínimo %d)" % (decimal(livre), minimo)
    if livre < minimo:
        return falha("disco", estado, "libere espaço: feche os Workers mesclados (`python scripts/time_cli.py close <nome>`) e apague worktrees e caches velhos")
    return certo("disco", estado)


def memoria(medida, erro):
    if erro:
        return sem_leitura("memória", erro)
    minimo = recursos().MEMORIA_MINIMA_GB_POR_MAQUINA.get(aqui(), recursos().MEMORIA_MINIMA_GB)[0]
    livre = medida["livre_mb"] / 1024
    estado = "%s GB livres (mínimo %d)" % (decimal(livre), minimo)
    if livre < minimo:
        return falha("memória", estado, "feche Workers ociosos (`python scripts/time_cli.py close <nome>`) ou programas que não estão em uso")
    return certo("memória", estado)


def alcancar(maquina):
    hospedeiros = recursos().HOSPEDEIRO
    remoto = crew.module("time_remote")
    if maquina == "mac" and aqui() != "vps":
        return remoto.ssh(hospedeiros["vps"], ALCANCE_DO_MAC % hospedeiros["mac"], "doctor")
    return remoto.ssh(hospedeiros[maquina], "true", "doctor")


def alcancavel(maquina, conserto):
    nome = recursos().NOMES[maquina]
    if aqui() == maquina:
        return certo(nome, "é esta máquina")
    try:
        alcancar(maquina)
    except (Fail, OSError) as e:
        return falha(nome, "fora de alcance: %s" % getattr(e, "error", e), conserto)
    return certo(nome, "alcançável por ssh")


def vps():
    return alcancavel("vps", "confira o Tailscale aqui e na VPS e teste com `ssh vps true`")


def mac():
    return alcancavel("mac", "ligue o Mac (e o Tailscale nele) e teste da VPS com `ssh fm-mac true`")


def vigia():
    if crew.watcher_alive():
        return certo("Vigia", "vivo")
    abertos = [m["name"] for m in crew.workers()] + crew.module("time_frota").abertos_nas_maquinas()
    if not abertos:
        return certo("Vigia", "parado, sem Worker aberto (o spawn o liga)")
    return falha("Vigia", "parado, com %d Worker(s) aberto(s): %s" % (len(abertos), ", ".join(abertos)), "rode `python scripts/time_cli.py guard`")


def config_do_herdr():
    if os.environ.get("HERDR_CONFIG_PATH"):
        return os.environ["HERDR_CONFIG_PATH"]
    if os.name == "nt":
        return os.path.join(os.environ.get("APPDATA", ""), "herdr", "config.toml")
    return os.path.join(os.path.expanduser("~"), ".config", "herdr", "config.toml")


def restore_ligado(texto):
    tabela, valor = None, "true"
    for linha in texto.splitlines():
        cabecalho = TABELA_TOML.match(linha)
        if cabecalho:
            tabela = cabecalho.group(1).strip()
        chave = CHAVE_DO_RESTORE.match(linha)
        if chave and tabela == "session":
            valor = chave.group(1)
    return valor != "false"


def herdr():
    caminho = config_do_herdr()
    conserto = "ponha `resume_agents_on_restore = false` na seção `[session]` de %s e rode `herdr server reload-config`" % crew.posix(caminho)
    if not os.path.exists(caminho):
        return falha("Herdr", "restore de agentes ligado (o padrão): %s não existe" % crew.posix(caminho), conserto)
    if restore_ligado(crew.file_text(caminho)):
        return falha("Herdr", "restore de agentes ligado em %s" % crew.posix(caminho), conserto)
    return certo("Herdr", "restore de agentes desligado")


def lavishes():
    achados = []
    for pasta in os.environ.get("PATH", "").split(os.pathsep):
        caminho = shutil.which("lavish-axi", path=pasta) if pasta else None
        if caminho and os.path.normcase(os.path.realpath(caminho)) not in [os.path.normcase(os.path.realpath(a)) for a in achados]:
            achados.append(caminho)
    return achados


def lavish():
    versao = crew.module("time_mesa").VERSAO_DO_LAVISH
    instalar = "`npm install -g lavish-axi@%s` (na VPS, o `scripts/vps-setup.sh`)" % versao
    achados = lavishes()
    if not achados:
        return falha("lavish-axi", "não está no PATH (o Vigia cai no npx, de 2 a 3 s por chamada)", instalar)
    if len(achados) > 1:
        lista = ", ".join(crew.posix(a) for a in achados)
        return falha("lavish-axi", "%d no PATH: %s (vale o primeiro)" % (len(achados), lista), "deixe só um: tire do PATH a pasta dos outros ou remova-os")
    try:
        lida = ultima_linha(rodar([achados[0], "--version"]))
    except Fail as e:
        return falha("lavish-axi", "não responde a --version: %s" % e.error, instalar)
    if lida != versao:
        return falha("lavish-axi", "versão %s; a Mesa pede %s" % (lida, versao), instalar)
    return certo("lavish-axi", "um só, versão %s" % versao)


def versao_esperada_do_pi():
    achada = VERSAO_DO_PI.search(crew.file_text(os.path.join(crew.ROOT, "scripts", "vps-setup.sh")))
    return achada.group(1) if achada else None


def pi():
    esperada = versao_esperada_do_pi()
    instalar = "`npm install -g @earendil-works/pi-coding-agent@%s` (na VPS, o `scripts/vps-setup.sh`)" % esperada
    executavel = shutil.which("pi")
    if not executavel:
        return falha("Pi", "não está no PATH", instalar)
    try:
        lida = ultima_linha(rodar([executavel, "--version"]))
    except Fail as e:
        return falha("Pi", "não responde a --version: %s" % e.error, instalar)
    if lida != esperada:
        return falha("Pi", "versão %s; o `scripts/vps-setup.sh` fixa %s" % (lida, esperada), instalar)
    return certo("Pi", "versão %s" % lida)


def pasta_do_bridge(listagem):
    for linha in listagem.splitlines():
        caminho = linha.strip()
        if PACOTE_DO_BRIDGE in caminho and os.path.isfile(os.path.join(caminho, "package.json")):
            return caminho
    return None


def bridge():
    instalar = "`pi install npm:%s`" % PACOTE_DO_BRIDGE
    executavel = shutil.which("pi")
    if not executavel:
        return falha("bridge", "sem o Pi no PATH, não há onde procurar", instalar)
    try:
        pasta = pasta_do_bridge(rodar([executavel, "list"]))
    except Fail as e:
        return falha("bridge", "`pi list` falhou: %s" % e.error, instalar)
    if not pasta:
        return falha("bridge", "%s não está instalado no Pi" % PACOTE_DO_BRIDGE, instalar)
    try:
        versao = json.loads(crew.file_text(os.path.join(pasta, "package.json")) or "{}").get("version")
    except ValueError:
        versao = None
    return certo("bridge", "%s %s" % (PACOTE_DO_BRIDGE, versao or "sem versão no package.json"))


def lendo_a_maquina():
    try:
        return ler_a_maquina(), None
    except (Fail, OSError, ValueError, KeyError, IndexError, TypeError, AttributeError) as e:
        return None, getattr(e, "error", str(e))


def linha(verificacao):
    texto = "%s %s: %s" % ("ok   " if verificacao["ok"] else "FALHA", verificacao["coisa"], verificacao["estado"])
    return texto if verificacao["ok"] else "%s → %s" % (texto, verificacao["conserto"])


def comando(a):
    with concurrent.futures.ThreadPoolExecutor(8) as pool:
        leitura = pool.submit(lendo_a_maquina)
        outras = [pool.submit(f) for f in (vps, mac, vigia, herdr, lavish, pi, bridge)]
        medida, erro = leitura.result()
        verificacoes = [disco(medida, erro), memoria(medida, erro)] + [f.result() for f in outras]
    return dict(ok=all(v["ok"] for v in verificacoes), linhas=[linha(v) for v in verificacoes], verificacoes=verificacoes)


def registrar(sub):
    s = sub.add_parser("doctor", help="check-up of this machine, one line per thing with the fix when it fails: disk, memory, VPS and Mac reachable, watcher alive, Herdr with agent restore off, a single lavish-axi, Pi and bridge versions")
    s.set_defaults(fn=comando)
