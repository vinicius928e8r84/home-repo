#!/usr/bin/env python3
import argparse
import concurrent.futures
import contextlib
import datetime
import getpass
import logging
import os
import re
import subprocess
import sys
import tempfile
import time

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import api  # noqa: E402
import base  # noqa: E402
import entrega  # noqa: E402
import escada  # noqa: E402
import pedidos  # noqa: E402
import relogio  # noqa: E402
import retomar  # noqa: E402
import rodar  # noqa: E402
import trabalho  # noqa: E402
import vigia  # noqa: E402

SSH_DO_DONO = os.path.expanduser(os.environ.get("PODS_SSH_CONFIG", "~/.ssh/config"))
SABOR, NUCLEOS = "cpu3c", 16
ANTES_DO_FIM = 180
COLETA_SEGUNDOS = 240
OCIOSO_SEGUNDOS = 2400
RODADAS_VAZIO = 2
LOGIN_DO_CLAUDE = re.compile(r"sk-ant-oat\d\d-[A-Za-z0-9_-]{20,}")
CLAUDE = os.path.expanduser("~/.local/bin/claude")
LINHA_INCLUDE = "Include %s/ssh.config\n" % base.PASTA


def fim_de(hora):
    agora = datetime.datetime.now().astimezone()
    horas, minutos = map(int, (hora or "09:00").split(":"))
    fim = agora.replace(hour=horas, minute=minutos, second=0, microsecond=0)
    if fim <= agora:
        fim += datetime.timedelta(days=1)
    limite = agora + datetime.timedelta(hours=8)
    if hora and fim > limite:
        raise SystemExit("recusado: %s está a mais de 8 h" % hora)
    return min(fim, limite).timestamp()


def segredo_vale(token):
    if os.environ.get("PODS_API_FALSA"):
        return True
    with tempfile.TemporaryDirectory() as vazia:
        ambiente = {k: v for k, v in os.environ.items() if not k.startswith(("ANTHROPIC_", "CLAUDE"))}
        ambiente.update(CLAUDE_CODE_OAUTH_TOKEN=token, CLAUDE_CONFIG_DIR=vazia)
        feito = subprocess.run([CLAUDE, "-p", "Responda só: ok", "--model", "haiku"], env=ambiente, cwd=vazia, stdin=subprocess.DEVNULL,
                               capture_output=True, text=True, timeout=120, check=False)
    return feito.returncode == 0


