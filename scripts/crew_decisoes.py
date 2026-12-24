import datetime
import json
import os
import re

Fail = None
crew = None

GRACA_S = 30
QUIETO_S = 20
TETO_DO_DIA = 8
VIRADA_DO_DIA_H = 5
VELHA_DIAS = 7
RESPONDIDAS_H = 48
RESPONDIDAS_MAX = 20
TEXTO_MAX = 5000
AVISO_MAX = 1500
TIPOS = {"gasto": "gastar", "publicar": "publicar", "merge": "juntar ao código principal"}
SESSAO = re.compile(r"/session/([0-9a-f]{8,})")
CAMPOS = ("titulo", "opcoes", "recomendada", "pagina", "prazo", "trava", "tipo", "efeito")
RECOMENDADO = "Fazer o recomendado"
NEGA = ("não", "nao")
CACHE = {}


def argumentos(s):
    s.add_argument("--titulo", help="with --para dono: the short line the owner reads first")
    s.add_argument("--opcoes", help="with --para dono: the buttons, split by | (\"Sim|Não\")")
    s.add_argument("--recomendada", help="with --para dono: which of the --opcoes is recommended")
    s.add_argument("--pagina", metavar="URL", help="with --para dono: the Lavish page to open; its submit answers the decision by itself")
    s.add_argument("--prazo", metavar="AAAA-MM-DDTHH:MM", help="with --para dono: until when the answer is needed")
    s.add_argument("--trava", help="with --para dono: what stands still until the owner answers")
    s.add_argument("--tipo", choices=tuple(TIPOS), help="with --para dono: an approval that spends, publishes or merges; needs --efeito and --opcoes")
    s.add_argument("--efeito", help="with --tipo: in plain words, what happens if the owner says yes")


def recusar(motivo):
    raise Fail("ask", motivo)


def conferir_prazo(prazo):
    try:
        return datetime.datetime.fromisoformat(prazo).astimezone().isoformat(timespec="minutes")
    except ValueError:
        return recusar("--prazo precisa ser AAAA-MM-DDTHH:MM, e veio %r" % prazo)


def conferir_opcoes(feito):
    if feito.get("recomendada") and feito["recomendada"] not in feito.get("opcoes", []):
        recusar("--recomendada precisa ser uma das --opcoes")
    if feito.get("tipo") and not (feito.get("efeito") and feito.get("opcoes")):
        recusar("--tipo %s pede --efeito (o que acontece se o dono aprovar) e --opcoes" % feito["tipo"])


def detalhes(a, para):
    feito = {campo: getattr(a, campo, None) for campo in CAMPOS if getattr(a, campo, None)}
    if feito and para != "dono":
        recusar("--%s só vale com --para dono" % next(iter(feito)))
    if "opcoes" in feito:
        feito["opcoes"] = [o.strip() for o in feito["opcoes"].split("|") if o.strip()]
    conferir_opcoes(feito)
    if "prazo" in feito:
        feito["prazo"] = conferir_prazo(feito["prazo"])
    if "pagina" in feito and not SESSAO.search(feito["pagina"]):
        recusar("--pagina precisa ser o endereço de uma sessão do Lavish (.../session/<chave>)")
    return feito


def agora():
    return datetime.datetime.now().astimezone()


def hora(texto):
    return datetime.datetime.fromisoformat(texto.replace("Z", "+00:00")).astimezone()


def segundos_desde(texto):
    return (agora() - hora(texto)).total_seconds()


def dia(momento):
    return (momento - datetime.timedelta(hours=VIRADA_DO_DIA_H)).date()


def trancado():
    return crew.module("crew_fila").trancar(crew.DECISIONS, "decisoes", "a lista de perguntas está trancada")


