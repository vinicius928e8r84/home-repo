import json
import re
from datetime import timedelta

from scripts.video.observa.ciclo import ErroDoCiclo, hora, minutos

ETAPAS = ("implementar", "revisar", "consertar", "provar", "consertar de novo", "mesclar")
FILA = "fila do crew"
CHIEF = "espera do chief"
PROVAR_E_MESCLAR = "provar e mesclar"
EM_ABERTO = "em aberto"
CONSERTO_DO_IMPLEMENTADOR = "consertar (o implementador)"
TRABALHO = ("turn_ended", "told_chief", "question_for_chief", "report_written")
VIDEO = re.compile(r"v[ií]deo|conferir|montar|mapa|trava|roteiro|legenda|treino|parte \d|gravar|retro|revisar|faixa|garimpo|cola", re.I)
PAPEL = re.compile(r"^home-(rev|fix)(\d+)[a-z]?$")
FIX_EM_PR_NOVA = re.compile(r"^pi/fix(\d+)[a-z]?$")
ESPERA_QUE_E_DESVIO = 15


class ErroDoFluxo(ErroDoCiclo):
    pass


def ler_prs(caminho):
    try:
        with open(caminho, encoding="utf-8") as arquivo:
            prs = json.load(arquivo)
        for pr in prs:
            pr["number"], pr["createdAt"], pr["headRefName"], pr["title"]
        return prs
    except (OSError, ValueError, KeyError, TypeError) as erro:
        raise ErroDoFluxo(f"{caminho}: precisa ser a saída de gh pr list --json number,title,headRefName,createdAt,mergedAt,state ({erro})") from erro


def de_video(pr):
    return bool(VIDEO.search(pr["title"]))


def primeiro(eventos, tipos, desde):
    achados = [hora(e["at"]) for e in eventos if e.get("kind") in tipos and hora(e["at"]) >= desde]
    return min(achados) if achados else None


def trecho_do_worker(worker, papel, eventos, criada):
    aberto = primeiro(eventos, ("spawned",), hora("1970-01-01T00:00:00+00:00"))
    if aberto is None:
        return None
    fins = [primeiro(eventos, ("report_written",), aberto), primeiro(eventos, ("closed", "gone"), aberto)]
    if papel == "implementar" and criada >= aberto:
        fins.append(criada)
    fins = [f for f in fins if f is not None]
    prontas = sorted(hora(e["at"]) for e in eventos if e.get("kind") == "pr_ready_review" and hora(e["at"]) >= aberto) if papel == "implementar" else []
    entradas = [hora(e["at"]) - timedelta(minutes=e.get("minutos") or 0) for e in eventos if e.get("kind") == "fila_espera" and hora(e["at"]) <= aberto]
    return {"worker": worker, "papel": papel, "aberto": aberto, "fim": min(fins) if fins else None, "entrou": min(entradas + [aberto]), "prontas": prontas}


def workers_da_pr(pr, eventos):
    numero = str(pr["number"])
    implementador = "home-" + pr["headRefName"].split("/", 1)[-1]
    achados = [(implementador, "implementar")] if implementador in eventos else []
    for worker in sorted(eventos):
        papel = PAPEL.match(worker)
        if papel and papel.group(2) == numero and worker != implementador:
            achados.append((worker, "revisar" if papel.group(1) == "rev" else "consertar"))
    return achados


def nome_da_espera(anterior, seguinte):
    if anterior == "consertar" and seguinte == "consertar":
        return "provar"
    return CHIEF


def conserto_do_implementador(eventos, numero, de, ate):
    feitos = [hora(e["at"]) for e in eventos if de < hora(e["at"]) <= ate and (e.get("kind") in TRABALHO or (e.get("kind") == "pr_ready_review" and str(e.get("number")) == numero))]
    if not feitos:
        return None
    avisos = [hora(e["at"]) for e in eventos if e.get("kind") == "told" and de <= hora(e["at"]) < max(feitos)]
    return min(avisos + feitos), max(feitos)


def vao(cursor, passo, anterior, contexto):
    implementador, numero = contexto
    fila = max(0, minutos(max(cursor, passo["entrou"]), passo["aberto"]))
    livre = passo["aberto"] - timedelta(minutes=fila)
    conserto = conserto_do_implementador(implementador, numero, cursor, livre) if anterior == "revisar" and passo["papel"] == "revisar" else None
    if conserto is None:
        trechos = [(nome_da_espera(anterior, passo["papel"]), max(0, minutos(cursor, livre)), passo["worker"])]
    else:
        trechos = [(CHIEF, minutos(cursor, conserto[0]), passo["worker"]), (CONSERTO_DO_IMPLEMENTADOR, minutos(*conserto), ""),
                   (CHIEF, minutos(conserto[1], livre), passo["worker"])]
    return [t for t in trechos + [(FILA, fila, passo["worker"])] if t[1] > 0]


def juntar(trechos):
    juntos = []
    for etapa, n, worker in trechos:
        if n <= 0:
            continue
        if juntos and juntos[-1][0] == etapa and etapa in (CHIEF, FILA):
            juntos[-1] = (etapa, juntos[-1][1] + n, worker)
        else:
            juntos.append((etapa, n, worker))
    return juntos


