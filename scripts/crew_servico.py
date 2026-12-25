import json
import os
import shutil
import sys

Fail = None
crew = None

NOME = "time-vigia.service"
RELIGAR_SEGUNDOS = 5
SO_DO_WORKER = {"STATE_FILE", "AGENT_NAME", "CHIEF_CWD"}
DO_SISTEMA = ("PATH", "LANG", "XDG_CONFIG_HOME", "PI_CODING_AGENT_DIR")
SEM_LINGER = "sem linger o serviço para quando o último login termina: rode `loginctl enable-linger`"
UNIDADE = """[Unit]
Description=Vigia do Time: religa sozinho e reabre o Chief
StartLimitIntervalSec=0

[Service]
Type=simple
{ambiente}
WorkingDirectory={pasta}
ExecStart={comando}
Restart=always
RestartSec={religar}
KillMode=process
OOMPolicy=continue

[Install]
WantedBy=default.target
"""


def dizer(**campos):
    sys.stdout.write(json.dumps(dict(ok=True, **campos), ensure_ascii=False) + "\n")
    sys.stdout.flush()


def herdr_responde():
    try:
        crew.herdr("servico", "workspace", "list")
    except Fail:
        return False
    return True


def reabertura_interrompida(chief):
    trava = crew.file_state(chief.arquivo("trava"))
    recente = crew.time.time() - trava.get("at", 0) < chief.ESPERA_DO_PI
    return recente and chief.caiu(chief.visto()) and not chief.trava_ativa()


def achar_o_chief():
    chief = crew.module("crew_chief")
    ultimo = chief.visto().get("pane") or crew.module("crew_coracao").ultima_batida().get("chief")
    if not ultimo:
        return None, "nenhum Chief abriu ainda"
    if not herdr_responde():
        return None, "o Herdr não responde"
    if reabertura_interrompida(chief):
        return None, "um Vigia morreu reabrindo o Chief: espero o Pi que ele abriu"
    painel = chief.seguir(ultimo)
    if not painel:
        return None, "o Chief saiu por vontade própria"
    if not crew.pane_alive(painel):
        return None, "o painel do Chief não existe e a reabertura não vingou"
    return painel, None


def vigiar(a, painel):
    a.chief = os.environ["HERDR_PANE_ID"] = painel
    with crew.module("crew_coracao").Coracao(painel) as coracao:
        return crew.watch_loop(a, coracao.bater, coracao.calar)


def tentar(a):
    with open(os.path.join(crew.STATE, "watch.lock"), "a+b") as trava:
        if not crew.module("crew_fila").tentar_travar(trava):
            return None, "outro Vigia está aberto"
        painel, motivo = achar_o_chief()
        return (vigiar(a, painel), None) if painel else (None, motivo)


def servir(a):
    os.makedirs(crew.STATE, exist_ok=True)
    recarga, dito = crew.module("crew_recarga"), None
    codigo = recarga.carimbos()
    while True:
        fim, motivo = tentar(a)
        if fim:
            return fim
        if motivo != dito:
            dizer(esperando=motivo)
            dito = motivo
        crew.time.sleep(a.every)
        if recarga.carimbos() != codigo:
            return dict(ok=True, reload="the code changed")


def escapar(valor):
    return valor.replace("\\", "\\\\").replace('"', '\\"').replace("%", "%%")


def ambiente_do_servico(ambiente):
    sessao = ambiente.get("CREW_HERDR_SESSION") or ambiente.get("HERDR_SESSION")
    if not sessao:
        raise Fail("servico", "não sei a sessão do Herdr: rode de um painel dele ou defina CREW_HERDR_SESSION")
    nomes = [*DO_SISTEMA, *("CREW_" + nome for nome in crew.AMBIENTE if nome not in SO_DO_WORKER)]
    return dict({nome: ambiente[nome] for nome in nomes if ambiente.get(nome)}, CREW_HERDR_SESSION=sessao)


def unidade(ambiente):
    variaveis = ['Environment="%s=%s"' % (nome, escapar(valor)) for nome, valor in ambiente_do_servico(ambiente).items()]
    argv = [sys.executable, os.path.join(crew.ROOT, "scripts", "crew.py"), "watch", "--servico"]
    return UNIDADE.format(ambiente="\n".join(variaveis), pasta=crew.ROOT.replace("%", "%%"), religar=RELIGAR_SEGUNDOS,
                          comando=" ".join('"%s"' % escapar(parte).replace("$", "$$") for parte in argv))


def executar(comando):
    return crew.run("servico", comando)


def falta():
    if not shutil.which("systemctl"):
        return "esta máquina não tem systemctl"
    if crew.module("crew_empurrar").destino():
        return "o chief não roda nesta máquina (CREW_CHIEF_EM aponta para outra)"
    if os.path.isfile(os.path.join(crew.ROOT, ".git")):
        return "isto é um worktree, que some quando a Tarefa fecha: rode do checkout principal"
    return None


def caminho_da_unidade():
    return os.path.join(os.path.expanduser("~"), ".config", "systemd", "user", NOME)


def systemctl(*passos):
    return [["systemctl", "--user", *passo] for passo in passos]


def mostrar(comandos):
    return [" ".join(comando) for comando in comandos]


def tem_linger():
    try:
        return executar(["loginctl", "show-user", str(os.getuid()), "-p", "Linger", "--value"]).strip() == "yes"
    except Fail:
        return False


def instalar(dry_run):
    impedimento, texto, caminho = falta(), unidade(dict(os.environ)), caminho_da_unidade()
    comandos = systemctl(["daemon-reload"], ["enable", NOME], ["restart", NOME])
    plano = dict(ok=True, arquivo=crew.posix(caminho), unidade=texto.splitlines(), comandos=mostrar(comandos))
    if dry_run:
        return dict(plano, dry_run=True, **(dict(impedimento=impedimento) if impedimento else {}))
    if impedimento:
        raise Fail("servico", impedimento)
    os.makedirs(os.path.dirname(caminho), exist_ok=True)
    crew.write_text(caminho, texto)
    for comando in comandos:
        executar(comando)
    return plano if tem_linger() else dict(plano, aviso=SEM_LINGER)


def desinstalar(dry_run):
    caminho = caminho_da_unidade()
    if not os.path.exists(caminho):
        return dict(ok=True, nota="nada a desinstalar: %s não existe" % crew.posix(caminho))
    desligar, recarregar = systemctl(["disable", "--now", NOME], ["daemon-reload"])
    plano = dict(ok=True, apaga=crew.posix(caminho), comandos=mostrar([desligar, recarregar]))
    if dry_run:
        return dict(plano, dry_run=True)
    executar(desligar)
    os.remove(caminho)
    executar(recarregar)
    return plano


def comando(a):
    return dict(instalar=instalar, desinstalar=desinstalar)[a.acao](a.dry_run)


def registrar(sub):
    crew.module("crew_drill_servico").registrar(sub)
    s = sub.add_parser("vigia-servico", help="install or remove the systemd user service that keeps the Vigia up and, through it, reopens the Chief; nothing runs it by itself")
    s.add_argument("acao", choices=["instalar", "desinstalar"])
    s.add_argument("--dry-run", action="store_true", help="show the unit file and the commands, and change nothing")
    s.set_defaults(fn=comando)