def gravar(entrada):
    os.makedirs(crew.STATE, exist_ok=True)
    with open(crew.DECISIONS, "ab+") as f:
        if f.tell():
            f.seek(-1, os.SEEK_END)
            if f.read(1) != b"\n":
                f.write(b"\n")
        f.write(json.dumps(entrada, ensure_ascii=False).encode("utf-8") + b"\n")
        f.flush()
        os.fsync(f.fileno())


def arquivo_do_lavish():
    return os.environ.get("CREW_LAVISH_STATE") or os.path.join(crew.module("crew_mesa").pasta(), "lavish", "state.json")


def sessoes():
    caminho = arquivo_do_lavish()
    try:
        marca = (caminho, os.stat(caminho).st_mtime_ns)
        if CACHE.get("marca") != marca:
            with open(caminho, encoding="utf-8") as f:
                CACHE.update(lidas=json.load(f)["sessions"], marca=marca)
    except (OSError, ValueError, KeyError):
        return None
    return CACHE["lidas"]


def sessao_de(d, abertas):
    return (abertas or {}).get(SESSAO.search(d["pagina"]).group(1)) if d.get("pagina") else None


def do_dono():
    return [d for d in crew.decisions().values() if crew.module("crew_conversa").para_of(d) == "dono" and d.get("question")]


def abertas():
    return [d for d in do_dono() if d.get("status") == "open"]


def maquina_de(d):
    return crew.module("crew_frota").maquina_do_pedido(d["id"])


def envios(d, sessao):
    desde = hora(d.get("reaberta_at") or d["at"])
    return [c for c in (sessao or {}).get("chat") or [] if c.get("role") == "user" and c.get("text") and hora(c["at"]) > desde]


def worker_fechado(d):
    nome = d["worker"]
    if nome == "chief" or maquina_de(d)[0]:
        return False
    return not os.path.exists(crew.meta_path(nome)) or bool(crew.read_meta(nome).get("closed"))


def por_que_fora(d, lavish):
    if d.get("reaberta_at"):
        return None
    if worker_fechado(d):
        return "o agente que perguntou já fechou"
    if segundos_desde(d["at"]) > VELHA_DIAS * 86400:
        return "foi feita há mais de %d dias" % VELHA_DIAS
    if d.get("pagina") and lavish is not None:
        sessao = sessao_de(d, lavish)
        if not envios(d, sessao) and (sessao is None or sessao.get("status") == "ended"):
            return "a página foi fechada sem resposta"
    return None


def urgencia(d):
    return (d.get("prazo") is None, hora(d["prazo"]).timestamp() if d.get("prazo") else 0, not d.get("trava"), hora(d["at"]).timestamp())


def vence_hoje(d):
    return bool(d.get("prazo")) and dia(hora(d["prazo"])) <= dia(agora())


def separar():
    lavish = sessoes()
    fora, dentro = [], []
    for d in sorted(abertas(), key=urgencia):
        motivo = por_que_fora(d, lavish)
        if motivo:
            fora.append((d, motivo))
        elif not envios(d, sessao_de(d, lavish)):
            dentro.append(d)
    return dentro, fora


def respondidas_hoje():
    return sum(1 for d in do_dono() if d.get("status") == "answered" and d.get("via") == "pagina" and dia(hora(d["answered_at"])) == dia(agora()))


def com_teto(dentro):
    vagas = max(0, int(os.environ.get("CREW_DECISOES_TETO") or TETO_DO_DIA) - respondidas_hoje())
    cabem = {d["id"] for d in dentro[:vagas]}
    mostrar = [d for d in dentro if d["id"] in cabem or vence_hoje(d) or d.get("reaberta_at")]
    return mostrar, [d for d in dentro if d not in mostrar]


def opcoes_de(d):
    return d.get("opcoes") or ([RECOMENDADO] if d.get("recommend") and not d.get("pagina") else [])


def titulo_de(d):
    return d.get("titulo") or re.split(r"(?<=[.?!])\s", " ".join(d["question"].split()))[0]


