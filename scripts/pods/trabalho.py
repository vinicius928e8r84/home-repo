import concurrent.futures
import contextlib
import datetime
import glob
import json
import os
import shlex
import subprocess
import sys
import time

import base
import pedidos

LANCADOR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fila_dos_pods.py")
MEMORIA_CHEIA, NUCLEOS_CHEIOS, SUMIU_SEGUNDOS = 25.6e9, 0.8, 600
REPETICOES, POR_RODADA, ULTIMA_ANTES_DO_FIM = 2, 10, 15 * 60
PRESSAO_CHEIA, VAGAS_DE_INICIO, MAIS_VAGAS, SUBIDA_SEGUNDOS, COTA_NO_FIM = 90, 12, 2, 180, 85
ABRINDO_SEGUNDOS = 300


def crew(*args, prazo=240):
    lancador = [LANCADOR] if args[0] == "spawn" else []
    feito = subprocess.run([sys.executable, *lancador, base.CREW, *args], capture_output=True, text=True, timeout=prazo, check=False)
    try:
        return json.loads(feito.stdout)
    except ValueError:
        return dict(ok=False, error=(feito.stderr or feito.stdout)[-300:])


def branch_ja_existe(tarefa):
    try:
        feito = subprocess.run(["git", "ls-remote", "--heads", "https://github.com/vinicius928e8r84/" + tarefa["repo"], "refs/heads/pi/" + tarefa["tarefa"]],
                               capture_output=True, text=True, timeout=60, check=False)
    except subprocess.TimeoutExpired:
        return None
    return None if feito.returncode else bool(feito.stdout.strip())


def nome_no_crew(tarefa):
    return tarefa["tarefa"] + ("-r%d" % tarefa["repetida"] if tarefa.get("repetida") else "")


def abrir(tarefa, nome, cota_liberada):
    existe = branch_ja_existe(dict(tarefa, tarefa=nome_no_crew(tarefa)))
    if existe is None:
        return dict(estado="espera", motivo="o GitHub não respondeu; tento de novo na próxima rodada")
    if existe:
        return dict(estado="recusada", motivo="a branch já existe no GitHub")
    pedido = base.caminho("pedido-%s.md" % tarefa["tarefa"])
    with open(pedido, "w", encoding="utf-8") as f:
        f.write(tarefa["pedido"].strip() + "\n" + (pedidos.PARTIR_DE.format(tarefa["base"]) if tarefa.get("base") else "") + pedidos.AVISO_DO_POD)
    args = ["spawn", tarefa["repo"], nome_no_crew(tarefa), "--host", nome, "--type", tarefa["tipo"], "--triagem", tarefa["triagem"],
            "--request-file", pedido, "--done", tarefa["pronto"]] + (["--model", tarefa["modelo"]] if tarefa.get("modelo") else []) + (["--revisa", tarefa["revisa"]] if tarefa.get("revisa") else [])
    ensaio = crew(*args, "--dry-run")
    espera = ensaio.get("espera") or ""
    libera = cota_liberada and espera.startswith("cota perto")
    if ensaio.get("queued") and not libera:
        return dict(estado="espera", motivo=espera)
    comeco = time.time()
    feito = crew(*args)
    if feito.get("queued") and libera:
        crew("fila", "--liberar", feito["name"])
    if not feito.get("ok"):
        return dict(estado="falhou", motivo=str(feito.get("error"))[:300], pod=nome)
    return dict(estado="aberta", motivo="", pod=nome, worker=feito["name"], desde=comeco)


def anotar_tarefa(nome_da_tarefa, novo):
    with base.mudar() as estado:
        next(t for t in estado["tarefas"] if t["tarefa"] == nome_da_tarefa).update(novo)
    if novo["estado"] != "espera":
        base.anotar("tarefa %s: %s %s" % (nome_da_tarefa, novo["estado"], novo.get("motivo", "")))


