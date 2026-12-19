import json
import os
from datetime import datetime, timedelta

ETAPA_DO_TIPO = {"implement": "implementação", "implementation": "implementação", "feature": "implementação", "prototype": "implementação",
                 "research": "implementação", "review": "revisão", "fix": "conserto"}
FIM_DO_TRABALHO = ("report_written", "pr_ready_review", "pr_ready_merge")
FILA = "fila do crew"
CHIEF = "espera do chief"
PARADO = "parado sem relatório"
FIM = "merge, render, conferir e entrega"
EM_ABERTO = "em aberto"
ESPERAS = (FILA, CHIEF, PARADO)


class ErroDoCiclo(ValueError):
    pass


def hora(texto):
    try:
        quando = datetime.fromisoformat(texto)
    except (TypeError, ValueError) as erro:
        raise ErroDoCiclo(f"hora inválida: {texto!r} (use ISO com fuso, ex. 2026-12-18T18:34:00+01:00)") from erro
    if quando.tzinfo is None:
        raise ErroDoCiclo(f"hora sem fuso: {texto!r}")
    return quando


def minutos(de, ate):
    return round((ate - de).total_seconds() / 60)


def ler_eventos(estado):
    caminho = os.path.join(estado, "events.jsonl")
    if not os.path.isfile(caminho):
        raise ErroDoCiclo(f"{caminho} não existe (use --estado com a pasta do crew)")
    por_worker = {}
    with open(caminho, encoding="utf-8") as arquivo:
        for linha in arquivo:
            try:
                evento = json.loads(linha)
            except ValueError:
                continue
            if isinstance(evento, dict) and evento.get("worker") and evento.get("at"):
                por_worker.setdefault(evento["worker"], []).append(evento)
    return por_worker


def primeiro(eventos, tipos):
    achados = [hora(e["at"]) for e in eventos if e.get("kind") in tipos]
    return min(achados) if achados else None


def passo_do_worker(worker, eventos):
    if not eventos:
        raise ErroDoCiclo(f"{worker} não tem nenhum evento no events.jsonl")
    aberto = primeiro(eventos, ("spawned",))
    if aberto is None:
        raise ErroDoCiclo(f"{worker} não tem o evento spawned")
    fechado = primeiro([e for e in eventos if hora(e["at"]) >= aberto], ("closed", "gone"))
    relatorio = primeiro(eventos, ("report_written",))
    entregue = primeiro([e for e in eventos if hora(e["at"]) >= aberto], FIM_DO_TRABALHO)
    fim = min([t for t in (entregue, fechado) if t is not None] or [None])
    if fim is None:
        raise ErroDoCiclo(f"{worker} ainda não entregou (sem relatório, PR ou fechamento)")
    tipo = next((e.get("type") for e in eventos if e.get("kind") == "spawned"), None)
    entradas = [hora(e["at"]) - timedelta(minutes=e.get("minutos") or 0) for e in eventos if e.get("kind") == "fila_espera" and hora(e["at"]) <= aberto]
    fila = minutos(min(entradas), aberto) if entradas else 0
    return {"worker": worker, "etapa": ETAPA_DO_TIPO.get(tipo, "implementação"), "aberto": aberto, "fim": fim,
            "fila_min": fila, "sem_relatorio": relatorio is None and fechado is not None and fechado > fim}


def esperas_antes(passo, desde):
    vao = max(0, minutos(desde, passo["aberto"]))
    fila = min(vao, passo["fila_min"])
    return [(FILA, fila), (CHIEF, vao - fila)]


def medir_versao(versao, eventos, agora):
    notas = hora(versao["notas_em"])
    pronta = hora(versao["pronta_em"]) if versao.get("pronta_em") else None
    trechos, desde, anterior = [], notas, None
    for worker in versao["cadeia"]:
        passo = passo_do_worker(worker, eventos.get(worker, []))
        espera = esperas_antes(passo, desde)
        if anterior and anterior["sem_relatorio"]:
            espera = [(PARADO, sum(m for _, m in espera))]
        trechos += [(nome, m, worker) for nome, m in espera if m]
        trechos.append((passo["etapa"], max(0, minutos(max(passo["aberto"], desde), passo["fim"])), worker))
        desde, anterior = max(desde, passo["fim"]), passo
    fim = pronta or agora
    trechos.append((FIM if pronta else EM_ABERTO, max(0, minutos(desde, fim)), ""))
    total = minutos(notas, fim)
    return {"versao": versao["versao"], "notas_em": notas.isoformat(), "pronta_em": pronta.isoformat() if pronta else None,
            "total_min": total, "trechos": [{"etapa": n, "minutos": m, "worker": w} for n, m, w in trechos]}


def ler_ciclo(caminho):
    try:
        with open(caminho, encoding="utf-8") as arquivo:
            dados = json.load(arquivo)
        versoes = dados["versoes"]
        for v in versoes:
            if not v.get("versao") or not v.get("notas_em") or not isinstance(v.get("cadeia"), list):
                raise ErroDoCiclo(f"{caminho}: toda versão precisa de versao, notas_em e cadeia (lista de workers)")
        return versoes
    except (OSError, ValueError, KeyError, TypeError) as erro:
        if isinstance(erro, ErroDoCiclo):
            raise
        raise ErroDoCiclo(f"{caminho}: precisa ser {{\"versoes\": [{{versao, notas_em, pronta_em, cadeia}}]}} ({erro})") from erro


def medir(versoes, eventos, agora):
    return [medir_versao(v, eventos, agora) for v in versoes]


def por_etapa(medida):
    soma = {}
    for t in medida["trechos"]:
        soma[t["etapa"]] = soma.get(t["etapa"], 0) + t["minutos"]
    return soma


def maiores_esperas(medidas, quantas=3):
    esperas = [(t["minutos"], m["versao"], t["etapa"], t["worker"]) for m in medidas for t in m["trechos"] if t["etapa"] in ESPERAS]
    return sorted(esperas, key=lambda e: -e[0])[:quantas]


def duracao(m):
    return f"{m // 60}h{m % 60:02d}"


def linhas(medidas):
    saida = []
    for m in medidas:
        partes = ", ".join(f"{etapa} {duracao(n)}" for etapa, n in por_etapa(m).items() if n)
        estado = "" if m["pronta_em"] else " (ainda sem a versão na página do dono)"
        saida.append(f"{m['versao']}: {duracao(m['total_min'])} das notas à versão{estado}: {partes}")
    for n, versao, etapa, worker in maiores_esperas(medidas):
        saida.append(f"espera grande: {duracao(n)} de {etapa} na {versao}, antes de {worker}")
    return saida