def cartao(d, lavish):
    sessao = sessao_de(d, lavish)
    viva = lavish is None or (sessao or {}).get("status", "ended") != "ended"
    titulo, inteira = titulo_de(d), " ".join(d["question"].split())
    return dict(id=d["id"], versao=d.get("reaberta_at") or d["at"], titulo=titulo, texto="" if inteira == titulo else inteira, recomenda=d.get("recommend") or "",
                opcoes=opcoes_de(d), recomendada=d.get("recomendada") or (None if d.get("opcoes") else RECOMENDADO), pagina=d.get("pagina") if viva else None,
                prazo=d.get("prazo"), trava=d.get("trava") or "", tipo=d.get("tipo"), efeito=d.get("efeito") or "")


def respondidas():
    feitas = [d for d in do_dono() if d.get("status") == "answered" and segundos_desde(d["answered_at"]) < RESPONDIDAS_H * 3600]
    feitas.sort(key=lambda d: hora(d["answered_at"]), reverse=True)
    return [dict(id=d["id"], titulo=titulo_de(d), resposta=d.get("answer") or "", quando=d["answered_at"]) for d in feitas[:RESPONDIDAS_MAX]]


def lista():
    lavish = sessoes()
    mostrar, esperam = com_teto(separar()[0])
    return dict(faltam=[cartao(d, lavish) for d in mostrar], esperam=len(esperam), respondidas=respondidas())


def compor(d, pedido):
    opcao, texto = pedido.get("opcao"), pedido.get("texto") or ""
    if not isinstance(texto, str) or len(texto) > TEXTO_MAX:
        raise Fail("responder", "o texto passou de %d letras" % TEXTO_MAX)
    texto = " ".join(texto.split())
    if opcao is None and not texto:
        raise Fail("responder", "a resposta veio vazia")
    if opcao is None:
        return "O dono comentou, sem aprovar: " + texto if d.get("tipo") else texto
    if opcao not in opcoes_de(d):
        raise Fail("responder", "essa opção não existe mais; recarregue a página")
    resposta = opcao
    if d.get("tipo") and opcao.casefold() not in NEGA:
        if pedido.get("confirmado") is not True:
            raise Fail("responder", "falta confirmar que você aprova %s" % TIPOS[d["tipo"]])
        resposta += " (aprovou exatamente isto: %s)" % d["efeito"]
    return resposta + (". O dono acrescentou: " + texto if texto else "")


def achar(ident):
    d = crew.decisions().get(ident) if isinstance(ident, str) else None
    if not d or crew.module("crew_conversa").para_of(d) != "dono":
        raise Fail("responder", "essa pergunta não existe")
    return d


def responder(pedido):
    with trancado():
        d = achar(pedido.get("id"))
        resposta = compor(d, pedido)
        if d.get("status") == "answered" and d.get("answer") == resposta:
            return dict(ok=True, id=d["id"])
        if d.get("status") != "open":
            raise Fail("responder", "essa pergunta já foi respondida")
        if pedido.get("versao") != (d.get("reaberta_at") or d["at"]):
            raise Fail("responder", "a pergunta mudou; recarregue a página")
        gravar(dict(id=d["id"], status="answered", answered_at=crew.now(), answer=resposta, via="pagina", entrega="pendente", nota=None))
    return dict(ok=True, id=d["id"])


def desfazer(pedido):
    with trancado():
        d = achar(pedido.get("id"))
        if d.get("status") != "answered":
            raise Fail("desfazer", "essa pergunta já está aberta")
        avisado = d.get("entrega") != "pendente"
        volta = dict(id=d["id"], status="open", reaberta_at=agora().isoformat(), answer=None, entrega=None, via=None)
        if avisado:
            volta["desfeita"] = d.get("answer") or ""
        gravar(volta)
    return dict(ok=True, id=d["id"], avisado=avisado)


