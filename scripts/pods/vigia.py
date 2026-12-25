import concurrent.futures
import json
import os
import shlex
import subprocess
import time

import api
import base
import trabalho

QUIETO_SEGUNDOS, INTERROMPE_SEGUNDOS, VAGA_SEGUNDOS = 300, 600, 600
CPU_DE_QUEM_ESPERA = 0.02
OLHADAS_SEM_RESPOSTA, OLHAR_SEGUNDOS = 3, 20
RECADO = "Vigia: há %d min nada muda na sua sessão e o comando aberto não usa CPU. Se o comando travou, siga por outro caminho; se você já acabou, escreva o relatório."


def ler_visto():
    try:
        with open(base.caminho("vigia.json"), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return dict(pods={})


def gravar_visto(visto):
    novo = base.caminho("vigia.novo")
    with open(novo, "w", encoding="utf-8") as f:
        json.dump(visto, f, ensure_ascii=False, indent=1)
    os.replace(novo, base.caminho("vigia.json"))


def contar(tipo, quem, segundos, fez):
    with open(base.caminho("vigia.jsonl"), "a", encoding="utf-8") as f:
        f.write(json.dumps(dict(quando=time.time(), tipo=tipo, quem=quem, segundos=round(segundos), fez=fez), ensure_ascii=False) + "\n")
    base.anotar("vigia: %s: %s, notado em %d s. %s" % (quem, tipo, segundos, fez))


def perguntar(nome):
    metas = {m["name"]: m["worktree"] for m in trabalho.do_pod(nome)}
    with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "olhar.py"), encoding="utf-8") as f:
        try:
            feito = base.no_pod(nome, "python3 - " + shlex.quote(json.dumps(metas)), OLHAR_SEGUNDOS, f.read())
            return json.loads(feito.stdout) if feito.returncode == 0 else None
        except (subprocess.TimeoutExpired, ValueError):
            return None


def guardar_relatorio(worker, texto):
    os.makedirs(base.caminho("relatorios"), exist_ok=True)
    with open(base.caminho("relatorios/%s.md" % worker), "w", encoding="utf-8") as f:
        f.write(texto)


def reabrir(worker, motivo):
    with base.mudar() as estado:
        tarefa = next((t for t in estado["tarefas"] if t.get("worker") == worker and t["estado"] == "aberta"), None)
        if not tarefa:
            return False
        vezes = tarefa.get("repetida", 0)
        tarefa.update(dict(estado="espera", repetida=vezes + 1) if vezes < trabalho.REPETICOES else dict(estado="falhou"), motivo=motivo)
        return tarefa["estado"] == "espera"


def quieto_desde(antes, visto, agora):
    if visto["estado"] != "working" or visto.get("na_fila") or not antes.get("quieto"):
        return agora
    gastou = visto["cpu"] - antes.get("cpu", 0)
    parou = visto["sessao"] == antes.get("sessao") and abs(gastou) <= CPU_DE_QUEM_ESPERA * max(1, agora - antes["quando"]) + 0.2
    return antes["quieto"] if parou else agora


def cuidar_do_travado(nome, worker, visto, antes):
    parado = visto["quando"] - visto["quieto"]
    visto["avisado"] = antes.get("avisado", 0) if parado else 0
    if parado >= INTERROMPE_SEGUNDOS and visto["avisado"] < 2:
        visto["avisado"] = 2
        if visto["comandos"]:
            base.no_pod(nome, "kill -TERM " + " ".join("-%d" % p for p in visto["comandos"]), 20)
        contar("travou", worker, parado, "Interrompi o comando parado; o agente continua" if visto["comandos"] else "Avisei o chief")
        if not visto["comandos"]:
            base.avisar("%s está parado há %d min sem comando aberto" % (worker, parado / 60))
    elif parado >= QUIETO_SEGUNDOS and visto["avisado"] < 1:
        visto["avisado"] = 1
        trabalho.crew("tell", worker, RECADO % (parado / 60), prazo=60)
        contar("parece travado", worker, parado, "Mandei recado ao agente")


