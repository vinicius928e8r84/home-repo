import json
import os

Fail = None
crew = None

PARAS = ("chief", "dono")
LABEL = {"chief": "Pergunta", "dono": "Decisão"}
LETTER = {"chief": "P", "dono": "D"}
NEXT = "keep working on everything that does not depend on this; the answer arrives as a [chief] message"
UNKNOWN_CHIEF = "the chief's pane is unknown because the watcher is not running; the chief learns it from `mesa`"


def para_of(entry):
    return entry.get("para") or "dono"


def label(entry):
    return LABEL[para_of(entry)]


def next_id(para):
    letter = LETTER[para]
    numeros = [int(key[1:]) for key in crew.decisions() if key.startswith(letter) and key[1:].isdigit()]
    return "%s%d" % (letter, 1 + max(numeros, default=0))


def chief_pane():
    try:
        return json.loads(crew.file_text(crew.HEARTBEAT))["chief"]
    except (ValueError, KeyError, TypeError):
        return None


def wake(text):
    pane = chief_pane()
    if not pane:
        return False
    try:
        crew.tell_chief(pane, text)
    except OSError:
        return False
    return True


def register(name, repo, ask, para):
    if para not in PARAS:
        raise ValueError("para must be one of %s" % ", ".join(PARAS))
    question, recommend = ask["question"], ask.get("recommend")
    with crew.module("crew_fila").trancar(crew.DECISIONS, "ask", "a lista de perguntas está trancada"):
        repetida = crew.module("crew_visto").ja_pedida(ask)
        entry = repetida or dict(id=next_id(para), at=crew.now(), worker=name, repo=repo, question=question, recommend=recommend, status="open", para=para)
        entry.update({k: v for k, v in ask.items() if v and k not in entry and k != "so_aberta"})
        if not repetida:
            crew.log_decision(entry)
    crew.module("crew_visto").avisar_do_pedido(entry, "decision_needed" if para == "dono" else "question_for_chief", bool(repetida))
    return entry


def freio(para, pergunta, login_mudou):
    if para == "dono":
        crew.module("logins").barrar(pergunta, login_mudou)


def ask(a):
    name = a.worker or os.environ.get("CREW_AGENT_NAME")
    if name:
        repo = crew.read_meta(name)["repo"]
    elif a.repo:
        name, repo = "chief", a.repo
    else:
        raise Fail("ask", "run this from a worker's pane, or pass --worker, or --repo for a decision of the chief's own")
    para = a.para or ("dono" if name == "chief" else "chief")
    if name == "chief" and para == "chief":
        raise Fail("ask", "the chief has no one above it but the owner: use --para dono")
    freio(para, a.question, getattr(a, "login_mudou", None))
    pedido = dict(crew.module("crew_decisoes").detalhes(a, para), question=a.question, recommend=a.recommend, login_mudou=getattr(a, "login_mudou", None))
    entry = register(name, repo, pedido, para)
    return dict(ok=True, id=entry["id"], para=para, next=NEXT)


def notice(who, message):
    if crew.module("crew_empurrar").destino() or chief_pane() == "maquina":
        crew.emit("told_chief", who, message=message)
        return
    if not chief_pane():
        raise Fail("tell", UNKNOWN_CHIEF)
    if not wake("[time] %s avisa o chief: %s" % (who, message)):
        raise Fail("tell", "could not write to the chief's inbox")
    crew.emit("told_chief", who, message=message)


def entregar(entry, answer):
    if entry["worker"] == "chief":
        return "a decision of the chief's own: act on it"
    if not os.path.exists(crew.meta_path(entry["worker"])):
        return "not delivered: the worker no longer exists (no meta.json)"
    meta = crew.read_meta(entry["worker"])
    if meta.get("closed") or crew.worker_state(meta) == "gone" or (not meta.get("host") and crew.module("crew_causa").morto(crew.file_state(meta["state_file"]))):
        return "not delivered: the worker is closed or its Pi is gone"
    crew.send("prompt", meta["pane"], "[chief] %s %s (%s): %s" % (label(entry), entry["id"], entry["question"], answer))
    return None


