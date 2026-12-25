VAGAS_DE_INICIO = 12
RODADA_MINIMA, RODADA_MAXIMA = 60, 540
PASSOS = ("aberta", "pronta", "falhou")


def uniao(trechos):
    total, ate = 0, float("-inf")
    for comeco, fim in sorted(trechos):
        total += max(0, fim - max(comeco, ate))
        ate = max(ate, fim)
    return total


def fila_pesada(corridas):
    por_agente = {}
    for c in corridas:
        por_agente.setdefault((c["maquina"], c["agente"]), []).append((c["pediu"], c["comeco"]))
    return sum(uniao(trechos) for trechos in por_agente.values())


def tentativas(eventos, pedidos_antes=0):
    pedidos = sorted(e["quando"] - e["demorou"] for e in eventos if e["tipo"] == "pedido")
    tarefas = {}
    for e in eventos:
        if e["tipo"] in PASSOS:
            anteriores = [p for p in pedidos if p <= e["quando"]][-1 - pedidos_antes:]
            tarefa = tarefas.setdefault(e["tarefa"], dict(pedida=min(anteriores, default=e["quando"]), passos=[]))
            tarefa["passos"].append((e["tipo"], e["quando"]))
    return tarefas


def tentativa_perdida(tarefas):
    total = 0
    for t in tarefas.values():
        for (antes, desde), (depois, quando) in zip(t["passos"], t["passos"][1:], strict=False):
            if antes == "falhou" or (antes, depois) == ("aberta", "falhou"):
                total += quando - desde
    return total


def pronta_esperando(eventos):
    momentos = sorted({e["quando"] for e in eventos})
    anterior = dict(zip(momentos[1:], momentos, strict=False))
    intervalos = [e["quando"] - anterior.get(e["quando"], e["quando"]) for e in eventos if e["tipo"] == "pronta"]
    return sum(min(RODADA_MAXIMA, max(RODADA_MINIMA, i)) for i in intervalos) / 2


def mudancas(eventos, tarefas):
    lista = [(e["quando"], "vagas", e) for e in eventos if e["tipo"] in ("instalado", "apagado", "limite")]
    for t in tarefas.values():
        lista += [(t["pedida"], "fila", 1), (t["passos"][0][1], "fila", -1)]
        aberta = False
        for passo, quando in t["passos"]:
            if (passo == "aberta") != aberta:
                aberta = passo == "aberta"
                lista.append((quando, "abertas", 1 if aberta else -1))
    return sorted(lista, key=lambda m: m[0])


def lugares(eventos, tarefas):
    lista = mudancas(eventos, tarefas)
    fim = max((e["quando"] for e in eventos), default=0)
    vagas, conta = {}, dict(fila=0, abertas=0)
    soma = dict(com_lugar=0, sem_lugar=0, vazias=0)
    for (quando, tipo, valor), seguinte in zip(lista, [m[0] for m in lista[1:]] + [fim], strict=True):
        if tipo != "vagas":
            conta[tipo] += valor
        elif valor["tipo"] == "apagado":
            vagas.pop(valor["maquina"], None)
        elif valor["tipo"] == "limite":
            vagas[valor["maquina"]] = valor["vagas"]
        else:
            vagas.setdefault(valor["maquina"], VAGAS_DE_INICIO)
        livres = max(0, sum(vagas.values()) - conta["abertas"])
        dura = seguinte - quando
        soma["com_lugar"] += min(conta["fila"], livres) * dura
        soma["sem_lugar"] += max(0, conta["fila"] - livres) * dura
        soma["vazias"] += max(0, livres - conta["fila"]) * dura
    return soma


def medir(corridas, eventos, pedidos_antes=0):
    tarefas = tentativas(eventos, pedidos_antes)
    soma = lugares(eventos, tarefas)
    return {"fila pesada": fila_pesada(corridas), "demora para abrir, com lugar livre": soma["com_lugar"],
            "tarefa na lista, com as máquinas cheias": soma["sem_lugar"], "tentativa perdida": tentativa_perdida(tarefas),
            "tarefa pronta esperando a rodada (estimativa)": pronta_esperando(eventos), "máquina com vaga e sem fila": soma["vazias"]}