def passos_da_pr(pr, eventos, criada):
    passos = [trecho_do_worker(w, p, eventos.get(w, []), criada) for w, p in workers_da_pr(pr, eventos)]
    passos = sorted((p for p in passos if p), key=lambda p: p["aberto"])
    for passo, seguinte in zip(passos, passos[1:]):
        antes = [t for t in passo.get("prontas", []) if t < seguinte["aberto"]]
        if antes and passo["fim"] and max(antes) > passo["fim"]:
            passo["fim"] = max(antes)
    return passos


def medir_pr(pr, eventos, agora):
    criada = hora(pr["createdAt"].replace("Z", "+00:00"))
    mesclada = hora(pr["mergedAt"].replace("Z", "+00:00")) if pr.get("mergedAt") else None
    passos = passos_da_pr(pr, eventos, criada)
    implementador = next((eventos.get(p["worker"], []) for p in passos if p["papel"] == "implementar"), [])
    trechos, cursor, anterior, consertos = [], None, None, 0
    for passo in passos:
        papel = passo["papel"]
        if papel == "consertar":
            consertos += 1
            papel = "consertar" if consertos == 1 else "consertar de novo"
        if cursor is not None:
            trechos += vao(cursor, passo, anterior, (implementador, str(pr["number"])))
        inicio = passo["aberto"] if cursor is None else max(cursor, passo["aberto"])
        fim = passo["fim"] or mesclada or agora
        trechos.append((papel, max(0, minutos(inicio, fim)), passo["worker"]))
        cursor, anterior = max(cursor or fim, fim), passo["papel"]
    if cursor is None:
        cursor = criada
    if mesclada:
        trechos.append(("mesclar" if anterior in (None, "implementar") else PROVAR_E_MESCLAR, max(0, minutos(cursor, mesclada)), ""))
    elif pr.get("state") == "OPEN":
        trechos.append((EM_ABERTO, max(0, minutos(cursor, agora)), ""))
    trechos = juntar(trechos)
    inicio = passos[0]["aberto"] if passos else criada
    fim = mesclada or (agora if pr.get("state") == "OPEN" else cursor)
    return {"pr": pr["number"], "titulo": pr["title"], "mesclada": bool(mesclada), "total_min": max(0, minutos(inicio, fim)),
            "trechos": [{"etapa": n, "minutos": m, "worker": w} for n, m, w in trechos], "desvios": desvios(pr, passos, trechos)}


def desvios(pr, passos, trechos):
    achados = []
    revisoes = [p["worker"] for p in passos if p["papel"] == "revisar"]
    if len(revisoes) > 1:
        achados.append(f"{len(revisoes)} revisões ({', '.join(revisoes)})")
    consertos = [p["worker"] for p in passos if p["papel"] == "consertar"]
    if len(consertos) > 2:
        achados.append(f"{len(consertos)} consertos ({', '.join(consertos)})")
    nova = FIX_EM_PR_NOVA.match(pr["headRefName"])
    if nova and nova.group(1) != str(pr["number"]):
        achados.append(f"PR nova para o conserto da #{nova.group(1)}")
    for etapa, n, worker in trechos:
        if etapa == CHIEF and n >= ESPERA_QUE_E_DESVIO:
            achados.append(f"espera pelo chief de {duracao(n)} antes de {worker}")
    return achados


def medir(prs, eventos, agora, so_video=True):
    escolhidas = [pr for pr in prs if not so_video or de_video(pr)]
    return [medir_pr(pr, eventos, agora) for pr in sorted(escolhidas, key=lambda p: p["number"])]


def soma_por_etapa(medidas):
    soma = {}
    for m in medidas:
        for t in (t for t in m["trechos"] if t["etapa"] != EM_ABERTO):
            soma[t["etapa"]] = soma.get(t["etapa"], 0) + t["minutos"]
    return soma


def contar_desvios(medidas):
    tipos = {"segunda revisão": "revisões (", "PR nova para o conserto": "PR nova", "espera pelo chief": "espera pelo chief", "mais de 2 consertos": "consertos ("}
    return {nome: sum(1 for m in medidas if any(marca in d for d in m["desvios"])) for nome, marca in tipos.items()}


def duracao(m):
    return f"{m // 60}h{m % 60:02d}"


def linhas(medidas):
    saida = []
    for m in medidas:
        partes = ", ".join(f"{t['etapa']} {duracao(t['minutos'])}" for t in m["trechos"] if t["minutos"])
        marca = " | desvios: " + "; ".join(m["desvios"]) if m["desvios"] else ""
        saida.append(f"#{m['pr']} {duracao(m['total_min'])}: {partes}{marca}")
    soma = soma_por_etapa(medidas)
    total = sum(soma.values()) or 1
    abertas = sum(t["minutos"] for m in medidas for t in m["trechos"] if t["etapa"] == EM_ABERTO)
    saida.append(f"{len(medidas)} PRs de vídeo; fora da soma, {duracao(abertas)} de PRs ainda abertas; tempo somado por etapa: " + ", ".join(f"{e} {duracao(n)} ({round(100 * n / total)}%)" for e, n in sorted(soma.items(), key=lambda x: -x[1])))
    saida.append("PRs com desvio: " + ", ".join(f"{nome} {n}" for nome, n in contar_desvios(medidas).items()))
    return saida
