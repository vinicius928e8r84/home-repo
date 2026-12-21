import datetime

Fail = None
crew = None

PARADO_HA = 20


def por_que(m):
    snap = m["_snap"]
    motivos = ((m.get("error"), lambda: "erro ao abrir: %s" % m["error"]["error"]),
               (snap["state"] == "gone" and not snap["report"], lambda: "o painel fechou sem relatório"),
               (snap["state"] == "gone", lambda: "o painel fechou"),
               (snap["not_pi"], lambda: "o agente do painel é %s, não Pi" % snap["agent"]),
               (snap["unstarted"], lambda: "o painel abriu mas o Pi nunca começou (0 turnos)"),
               (snap["stalled"], lambda: "sem progresso há mais de %d min (a tela e os commits não mudaram)" % PARADO_HA))
    return next((texto() for vale, texto in motivos if vale), "parou sem relatório e sem pedir decisão")


def grupo_de(meta, snap, abertas):
    if meta.get("error") or snap["state"] in ("gone", "starting") or snap["stalled"] or snap["not_pi"]:
        return "trouble"
    if snap["state"] == "working":
        return "running"
    if snap["report"]:
        return "review"
    return "running" if any(d["worker"] == meta["name"] for d in abertas) else "trouble"


def separar(everyone, abertas):
    grupos = dict(running=[], review=[], trouble=[])
    for meta in everyone:
        if meta.get("closed"):
            continue
        snap = crew.snapshot(meta, False, PARADO_HA)
        meta["_snap"], meta["_result"] = snap, crew.result_of(meta)
        grupos[grupo_de(meta, snap, abertas)].append(meta)
    return grupos


def enxuto(m):
    if m.get("ilegivel"):
        return dict(name=m["name"], state="ilegível", meta=m["caminho"], error=m["ilegivel"])
    return dict(name=m["name"], repo=m["repo"], type=m["type"], task=m["task"], state=m["_snap"]["state"], result=m["_result"], report=m["report"],
                branch=m["branch"], merged=m["_snap"]["merged"], frente=m.get("frente"))


def vista_enxuta(v):
    return dict({k: v[k] for k in ("repo", "numero", "titulo", "tipo", "aberta", "url", "estado", "proximo", "espera")},
                tarefas=[t["nome"] for t in v["tarefas"]])


def como_json(grupos, abertas, decisoes, frentes):
    vistas, avulsas = frentes
    return dict(ok=True, decisions=decisoes, questions=crew.module("crew_conversa").open_questions(abertas),
                frentes=[vista_enxuta(v) for v in vistas], avulsas=[t["nome"] for t in avulsas],
                **{chave: [enxuto(m) for m in lista] for chave, lista in grupos.items()})


def linhas_das_decisoes(decisoes):
    out = ["## Decisões esperando por você (%d)" % len(decisoes)]
    for d in sorted(decisoes, key=lambda d: d["at"]):
        out.append("- **%s** [%s · %s] %s" % (d["id"], d["repo"], d["worker"], d["question"]))
        if d.get("recommend"):
            out.append("  - recomendação do worker: %s" % d["recommend"])
        out.append("  - pedida %s. Responder: `python scripts/crew.py answer %s \"...\"`" % (crew.ago(d["at"]), d["id"]))
    return out + [""]


def linha_com_problema(m):
    if m.get("ilegivel"):
        return "- **%s** %s" % (m["name"], m["ilegivel"])
    return "- **%s** [%s] %s" % (m["name"], m["repo"], por_que(m))


def linhas_dos_workers(grupos):
    out = ["## Rodando agora (%d)" % len(grupos["running"])]
    for m in grupos["running"]:
        estado = "trabalhando" if m["_snap"]["state"] == "working" else "parado, esperando a sua decisão"
        out.append("- **%s** [%s · %s · %s] %s, aberto %s: %s" % (m["name"], m["repo"], m["type"], m["model"].split("/")[-1], estado, crew.ago(m["started"]),
                                                              crew.first_line(m.get("request", m["task"]))))
    out += ["", "## Prontos para você revisar (%d)" % len(grupos["review"])]
    for m in grupos["review"]:
        mesclada = "já entrou na base; pode fechar" if m["_snap"]["merged"] else "ainda não entrou na base"
        out += ["- **%s** [%s] %s" % (m["name"], m["repo"], m["_result"]), "  - relatório: `%s` · branch `%s` (%s)" % (m["report"], m["branch"], mesclada)]
    out.append("")
    if grupos["trouble"]:
        out.append("## Com problema (%d)" % len(grupos["trouble"]))
        out += [linha_com_problema(m) for m in grupos["trouble"]]
        out.append("")
    return out


def linhas_da_cota_e_das_maquinas():
    mesa = crew.module("crew_mesa")
    out = ["## Cota"] + ["- %s" % item for item in mesa.itens_da_cota()]
    out += ["", "## Máquinas"] + ["- %s" % mesa.linha_da_maquina(m) for m in crew.module("crew_recursos").MAQUINAS]
    return out + [""]


def linha_do_repo(repo, everyone, decisoes):
    mine = [m for m in everyone if m["repo"] == repo]
    if not mine:
        return "- **%s**: nenhum trabalho do Time ainda." % repo
    live = [m for m in mine if not m.get("closed")]
    done = sorted((m for m in mine if m.get("closed")), key=lambda m: m["closed"])
    pending = len([d for d in decisoes if d["repo"] == repo])
    line = "- **%s**: %d aberto(s), %d decisão(ões) pendente(s)." % (repo, len(live), pending)
    if done:
        last = done[-1]
        line += " Último fechado: %s (%s): %s" % (last["name"], crew.ago(last["closed"]), crew.result_of(last) or "sem relatório")
    return line


def linhas_para_colar(decisoes):
    out = ["## Cole no fim da sua mensagem ao dono", "", "**Suas decisões**" + ("" if decisoes else ": nenhuma.")]
    for d in sorted(decisoes, key=lambda d: d["at"]):
        out += ["- **%s** [%s] %s" % (d["id"], d["repo"], d["question"]), "  - Recomendação: %s" % (d.get("recommend") or "nenhuma")]
    return out


def texto(a, frentes):
    everyone = crew.workers(True)
    abertas = [d for d in crew.decisions().values() if d.get("status") == "open"]
    decisoes = crew.module("crew_conversa").open_for_owner(abertas)
    grupos = separar(everyone, abertas)
    grupos["trouble"] += crew.ilegiveis()
    if a.json:
        return como_json(grupos, abertas, decisoes, frentes)
    out = crew.module("crew_atraso").linhas() + ["# Mesa: %s" % datetime.datetime.now().strftime("%d/%m %H:%M"), ""]
    out += crew.module("crew_dono").linhas(decisoes) + [crew.module("logins").linha(), ""] + crew.module("crew_conversa").questions_lines(abertas)
    out += linhas_das_decisoes(decisoes) + crew.module("crew_quadro").linhas_das_frentes(*frentes) + linhas_dos_workers(grupos)
    out += crew.module("crew_orfas").linhas()
    out += crew.module("crew_frota").linhas_do_board() + linhas_da_cota_e_das_maquinas()
    out += ["## Onde você parou em cada projeto"] + [linha_do_repo(r, everyone, decisoes) for r in sorted(crew.load("repos.json"))] + [""]
    return "\n".join(out + linhas_para_colar(decisoes))
