import datetime
import os
import subprocess
import time
import uuid

import api
import base

ESCADA = (("cpu3c", 16), ("cpu5c", 16), ("cpu3g", 16), ("cpu5g", 16), ("cpu3c", 8), ("cpu5c", 8), ("cpu3g", 8), ("cpu5g", 8))
TENTATIVAS, ESPERA = 2, 5


def corpo_do_pod(nome, publica, parada, maquina=("cpu3c", 16)):
    with open(os.path.join(base.AQUI, "inicio.sh"), encoding="utf-8") as f:
        inicio = f.read()
    texto = datetime.datetime.fromtimestamp(parada, datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    return dict(name=api.PREFIXO + nome, cloud="SECURE", cpu=dict(id=maquina[0], vcpuCount=maquina[1]), image="ubuntu:24.04", disk=base.DISCO_GB,
                ports=["22/tcp"], entrypoint=["/bin/bash", "-c"], cmd=[inicio], env=dict(CHAVE_PUBLICA=publica), stopAt=texto)


def chave_nova():
    if not os.path.exists(base.caminho("chave")):
        subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-C", "pods-da-noite", "-f", base.caminho("chave")], check=True)
    with open(base.caminho("chave.pub"), encoding="utf-8") as f:
        return f.read().strip()


def nomes_da_vaga(vaga, nucleos=8):
    return [vaga] if nucleos == 16 else [vaga, vaga + "b"]


def ligados_na_vaga(vaga):
    return [nome for nome in nomes_da_vaga(vaga) if nome in base.vivos(base.ler())]


def por_hora(preco):
    return preco + base.DISCO_GB * base.DISCO_HORA


def cabe(estado, taxa, agora):
    paradas = [p.get("parada", estado["fim"] + base.SEGURANCA_SEGUNDOS) for p in base.vivos(estado).values()]
    return not paradas or base.gasto(estado, agora) + taxa * max(0, max(paradas) - agora) / 3600 <= base.TETO


def criar_um(nome, maquina, preco, parada):
    publica = chave_nova()
    with base.mudar() as estado:
        pod = estado["pods"].setdefault(nome, {})
        if pod.get("apagado") or not pod:
            estado["gasto_anterior"] = base.gasto(dict(gasto_anterior=estado["gasto_anterior"], pods={nome: pod} if pod else {}), time.time())
            pod = estado["pods"][nome] = dict(criado=time.time(), preco=preco, unica=uuid.uuid4().hex, parada=parada, nucleos=maquina[1],
                                              corpo=corpo_do_pod(nome, publica, parada, maquina))
    if pod.get("id"):
        return
    try:
        feito = api.criar(pod["corpo"], pod["unica"])
    except api.Recusado as e:
        if 400 <= e.status < 500:
            with base.mudar() as estado:
                estado["pods"].pop(nome)
        raise
    with base.mudar() as estado:
        estado["pods"][nome].update(id=feito["id"], preco=max(preco, feito.get("cost") or 0))
    base.anotar("%s criado (%s): %s de %d núcleos, US$ %.2f por hora" % (nome, feito["id"], *maquina, preco))


def completar_as_sem_id():
    for nome, pod in base.vivos(base.ler()).items():
        if pod.get("id"):
            continue
        achado = next((p for p in api.nossos() if p["name"] == api.PREFIXO + nome), None)
        if achado:
            with base.mudar() as estado:
                estado["pods"][nome].update(id=achado["id"], preco=max(pod["preco"], achado.get("cost") or 0))
            base.anotar("%s: a Runpod já tinha criado a máquina (%s)" % (nome, achado["id"]))
        else:
            tentar(nome, (pod["corpo"]["cpu"]["id"], pod["nucleos"]), pod["preco"], pod["parada"])


def tentar(nome, maquina, preco, parada):
    for vez in range(TENTATIVAS):
        if vez:
            time.sleep(ESPERA)
        try:
            criar_um(nome, maquina, preco, parada)
            return True
        except api.Recusado as e:
            if not e.sem_estoque:
                raise
            base.anotar("%s: sem estoque de %s com %d núcleos" % (nome, *maquina))
    return False


def ocupar(vaga, faltam, fim):
    for sabor, nucleos in ESCADA:
        nomes, preco = nomes_da_vaga(vaga, nucleos), api.preco(sabor, nucleos)
        estado, agora = base.ler(), time.time()
        taxa = sum(por_hora(p["preco"]) for p in base.vivos(estado).values()) + faltam * len(nomes) * por_hora(preco)
        if not cabe(estado, taxa, agora):
            base.anotar("%s: pulei %s com %d núcleos, US$ %.2f por hora não cabem no teto" % (vaga, sabor, nucleos, preco))
            continue
        parada = min(fim, agora + (base.RECUSA - base.gasto(estado, agora)) / taxa * 3600) + base.SEGURANCA_SEGUNDOS
        feitos = 0
        for nome in nomes:
            if not tentar(nome, (sabor, nucleos), preco, parada):
                break
            feitos += 1
        if feitos:
            return True
    return False


def ocupar_todas(vagas, fim):
    completar_as_sem_id()
    vazias = [vaga for vaga in vagas if not ligados_na_vaga(vaga)]
    for n, vaga in enumerate(vazias):
        if not ocupar(vaga, len(vazias) - n, fim):
            base.avisar("%s: nenhuma máquina da lista tem estoque agora" % vaga)
    nomes = [nome for vaga in vagas for nome in ligados_na_vaga(vaga)]
    if not nomes:
        raise SystemExit("nada foi criado: a Runpod não tem estoque de nenhuma máquina da lista")
    return nomes