def do_pod(nome):
    pasta = os.environ.get("CREW_STATE_DIR") or os.path.join(os.path.dirname(os.path.dirname(base.CREW)), "state", "crew")
    nasceu, achados = base.ler()["pods"][nome]["criado"], []
    for ficha in sorted(glob.glob(os.path.join(pasta, "*", "meta.json"))):
        with contextlib.suppress(OSError, ValueError):
            with open(ficha, encoding="utf-8") as f:
                texto = f.read()
            meta = json.loads(texto) if '"%s"' % nome in texto else {}
            if meta.get("host") == nome and not meta.get("closed") and datetime.datetime.fromisoformat(meta["started"]).timestamp() >= nasceu - 1:
                achados.append(meta)
    return achados


def parados(nome, metas):
    if not metas:
        return set()
    feito = base.no_pod(nome, "cd crew-state && for n in %s; do test -s $n/report.md && grep -q '\"idle\"' $n/state.json && echo $n; done; true"
                   % " ".join(shlex.quote(m["name"]) for m in metas), 30)
    if feito.returncode:
        raise RuntimeError("não li os workers")
    return set(feito.stdout.split())


def na_fila_do_crew():
    resposta = crew("fila")
    if "fila" not in resposta:
        raise RuntimeError("não li a fila do crew")
    return {t["name"] for t in resposta["fila"]}


def medir(nome):
    feito = base.no_pod(nome, "awk '$1==\"anon\"{print $2}' /sys/fs/cgroup/memory.stat; awk '$1==\"usage_usec\"{print $2}' /sys/fs/cgroup/cpu.stat; "
                        "awk '$1==\"some\"{sub(\"avg60=\",\"\",$3); print $3}' /sys/fs/cgroup/cpu.pressure", 20)
    memoria, cpu, pressao = (float(n) for n in feito.stdout.split())
    agora = time.time()
    with base.mudar() as estado:
        pod = estado["pods"][nome]
        antes = pod.get("medida")
        nucleos = (cpu - antes["cpu"]) / 1e6 / max(1, agora - antes["quando"]) if antes else 0
        pod["medida"] = dict(quando=agora, cpu=cpu, memoria=memoria, nucleos=round(nucleos, 1), pressao=pressao)
        cabe = memoria < MEMORIA_CHEIA * pod.get("nucleos", 16) / 16 and pressao < PRESSAO_CHEIA
        return cabe, cabe and nucleos < NUCLEOS_CHEIOS * pod.get("nucleos", 16)


def andar_a_fila():
    feito = subprocess.run([sys.executable, LANCADOR, base.CREW], capture_output=True, text=True, timeout=240, check=False)
    if feito.returncode:
        base.anotar("a fila do crew não andou: %s" % (feito.stdout + feito.stderr)[-300:])


def cota_fechada():
    pasta = os.environ.get("CREW_STATE_DIR") or os.path.join(os.path.dirname(os.path.dirname(base.CREW)), "state", "crew")
    try:
        with open(os.path.join(pasta, "_cota.json"), encoding="utf-8") as f:
            cota = json.load(f)
        usado = (cota["janelas"].get("7d") or {}).get("usado") or 0
    except (OSError, ValueError, KeyError, AttributeError):
        return False
    acabou = cota.get("status") == "rejected"
    aviso = "acabou" if acabou else "85" if usado >= COTA_NO_FIM else None
    if base.ler().get("cota_avisada") != aviso:
        with base.mudar() as estado:
            estado["cota_avisada"] = aviso
    else:
        aviso = None
    if aviso:
        base.avisar("%s: %s%% da cota da semana usados" % ("parei de abrir tarefas, o Claude recusou" if acabou else "restam 15% ou menos", usado))
    return acabou


def mortos(nome, metas):
    if not metas:
        return set()
    feito = base.no_pod(nome, "cd crew-state && for n in %s; do p=$(sed -n 's/.*\"pid\":\\([0-9]*\\).*/\\1/p' $n/state.json 2>/dev/null); "
                        "[ -n \"$p\" ] && ! kill -0 $p 2>/dev/null && echo $n; done; true" % " ".join(shlex.quote(m["name"]) for m in metas), 30)
    if feito.returncode:
        raise RuntimeError("não li os processos")
    return set(feito.stdout.split())