def cuidar_do_worker(nome, worker, visto, antes):
    agora = visto["quando"]
    visto.update( quieto=quieto_desde(antes, visto, agora), mudou=agora if visto["estado"] != antes.get("estado") else antes.get("mudou", agora))
    texto = visto.pop("relatorio", "")
    novidade = visto["estado"] != antes.get("estado")
    demora = agora - antes.get("quando", agora)
    if visto["estado"] == "idle" and texto.strip() and (novidade or not trabalho.relatorio_na_vps(worker)):
        guardar_relatorio(worker, texto)
        if novidade and antes:
            contar("terminou", worker, demora, "Relatório já está na VPS")
    elif visto["estado"] == "caiu" and novidade and antes:
        if texto.strip():
            guardar_relatorio(worker, texto)
        voltou = not texto.strip() and reabrir(worker, "o agente caiu sem relatório")
        contar("caiu", worker, demora, "Voltou para a fila" if voltou else "Tinha relatório: guardado" if texto.strip() else "Não reabri: sem mais tentativas ou fora da fila")
    elif visto["estado"] == "working":
        cuidar_do_travado(nome, worker, visto, antes)
    return visto


def sumiu(nome, pod, antes, agora):
    faltas = antes.get("faltas", 0) + 1
    visto = dict(antes, faltas=faltas, calado=antes.get("calado") or antes.get("quando", agora))
    if faltas < OLHADAS_SEM_RESPOSTA or antes.get("sumiu"):
        return visto
    lida = api.ler(pod["id"])
    if lida and lida.get("status") == "RUNNING":
        if faltas == OLHADAS_SEM_RESPOSTA * 4:
            base.avisar("%s está ligada na Runpod, mas não responde há %d s" % (nome, agora - visto["calado"]))
        return visto
    voltaram = [w for w in antes.get("workers", {}) if reabrir(w, "a máquina sumiu")]
    if lida is None:
        with base.mudar() as estado:
            estado["pods"][nome]["apagado"] = agora
    contar("máquina sumiu", nome, agora - visto["calado"], "%d tarefas voltaram para a fila das outras" % len(voltaram))
    base.avisar("%s sumiu da Runpod; %d tarefas voltaram para a fila" % (nome, len(voltaram)))
    return dict(visto, sumiu=agora, workers={})


def conferir_vaga(nome, pod, visto, antes):
    agora, estado = visto["quando"], base.ler()
    espera = sum(t["estado"] == "espera" for t in estado["tarefas"])
    trabalhando = sum(w["estado"] == "working" for w in visto["workers"].values())
    sobra = espera and not pod.get("sem_novas") and trabalhando < pod.get("vagas", 0) and agora < estado["fim"] - trabalho.ULTIMA_ANTES_DO_FIM
    visto["sobra"] = (antes.get("sobra") or agora) if sobra else None
    visto["avisou_sobra"] = bool(sobra and antes.get("avisou_sobra"))
    if sobra and agora - visto["sobra"] >= VAGA_SEGUNDOS and not visto["avisou_sobra"]:
        visto["avisou_sobra"] = True
        contar("vaga parada", nome, agora - visto["sobra"], "Avisei o chief")
        base.avisar("%s está há 10 min com vaga (%d de %d) e %d tarefas na fila" % (nome, trabalhando, pod["vagas"], espera))


def olhar_um(nome, pod, antes):
    lido, agora = perguntar(nome), time.time()
    if lido is None:
        return sumiu(nome, pod, antes, agora)
    velhos = antes.get("workers", {})
    visto = dict(quando=agora, workers={w: cuidar_do_worker(nome, w, dict(v, quando=agora), velhos.get(w, {})) for w, v in lido["workers"].items()})
    conferir_vaga(nome, pod, visto, antes)
    return visto


def sem_cair(nome, pod, antes):
    try:
        return olhar_um(nome, pod, antes)
    except Exception as e:
        base.anotar("vigia: %s: %r" % (nome, e))
        return antes


def vigiar(_=None):
    try:
        with base.trancado("vigia.lock", espera=False):
            antes = ler_visto()
            ligados = {n: p for n, p in base.vivos(base.ler()).items() if p.get("instalado")}
            with concurrent.futures.ThreadPoolExecutor(4) as juntos:
                vistos = juntos.map(lambda par: (par[0], sem_cair(*par, antes["pods"].get(par[0], {}))), ligados.items())
                gravar_visto(dict(quando=time.time(), pods=dict(vistos)))
    except BlockingIOError:
        print("outra olhada está em curso")