def entrar(_):
    print("1. Abra o link abaixo e aprove. 2. Copie o código que começa com sk-ant-oat. Ele vale 1 ano.\n", flush=True)
    subprocess.run([CLAUDE, "setup-token"], check=True)
    token = "".join(getpass.getpass("\nCole aqui o código sk-ant-oat (não aparece na tela) e aperte Enter: ").split())
    if not LOGIN_DO_CLAUDE.fullmatch(token):
        raise SystemExit("isso não parece o código: ele começa com sk-ant-oat. Nada foi guardado; rode de novo")
    if not segredo_vale(token):
        raise SystemExit("o Claude recusou esse código. Nada foi guardado; rode de novo")
    os.makedirs(os.path.dirname(base.SEGREDO), mode=0o700, exist_ok=True)
    with contextlib.suppress(FileNotFoundError):
        os.remove(base.SEGREDO + ".novo")
    with os.fdopen(os.open(base.SEGREDO + ".novo", os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w", encoding="utf-8") as f:
        f.write(token)
    os.replace(base.SEGREDO + ".novo", base.SEGREDO)
    print("\033[2J\033[3J\033[HPronto: testado e guardado. Não precisa repetir a cada pod.")


def escrever_ssh(estado):
    blocos = ["Host %s\n  HostName %s\n  Port %d\n  User factory\n  IdentityFile %s\n  IdentitiesOnly yes\n  ForwardAgent no\n  HostKeyAlias %s\n"
              "  UserKnownHostsFile %s\n  StrictHostKeyChecking accept-new\n  ConnectTimeout 15\n  ServerAliveInterval 15\n  ServerAliveCountMax 4\n"
              % (nome, p["ip"], p["porta"], base.caminho("chave"), p["id"], base.caminho("known_hosts")) for nome, p in base.vivos(estado).items() if p.get("ip")]
    with open(base.caminho("ssh.config"), "w", encoding="utf-8") as f:
        f.write("\n".join(blocos))


def incluir_no_ssh(ligar):
    try:
        with open(SSH_DO_DONO, encoding="utf-8") as f:
            antes = f.read()
    except FileNotFoundError:
        antes = ""
    depois = (LINHA_INCLUDE if ligar else "") + antes.replace(LINHA_INCLUDE, "")
    if depois != antes:
        with open(SSH_DO_DONO + ".pods", "w", encoding="utf-8") as f:
            f.write(depois)
        os.chmod(SSH_DO_DONO + ".pods", 0o600)
        os.replace(SSH_DO_DONO + ".pods", SSH_DO_DONO)


def plano(a):
    fim, preco = fim_de(a.fim), api.preco(SABOR, NUCLEOS)
    por_hora = a.pods * (preco + base.DISCO_GB * base.DISCO_HORA)
    usado, tarefas, saldo = base.gasto(base.ler(), time.time()), pedidos.ler_tarefas(a.tarefas) if a.tarefas else [], api.saldo()
    horas = max(0, min((fim - time.time()) / 3600, (base.RECUSA - usado) / por_hora))
    print("%d máquina(s) de %d núcleos e %d GB, US$ %.2f por hora. Morrem às %s. Custo até lá: US$ %.2f. Já gasto: US$ %.2f de %.0f. Saldo: US$ %.2f."
          % (a.pods, NUCLEOS, NUCLEOS * 2, por_hora, hora_de(time.time() + horas * 3600), horas * por_hora, usado, base.TETO, saldo))
    if saldo < horas * por_hora:
        print("ATENÇÃO: o saldo não paga até o fim; faltam US$ %.2f." % (horas * por_hora - saldo))
    return fim, por_hora, tarefas


def hora_de(quando):
    return datetime.datetime.fromtimestamp(quando).strftime("%H:%M")


def recusar_gasto(estado, por_hora, nomes):
    usado = base.gasto(estado, time.time())
    if usado >= base.RECUSA - 0.25:
        raise SystemExit("recusado: US$ %.2f gastos; o limite é US$ %.2f, para nunca passar de US$ %.2f" % (usado, base.RECUSA, base.TETO))
    ligados = {nome.removesuffix("b") for nome in base.vivos(estado)}
    if ligados and ligados != set(nomes):
        ate_a_parada = (estado["fim"] + base.SEGURANCA_SEGUNDOS - time.time()) / 3600
        if not ligados < set(nomes) or usado + ate_a_parada * por_hora > base.RECUSA:
            raise SystemExit("recusado: com %s no ar, essa quantidade não cabe no limite. Desligue antes" % ", ".join(sorted(ligados)))
    if api.saldo() < por_hora:
        raise SystemExit("recusado: o saldo da Runpod não paga 1 hora (US$ %.2f)" % por_hora)


def achar_endereco(nome, prazo=600):
    pod, limite = base.ler()["pods"][nome], time.time() + prazo
    while time.time() < limite:
        direto = ((api.ler(pod["id"]) or {}).get("ssh") or {}).get("direct")
        if direto:
            with base.mudar() as estado:
                estado["pods"][nome].update(ip=direto["host"], porta=direto["port"])
                escrever_ssh(estado)
            if base.deu_certo(nome, "true", 25):
                return
        time.sleep(5)
    raise SystemExit("%s não abriu o ssh em %d s" % (nome, prazo))


def levar_a_cerca(nome):
    for arquivo in ("so_meu.py", "ambiente.sh", "cercado.sh"):
        with open(os.path.join(base.AQUI, arquivo), encoding="utf-8") as f:
            base.no_pod(nome, "cat > %s" % arquivo, 60, f.read())


def instalar(nome):
    achar_endereco(nome)
    comeco = time.time()
    levar_a_cerca(nome)
    with open(os.path.join(base.AQUI, "instalar.sh"), encoding="utf-8") as f:
        feito = base.no_pod(nome, "cat > instalar.sh && bash instalar.sh > instalar.log 2>&1; tail -5 instalar.log; test -e .pod-pronto", 1500, f.read())
    with open(os.path.join(base.AQUI, "servidor.sh"), encoding="utf-8") as f:
        base.no_pod(nome, "cat > servidor.sh", 60, f.read())
    if feito.returncode:
        raise SystemExit("%s: a instalação falhou: %s" % (nome, feito.stdout[-800:]))
    if os.path.exists(base.SEGREDO):
        acordar(nome)
    with base.mudar() as estado:
        estado["pods"][nome]["instalado"] = time.time()
    base.anotar("%s instalado em %d s" % (nome, time.time() - comeco))


def criar_as_maquinas(nomes, fim):
    try:
        return escada.ocupar_todas(nomes, fim)
    except (OSError, api.Recusado) as e:
        if isinstance(e, api.Recusado) and e.status < 500:
            raise
        raise SystemExit("a Runpod não respondeu (%r). Rode o mesmo `pods ligar` de novo: ele continua de onde parou" % e) from e


def ligar(a):
    fim, por_hora, tarefas = plano(a)
    if not a.sim_do_dono:
        raise SystemExit("nada foi criado: falta --sim-do-dono")
    nomes = ["pod-%d" % n for n in range(1, a.pods + 1)]
    recusar_gasto(base.ler(), por_hora, nomes)
    if base.vivos(base.ler()):
        fim = min(fim, base.ler()["fim"])
    if fim - time.time() < 1800:
        raise SystemExit("recusado: falta menos de meia hora para o fim")
    if not os.path.exists(base.SEGREDO):
        print("ATENÇÃO: falta `pods entrar`. As máquinas ficam instaladas e esperam o login por até %d min." % (OCIOSO_SEGUNDOS / 60))
    elif not segredo_vale(base.segredo()):
        raise SystemExit("o Claude recusou o login guardado: rode `pods entrar` de novo. Nada foi criado")
    comeco = time.time()
    with base.trancado("andar.lock"):
        sobras = retomar.sobras_da_ultima_vez({t["tarefa"] for t in tarefas})
        with base.mudar() as estado:
            if not base.vivos(estado):
                estado.update(tarefas=sobras, cota_avisada=None)
            velhas = {t["tarefa"]: t for t in estado["tarefas"]}
            estado.update(fim=fim, util=time.time(), agentes=a.agentes, cota_liberada=a.cota_liberada,
                          tarefas=[velhas.pop(t["tarefa"], t) for t in tarefas] + list(velhas.values()))
        retomar.contar_as_sobras(sobras)
        relogio.ligar_o_relogio()
        nomes = criar_as_maquinas(nomes, fim)
        incluir_no_ssh(True)
    with concurrent.futures.ThreadPoolExecutor() as fila:
        list(fila.map(instalar, nomes))
    base.avisar("prontos em %d s: %s" % (time.time() - comeco, ", ".join(nomes)))
    andar()


def acordar(nome):
    if base.deu_certo(nome, "bash servidor.sh conferir", 45):
        return
    resta = max(60, int(base.ler()["fim"] - time.time()))
    feito = base.no_pod(nome, "bash servidor.sh %d" % resta, 90, base.segredo() + "\n")
    if feito.returncode:
        raise RuntimeError("o servidor dos agentes não subiu")


def apagar(nome):
    pod = base.ler()["pods"][nome]
    if not pod.get("id"):
        achado = next((p for p in api.nossos() if p["name"] == api.PREFIXO + nome), None)
        pod = dict(pod, id=achado and achado["id"])
    if pod["id"] and not api.apagar(pod["id"]):
        raise RuntimeError("a Runpod ainda mostra o pod")
    with base.mudar() as estado:
        estado["pods"][nome]["apagado"] = time.time()
        escrever_ssh(estado)
    base.anotar("%s apagado e conferido" % nome)


def apagar_tudo(com_calma, exigir_coleta=False):
    falhas = []
    for nome, pod in base.vivos(base.ler()).items():
        if com_calma and not entrega.despedir(nome) and exigir_coleta and pod.get("instalado"):
            falhas.append("%s: não salvei ou não puxei tudo, então não apaguei" % nome)
            continue
        try:
            apagar(nome)
        except Exception as e:
            falhas.append("%s: %r" % (nome, e))
    if exigir_coleta and falhas:
        base.avisar_sem_repetir("NÃO APAGUEI TUDO: %s" % "; ".join(falhas))
        return False
    for pod in api.nossos():
        try:
            api.apagar(pod["id"])
        except Exception as e:
            falhas.append("%s: %r" % (pod["id"], e))
    if falhas or api.nossos():
        base.avisar_sem_repetir("NÃO APAGUEI TUDO, tento de novo em 1 minuto: %s" % "; ".join(falhas))
        return False
    incluir_no_ssh(False)
    relogio.desligar_o_relogio()
    base.avisar("tudo apagado, conferido na Runpod. Gasto estimado: US$ %.2f. Relatórios em %s" % (base.gasto(base.ler(), time.time()), base.caminho("relatorios")))
    return True


def andar(_=None):
    try:
        with base.trancado("andar.lock", espera=False):
            passo_do_relogio()
    except BlockingIOError:
        print("outra rodada está em curso")


def passou_do_limite(estado, agora):
    return agora >= estado.get("fim", 0) or base.gasto(estado, agora) >= base.RECUSA


def matar(_=None):
    if passou_do_limite(base.ler(), time.time()):
        apagar_tudo(com_calma=False)


def passo_do_relogio():
    estado, agora = base.ler(), time.time()
    usado, fim = base.gasto(estado, agora), estado.get("fim", 0)
    if not base.vivos(estado) or passou_do_limite(estado, agora):
        apagar_tudo(com_calma=False)
        return
    if agora >= fim - ANTES_DO_FIM or usado >= base.RECUSA - 0.25:
        apagar_tudo(com_calma=True, exigir_coleta=True)
        return
    if agora - estado["util"] > OCIOSO_SEGUNDOS:
        apagou = apagar_tudo(com_calma=True, exigir_coleta=True)
        base.avisar_sem_repetir("%d min sem agente trabalhando (falta login, tarefa ou cota): %s" % (
            OCIOSO_SEGUNDOS / 60, "apaguei as máquinas" if apagou else "ainda não apaguei; tento de novo em 1 minuto"))
        return
    folgados = sorted(base.vivos(estado).items(), key=lambda par: par[1].get("medida", {}).get("nucleos", 0))
    trabalho.soltar_as_reservas()
    with concurrent.futures.ThreadPoolExecutor(4) as juntos:
        list(juntos.map(lambda par: cuidar_sem_cair(*par, agora), folgados))


def cuidar_sem_cair(nome, pod, agora):
    try:
        if pod.get("instalado"):
            cuidar(nome, pod, agora)
    except Exception as e:
        base.anotar("%s: %r" % (nome, e))


def cuidar(nome, pod, agora):
    if not os.path.exists(base.SEGREDO):
        return
    acordar(nome)
    metas = trabalho.do_pod(nome)
    prontos = trabalho.parados(nome, metas)
    trabalhando = {m["name"] for m in metas} - prontos
    with base.mudar() as estado:
        estado["pods"][nome]["agentes"] = len(trabalhando)
        if trabalhando:
            estado["util"] = agora
    if agora - pod.get("coletado", 0) > COLETA_SEGUNDOS or prontos - set(base.ler().get("publicadas", {})):
        if entrega.coletar(nome):
            entrega.publicar_todos(nome, [m for m in metas if m["name"] in prontos])
            with base.mudar() as estado:
                estado["pods"][nome]["coletado"] = agora
    trabalho.cercar_as_pesadas(nome, metas)
    trabalho.alimentar(nome, metas, prontos)
    esvaziar(nome, trabalhando, agora)


def esvaziar(nome, trabalhando, agora):
    if not agora >= base.ler().get("esvaziar", float("inf")):
        return
    with base.mudar() as estado:
        pod = estado["pods"][nome]
        pod["vazio"] = 0 if trabalhando else pod.get("vazio", 0) + 1
        vazio = pod["vazio"]
    if vazio < RODADAS_VAZIO:
        return
    if entrega.despedir(nome):
        apagar(nome)
        base.avisar("%s: o último agente acabou; salvei e apaguei a máquina" % nome)


def desligar(a):
    with base.trancado("andar.lock"):
        if not apagar_tudo(com_calma=True, exigir_coleta=not a.sem_puxar):
            raise SystemExit("ainda há máquina ligada. Rode de novo, ou `pods desligar --sem-puxar` para apagar mesmo assim")


def ver(_):
    estado = base.ler()
    ligados = base.vivos(estado)
    print("Custo até agora: US$ %.2f de %.0f (estimado)" % (base.gasto(estado, time.time()), base.TETO))
    if not ligados:
        print("Nenhuma máquina ligada")
    else:
        print("Tudo morre às %s, ou após %d min sem agente trabalhando" % (hora_de(estado["fim"]), OCIOSO_SEGUNDOS / 60))
    for nome, pod in ligados.items():
        print("%s: %s" % (nome, "%d agente(s) trabalhando" % pod.get("agentes", 0) if pod.get("instalado") else "instalando"))
        if pod.get("medida"):
            print("  usa %.1f núcleos e %.1f GB; pressão de CPU %.0f%%; limite de %d agentes" % (
                pod["medida"]["nucleos"], pod["medida"]["memoria"] / 1e9, pod["medida"].get("pressao", 0), pod.get("vagas", 0)))
    if ligados and not os.path.exists(base.SEGREDO):
        print("FALTA O LOGIN: rode `pods entrar`")
    for t in estado["tarefas"]:
        print("  %s: %s %s %s" % (t["tarefa"], t["estado"], t.get("pod", ""), t.get("motivo", "")))


def main(argv=None):
    parser = argparse.ArgumentParser(prog="pods", description="Máquinas alugadas com agentes: entrar (uma vez), ligar, ver, desligar.")
    sub = parser.add_subparsers(dest="comando", required=True)
    for nome, funcao, ajuda in (("plano", plano, "só mostra o custo"), ("ligar", ligar, "cria, instala e entrega pronto")):
        s = sub.add_parser(nome, help=ajuda)
        s.add_argument("tarefas", nargs="?", help="JSON com a fila de tarefas (opcional)")
        s.add_argument("--pods", type=int, choices=range(1, 9), default=2, metavar="1-8")
        s.add_argument("--agentes", type=int, choices=range(1, 21), default=8, metavar="1-20", help="agentes por pod")
        s.add_argument("--fim", help="hora em que tudo é apagado (padrão: 09:00, ou 8 h depois, o que vier antes)")
        s.add_argument("--cota-liberada", action="store_true", help="o chief libera tarefas com a cota perto do limite")
        s.add_argument("--sim-do-dono", action="store_true")
        s.set_defaults(fn=funcao)
    for nome, funcao, ajuda in (("matar", matar, "apaga tudo se a hora ou o teto passou, sem esperar nada"), ("entrar", entrar, "login do Claude, uma vez por ano"), ("ver", ver, "custo, hora de morrer, agentes"),
                                ("andar", andar, "a rodada do relógio"), ("vigiar", vigia.vigiar, "a olhada rápida: quem terminou, travou, caiu ou sumiu")):
        sub.add_parser(nome, help=ajuda).set_defaults(fn=funcao)
    s = sub.add_parser("desligar", help="puxa tudo, apaga e confere na Runpod")
    s.add_argument("--sem-puxar", action="store_true", help="apaga mesmo que não consiga buscar os commits")
    s.set_defaults(fn=desligar)
    rodar.registrar(sub)
    a = parser.parse_args(argv)
    logging.basicConfig(stream=sys.stdout, format="%(message)s", level=logging.INFO)
    a.fn(a)


if __name__ == "__main__":
    main()