def relatorio_na_vps(worker, desde=0):
    arquivo = base.caminho("relatorios/%s.md" % worker)
    return os.path.exists(arquivo) and os.path.getsize(arquivo) > 0 and os.path.getmtime(arquivo) >= desde


def devolver(tarefa, motivo):
    if next(t for t in base.ler()["tarefas"] if t["tarefa"] == tarefa["tarefa"])["estado"] != tarefa["estado"] and tarefa["estado"] == "aberta":
        return
    vezes = tarefa.get("repetida", 0)
    base.anotar("tarefa %s: falhou: %s" % (tarefa["tarefa"], motivo))
    novo = dict(estado="espera", repetida=vezes + 1) if vezes < REPETICOES else dict(estado="falhou")
    anotar_tarefa(tarefa["tarefa"], dict(novo, motivo=motivo))


def falha_ao_abrir(worker, desde):
    pasta = os.environ.get("CREW_STATE_DIR") or os.path.join(os.path.dirname(os.path.dirname(base.CREW)), "state", "crew")
    try:
        with open(os.path.join(pasta, "events.jsonl"), encoding="utf-8") as f:
            eventos = [json.loads(linha) for linha in f if '"%s"' % worker in linha and '"spawn' in linha and linha.endswith("}\n")]
    except (OSError, ValueError):
        return None
    eventos = [e for e in eventos if e.get("worker") == worker and datetime.datetime.fromisoformat(e["at"]).timestamp() >= int(desde) - 1]
    return str(eventos[-1].get("error"))[:200] if eventos and eventos[-1]["kind"] == "spawn_failed" else None


def acertar_as_abertas(nome, metas, prontos):
    no_pod, na_fila, caidos = {m["name"] for m in metas}, na_fila_do_crew(), mortos(nome, metas)
    saiu_da_fila = {m["name"] for m in do_pod(nome)} - no_pod
    esperando = 0
    for tarefa in [t for t in base.ler()["tarefas"] if t["estado"] == "aberta" and t["pod"] == nome]:
        worker = tarefa["worker"]
        if worker in na_fila:
            esperando += 1
        elif relatorio_na_vps(worker, tarefa["desde"]) and (worker in prontos or worker in caidos or worker not in no_pod):
            anotar_tarefa(tarefa["tarefa"], dict(estado="pronta"))
        elif worker in caidos:
            devolver(tarefa, "o agente caiu sem relatório")
        elif worker not in no_pod | saiu_da_fila:
            motivo = falha_ao_abrir(worker, tarefa["desde"])
            if motivo or time.time() - tarefa["desde"] > SUMIU_SEGUNDOS:
                devolver(tarefa, "não abriu: %s" % (motivo or "sumiu sem relatório"))
    return esperando, len(no_pod - prontos - caidos)


def cercar_as_pesadas(nome, metas):
    pesadas = [m["name"] for m in metas if not tarefa_do(m["name"]).get("leve")]
    if pesadas:
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "cerca.py"), encoding="utf-8") as f:
            base.no_pod(nome, "python3 - " + " ".join(shlex.quote(n) for n in pesadas), 40, f.read())