def levar(d, texto, desfeita):
    maquina, local = maquina_de(d)
    if not maquina:
        return crew.module("crew_conversa").entregar(d, texto)
    argv = ["tell", "--", d["worker"], "Decisão %s: %s" % (local, texto)] if desfeita else ["answer", "--", local, texto]
    return crew.module("crew_frota").repassar(maquina, argv).get("note")


def ao_agente(d, texto, desfeita=False):
    try:
        return levar(d, texto, desfeita)
    except (Fail, OSError, KeyError, ValueError) as e:
        return "not delivered: %s" % (getattr(e, "error", None) or e)


def ao_chief(texto):
    crew.tell_chief(crew.module("crew_conversa").chief_pane(), texto)


def curta(d):
    resposta = d["answer"]
    return resposta if len(resposta) <= AVISO_MAX else resposta[:AVISO_MAX] + "... (inteira em `crew.py decisoes %s`)" % d["id"]


def entregar_desfeita(d):
    texto = "o dono DESFEZ a resposta «%s». Pare o que começou por causa dela e espere a nova." % d["desfeita"][:AVISO_MAX]
    nota = ao_agente(d, texto, desfeita=True)
    ao_chief("[decisões] %s (%s, %s): %s%s" % (d["id"], titulo_de(d), d["worker"], texto, " [%s]" % nota if nota else ""))
    gravar(dict(id=d["id"], desfeita=None))


def entregar_resposta(d):
    nota = d.get("nota")
    if d["entrega"] == "pendente":
        nota = ao_agente(d, d["answer"])
        gravar(dict(id=d["id"], entrega="agente", nota=nota))
        crew.emit("decision_answered", d["worker"], id=d["id"], answer=d["answer"])
    ao_chief("[decisões] o dono respondeu %s (%s, %s): %s%s" % (d["id"], titulo_de(d), d["worker"], curta(d), " [%s]" % nota if nota else ""))
    gravar(dict(id=d["id"], entrega="feita"))


def recolher_das_paginas():
    lavish = sessoes()
    for d in abertas():
        novos = envios(d, sessao_de(d, lavish))
        if novos and segundos_desde(novos[-1]["at"]) >= QUIETO_S:
            texto = "\n".join("- " + c["text"] for c in novos)
            gravar(dict(id=d["id"], status="answered", answered_at=crew.now(), answer=texto, via="pagina", entrega="pendente", nota=None, da_pagina=len(novos)))


def avisar_as_que_sairam():
    for d, motivo in separar()[1]:
        if d.get("fora") != motivo:
            ao_chief("[decisões] %s saiu da lista do dono sem resposta: %s («%s»). Refaça a pergunta, ou feche com `crew.py answer %s \"...\"`" % (
                d["id"], motivo, titulo_de(d)[:120], d["id"]))
            gravar(dict(id=d["id"], fora=motivo))


def rodada():
    with trancado():
        recolher_das_paginas()
        for d in do_dono():
            if d.get("desfeita") is not None:
                entregar_desfeita(d)
            esperou = d.get("da_pagina") or segundos_desde(d.get("answered_at") or crew.now()) >= GRACA_S
            if d.get("status") == "answered" and d.get("entrega") in ("pendente", "agente") and esperou:
                entregar_resposta(d)
        avisar_as_que_sairam()


def comando(a):
    if a.servir:
        return crew.module("crew_decisoes_servidor").servir(a.porta, a.origem or [])
    if a.id:
        return dict(ok=True, decisao=achar(a.id.upper()))
    dentro, fora = separar()
    mostrar, esperam = com_teto(dentro)
    resumo = lambda d: dict(id=d["id"], worker=d["worker"], titulo=titulo_de(d)[:120], prazo=d.get("prazo"))
    return dict(ok=True, faltam=[resumo(d) for d in mostrar], esperam=[resumo(d) for d in esperam], fora=[dict(resumo(d), motivo=m) for d, m in fora])
