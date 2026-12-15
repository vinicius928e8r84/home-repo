import json
import os

Fail = None
crew = None

REPO = "PerpetualMiner"
ROTULO_DA_ISSUE_DO_PM = "publicacao-atrasada"
INTERVALO = 600
EVENTO = "atraso_no_lead"
FILTRO = '.[] | select(.pull_request | not) | "\\(.number)\\t\\(.title)"'


def arquivo():
    return os.path.join(crew.STATE, "_atraso.json")


def buscar():
    logins = crew.module("logins")
    slug = logins.slug_do_repo(REPO)
    codigo, saida, erro = logins.gh(["repos/%s/issues?labels=%s&state=open&per_page=50" % (slug, ROTULO_DA_ISSUE_DO_PM), "--jq", FILTRO])
    if codigo != 0:
        raise logins.Indisponivel("gh api %s: %s" % (REPO, erro.strip() or "falhou"))
    achadas = [linha.split("\t", 1) for linha in saida.splitlines() if linha.strip()]
    return [dict(number=int(numero), title=titulo) for numero, titulo in achadas]


def avisar(abertas, avisadas):
    for issue in abertas:
        if issue["number"] not in avisadas:
            crew.emit(EVENTO, REPO, repo=REPO, number=issue["number"], title=issue["title"])


def ler():
    dados = crew.file_state(arquivo())
    return dados if isinstance(dados, dict) else {}


def refresh():
    anterior = ler()
    if crew.time.time() - anterior.get("t", 0) < INTERVALO:
        return anterior
    try:
        abertas = buscar()
    except (Fail, crew.module("logins").Indisponivel) as e:
        dados = dict(anterior, t=crew.time.time(), erro=getattr(e, "error", str(e)))
    else:
        avisadas = anterior.get("avisadas", [])
        avisar(abertas, avisadas)
        dados = dict(t=crew.time.time(), abertas=abertas, avisadas=sorted(set(avisadas) | {i["number"] for i in abertas}))
    crew.write_text(arquivo(), json.dumps(dados, ensure_ascii=False))
    return dados


def aberta(numero):
    return any(i["number"] == numero for i in ler().get("abertas", []))


def linhas():
    dados = ler()
    if crew.time.time() - dados.get("t", 0) >= INTERVALO:
        crew.module("logins").atualizar_em_segundo_plano()
    abertas = dados.get("abertas", [])
    return ["ATRASO NO LEAD: " + ", ".join("#%d" % i["number"] for i in abertas), ""] if abertas else []