def vagas_do_pod(nome, vivos, cabe):
    with base.mudar() as estado:
        pod, agora = estado["pods"][nome], time.time()
        teto = max(1, estado["agentes"] * pod.get("nucleos", 16) // 16)
        vagas = pod.setdefault("vagas", min(teto, VAGAS_DE_INICIO))
        if cabe and vivos >= vagas and vagas < teto and agora - pod.get("subiu", 0) > SUBIDA_SEGUNDOS:
            vagas = min(teto, vagas + MAIS_VAGAS)
            pod.update(vagas=vagas, subiu=agora)
            base.anotar("%s: limite sobe para %d agentes" % (nome, vagas))
        return 0 if pod.get("sem_novas") else min(vagas, teto)


def reservar(cabe_pesada, pod=None):
    with base.mudar() as estado:
        proxima = next((t for t in estado["tarefas"] if t["estado"] == "espera" and (cabe_pesada or t.get("leve"))), None)
        if proxima:
            proxima.update(estado="abrindo", pod=pod, reservada=time.time())
        return dict(proxima) if proxima else None


def pode_ter_recebido_o_brief(meta):
    return bool(meta.get("pane")) and (meta.get("error") or {}).get("step") != "agent"


def agente_da(tarefa):
    na_fila = na_fila_do_crew()
    for pod in base.vivos(base.ler()):
        for meta in do_pod(pod):
            if (meta["repo"], meta["task"]) == (tarefa["repo"], nome_no_crew(tarefa)) and pode_ter_recebido_o_brief(meta):
                return dict(pod=pod, worker=meta["name"], desde=datetime.datetime.fromisoformat(meta["started"]).timestamp())
    worker = ("%s-%s" % (repos_do_crew()[tarefa["repo"]].get("short", tarefa["repo"].lower()), nome_no_crew(tarefa)))[:32].rstrip("-")
    return dict(worker=worker, desde=tarefa.get("reservada", time.time())) if worker in na_fila else None


def adotar(tarefa, motivo):
    achado = agente_da(tarefa)
    if achado:
        anotar_tarefa(tarefa["tarefa"], dict(achado, estado="aberta", motivo=motivo))
        base.avisar("%s já existe, então não abri outro (%s). Confira se ele está trabalhando" % (achado["worker"], motivo))
    return bool(achado)


def soltar_as_reservas():
    for tarefa in [t for t in base.ler()["tarefas"] if t["estado"] == "abrindo"]:
        try:
            achou = adotar(tarefa, "a rodada caiu antes de anotar a abertura")
        except Exception as e:
            base.avisar_sem_repetir("%s: não sei se o agente abriu, então não abro outro: %r" % (tarefa["tarefa"], e))
            continue
        if not achou and time.time() - tarefa.get("reservada", 0) > ABRINDO_SEGUNDOS:
            anotar_tarefa(tarefa["tarefa"], dict(estado="espera"))


def abrir_a_proxima(nome, cabe_pesada):
    proxima = reservar(cabe_pesada, nome)
    if not proxima:
        return False
    try:
        novo = abrir(proxima, nome, base.ler()["cota_liberada"])
    except Exception as e:
        novo = dict(estado="falhou", motivo=repr(e)[:200])
    if novo["estado"] != "falhou":
        anotar_tarefa(proxima["tarefa"], novo)
        return True
    try:
        if not adotar(proxima, "a abertura falhou: " + novo["motivo"]):
            devolver(proxima, "não abriu: " + novo["motivo"])
    except Exception as e:
        base.avisar_sem_repetir("%s: não sei se o agente abriu, então não abro outro: %r" % (proxima["tarefa"], e))
    return False


def alimentar(nome, metas, prontos):
    esperando, vivos = acertar_as_abertas(nome, metas, prontos)
    cabe, cabe_pesada = medir(nome)
    vagas = vagas_do_pod(nome, vivos, cabe)
    if not cabe or time.time() >= base.ler()["fim"] - ULTIMA_ANTES_DO_FIM or cota_fechada():
        return
    lugares = [cabe_pesada and lugar < VAGAS_DE_INICIO for lugar in range(vivos + esperando, min(vagas, vivos + POR_RODADA))]
    with concurrent.futures.ThreadPoolExecutor(POR_RODADA) as juntas:
        abriu = list(juntas.map(lambda pesada: abrir_a_proxima(nome, pesada), lugares))
    if esperando or any(abriu):
        andar_a_fila()


def repos_do_crew():
    with open(os.environ.get("CREW_REPOS") or os.path.join(os.path.dirname(os.path.dirname(base.CREW)), "repos.json"), encoding="utf-8") as f:
        return json.load(f)


def tarefa_do(worker):
    return next((t for t in base.ler()["tarefas"] if t.get("worker") == worker), {})