def tell(a):
    notice(os.environ.get("CREW_AGENT_NAME") or "chief", a.message)
    return dict(ok=True, para="chief", delivered=True, note="a notice only; to get an answer use `ask --para chief`")


def open_questions(open_entries):
    return [d for d in open_entries if para_of(d) == "chief"]


def open_for_owner(open_entries):
    return [d for d in open_entries if para_of(d) == "dono"]


def fechar_perguntas(nome):
    for d in open_questions(crew.decisions().values()):
        if d["worker"] == nome and d.get("status") == "open":
            crew.log_decision(dict(id=d["id"], status="closed", closed_at=crew.now(), reason="Worker fechado com PR mesclada."))


def a_caminho(entry):
    return entry.get("entrega") in ("indo", "voltou") and entry.get("via") != "pagina"


def mesma_do_chief(entry, texto):
    return entry.get("answer") == texto and entry.get("via") != "pagina"


def fechar_com(ident, texto):
    with crew.module("crew_decisoes").trancado():
        entry = crew.decisions().get(ident)
        if not entry:
            raise Fail("answer", "no decision %r (see `mesa`)" % ident)
        if entry.get("status") == "closed":
            raise Fail("answer", "%s: %s" % (ident, entry["reason"]))
        if entry.get("status") != "open" and not mesma_do_chief(entry, texto):
            raise Fail("answer", "%s was already answered: %s%s" % (ident, entry.get("answer"), " (delivery did not finish: repeat the same answer)" if a_caminho(entry) else ""))
        if entry.get("status") != "open" and not a_caminho(entry):
            return entry, None
        feito = dict(crew.module("crew_decisoes").LIMPA, id=ident, entrega="indo", status="answered", answered_at=crew.module("crew_decisoes").agora().isoformat(), answer=texto)
        crew.module("crew_decisoes").gravar(feito)
    return entry, feito


def reabrir(feito):
    with crew.module("crew_decisoes").trancado():
        if crew.decisions()[feito["id"]].get("answered_at") == feito["answered_at"]:
            crew.module("crew_decisoes").gravar(dict(id=feito["id"], status="open", answered_at=None, answer=None, entrega=None))


def nao_chegou(volta):
    nota = volta.get("note") if isinstance(volta, dict) else volta
    return (nota or "").startswith("not delivered")


def responder_e_levar(ident, texto, levar):
    entry, feito = fechar_com(ident, texto)
    if feito is None:
        return entry, None, True
    try:
        volta = levar(entry)
    except (Fail, OSError, KeyError, ValueError):
        reabrir(feito)
        raise
    gravou = crew.module("crew_decisoes").gravar_se(ident, "answered_at", feito["answered_at"], entrega="voltou" if nao_chegou(volta) else "feita")
    if gravou or crew.decisions()[ident].get("answer") != texto:
        crew.emit("decision_answered", entry["worker"], id=ident, answer=texto)
    return entry, volta, False


def answer(a):
    entry, note, repetida = responder_e_levar(a.id.upper(), a.answer, lambda entry: entregar(entry, a.answer))
    return dict(ok=True, id=entry["id"], worker=entry["worker"], delivered=note is None, note=note, repetida=repetida)


def questions_lines(open_entries, tudo):
    mine = sorted(open_questions(open_entries), key=lambda d: d["at"])
    out = ["## Perguntas ao chief (%d)" % len(mine)]
    for d in mine:
        if not tudo:
            out.append("- **%s** [%s · %s] %s" % (d["id"], d["repo"], d["worker"], crew.first_line(d["question"])))
            continue
        out.append("- **%s** [%s · %s] %s" % (d["id"], d["repo"], d["worker"], d["question"]))
        out.append("  - recomendação do worker: %s" % (d.get("recommend") or "nenhuma"))
        out.append("  - pedida %s. Responder: `python scripts/crew.py answer %s \"...\"`" % (crew.ago(d["at"]), d["id"]))
    return out + [""]
