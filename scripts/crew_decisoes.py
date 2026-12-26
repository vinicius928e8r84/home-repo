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
RECOMENDADO = "Fazer o recomendado"
TELA_MAX_MS = 3_600_000
CACHE = {}
LIMPA = dict(chief_leu_at=None, andamento_at=None, feita_at=None, opcao=None, evento=None, via=None, entrega=None, nota=None, da_pagina=None, complemento=None, imagens=None)


def argumentos_do_comando(s):
    s.add_argument("--andamento", action="store_true", help="tell the owner's page that work on his answer started")
    s.add_argument("--volta", metavar="URL", help="with --servir: where the Encerrar button takes the owner")
    s.add_argument("--feita", action="store_true", help="tell the owner's page that what he answered is done")


def argumentos(s):
    s.add_argument("--slide", metavar="JSON", help="with --para dono: the file that fills the owner's slide (docs/decisoes.md)")


def detalhes(a, para):
    caminho = getattr(a, "slide", None)
    if not caminho:
        return {}
    if para != "dono":
        raise Fail("ask", "--slide só vale com --para dono")
    return crew.module("crew_slide").preparar(caminho)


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
    anexar(crew.DECISIONS, entrada)


def anexar(caminho, entrada):
    with open(caminho, "ab+") as f:
        if f.tell():
            f.seek(-1, os.SEEK_END)
            if f.read(1) != b"\n":
                f.write(b"\n")
        f.write(json.dumps(entrada, ensure_ascii=False).encode("utf-8") + b"\n")
        f.flush()
        os.fsync(f.fileno())


def sincronizar(caminho):
    with open(caminho, "ab") as f:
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
    return (abertas or {}).get(crew.module("crew_slide").SESSAO.search(d["pagina"]).group(1)) if d.get("pagina") else None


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
    if d.get("nao_sei_at"):
        return "o dono tocou em Não sei"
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
    if d.get("pagina") or d.get("opcoes"):
        return d.get("opcoes") or []
    return [dict(nome=RECOMENDADO), dict(nome="Não fazer")] if d.get("recommend") else []


def confirma(d, opcao):
    return not opcao.get("nada") if d.get("tipo") else not d.get("opcoes") and opcao["nome"] == RECOMENDADO


def pede_o_dono(ident):
    d = achar(ident)
    return bool(d.get("tipo")) or any(confirma(d, o) for o in opcoes_de(d))


def titulo_de(d):
    return d.get("titulo") or re.split(r"(?<=[.?!])\s", " ".join(d["question"].split()))[0]


def cartao(d, lavish):
    sessao = sessao_de(d, lavish)
    viva = lavish is None or (sessao or {}).get("status", "ended") != "ended"
    solto = "" if d.get("opcoes") else " ".join(filter(None, (d["question"], d.get("recommend"))))
    dados = {campo: d.get(campo) or "" for campo in ("motivo", "se_errar", "trava", "tipo", "efeito")}
    return dict(dados, id=d["id"], versao=d.get("reaberta_at") or d["at"], titulo=titulo_de(d), saber=d.get("saber") or solto, opcoes=[dict(o, confirma=confirma(d, o)) for o in opcoes_de(d)], visual=d.get("visual"),
                recomendada=d.get("recomendada") or (None if d.get("opcoes") else RECOMENDADO), pagina=d.get("pagina") if viva else None, prazo=d.get("prazo"))


def feita(d, lavish, notas):
    return dict(cartao(d, lavish), resposta=(d.get("answer") or "").removesuffix(crew.module("crew_imagens").SO_IMAGEM), escolha=d.get("opcao") or "", imagens=crew.module("crew_imagens").nomes(d.get("imagens")), quando=d["answered_at"], versao=d["answered_at"],
                notas=crew.module("crew_notas").da_decisao(notas, d["id"]), passos=crew.module("crew_recibo").passos(d, d["answered_at"]))


def respondidas(lavish, notas):
    feitas = [d for d in do_dono() if d.get("status") == "answered" and segundos_desde(d["answered_at"]) < RESPONDIDAS_H * 3600]
    feitas.sort(key=lambda d: hora(d["answered_at"]), reverse=True)
    return [feita(d, lavish, notas) for d in feitas[:RESPONDIDAS_MAX]]


def lista():
    lavish, notas = sessoes(), crew.module("crew_notas").ler()
    mostrar, esperam = com_teto(separar()[0])
    faltam = [dict(cartao(d, lavish), notas=crew.module("crew_notas").da_decisao(notas, d["id"])) for d in mostrar]
    return dict(faltam=faltam, esperam=len(esperam), respondidas=respondidas(lavish, notas), agora=crew.now())


def so_comentario(d, texto):
    return "O dono comentou, sem aprovar: " + texto if d.get("tipo") else texto


def aprovada(d, opcao):
    aprovou = d.get("recommend") if not d.get("opcoes") else d.get("efeito") if opcao.get("aprova") else None
    return opcao["nome"] + (" (aprovou exatamente isto: %s)" % aprovou if aprovou and confirma(d, opcao) else "")


def compor(d, pedido):
    opcao, texto = pedido.get("opcao"), pedido.get("texto") or ""
    if not isinstance(texto, str) or len(texto) > TEXTO_MAX:
        raise Fail("responder", "o texto passou de %d letras" % TEXTO_MAX)
    texto = " ".join(texto.split()) or (crew.module("crew_imagens").SO_IMAGEM if pedido.get("imagens") else "")
    if opcao is None and not texto:
        raise Fail("responder", "a resposta veio vazia")
    if opcao is None:
        return so_comentario(d, texto)
    escolhida = next((o for o in opcoes_de(d) if o["nome"] == opcao), None)
    if not escolhida:
        raise Fail("responder", "essa opção não existe mais; recarregue a página")
    if confirma(d, escolhida) and pedido.get("confirmado") is not True:
        raise Fail("responder", "falta confirmar que você aprova %s" % crew.module("crew_slide").TIPOS.get(d.get("tipo"), "o recomendado"))
    return aprovada(d, escolhida) + (". O dono acrescentou: " + texto if texto else "")


def achar(ident):
    d = crew.decisions().get(ident) if isinstance(ident, str) else None
    if not d or crew.module("crew_conversa").para_of(d) != "dono":
        raise Fail("responder", "essa pergunta não existe")
    return d


def tela_ms(pedido):
    ms = pedido.get("tela_ms")
    return ms if type(ms) is int and 0 <= ms <= TELA_MAX_MS else None


def conferir_aberta(d, pedido):
    if d.get("status") != "open":
        raise Fail("responder", "essa pergunta já foi respondida")
    if pedido.get("versao") != (d.get("reaberta_at") or d["at"]):
        raise Fail("responder", "a pergunta mudou; recarregue a página")


def pular(pedido):
    with trancado():
        d = achar(pedido.get("id"))
        conferir_aberta(d, pedido)
        feito = dict(id=d["id"], tela_ms=tela_ms(pedido))
        if pedido.get("modo") == "nao-sei":
            gravar(dict(feito, nao_sei_at=crew.now(), reaberta_at=None))
        elif pedido.get("modo") == "depois":
            gravar(dict(feito, depois=(d.get("depois") or 0) + 1))
        else:
            raise Fail("responder", "não entendi o toque")
    return dict(ok=True, id=d["id"])


def pode_trocar(d, pedido):
    substitui = pedido.get("substitui")
    da_fila = isinstance(substitui, list) and d.get("evento") in substitui
    return d.get("status") == "answered" and (da_fila or (pedido.get("trocar") is True and pedido.get("versao") == d["answered_at"]))


def confirmar(ident):
    d = crew.decisions()[ident]
    if d.get("status") != "answered":
        raise OSError("a resposta não ficou no disco")
    return dict(ok=True, id=ident, respondida=feita(d, sessoes(), crew.module("crew_notas").ler()))


def responder(pedido):
    with trancado():
        d = achar(pedido.get("id"))
        resposta, imagens = compor(d, pedido), pedido.get("imagens") or []
        if d.get("status") == "answered" and d.get("answer") == resposta and (d.get("imagens") or []) == imagens:
            sincronizar(crew.DECISIONS)
            return confirmar(d["id"])
        nova = dict(LIMPA, id=d["id"], status="answered", answered_at=agora().isoformat(), answer=resposta, opcao=pedido.get("opcao"), evento=pedido.get("evento"),
                    via="pagina", entrega="pendente", tela_ms=tela_ms(pedido), imagens=imagens)
        if not pode_trocar(d, pedido):
            conferir_aberta(d, pedido)
        elif d.get("entrega") != "pendente":
            nova["desfeita"] = d.get("answer") or ""
        gravar(nova)
        return confirmar(d["id"])


def desfazer(pedido):
    with trancado():
        d = achar(pedido.get("id"))
        respondida = d.get("status") == "answered"
        if not respondida and not d.get("nao_sei_at"):
            raise Fail("desfazer", "essa pergunta já está aberta")
        if respondida and pedido.get("versao") != d["answered_at"]:
            raise Fail("desfazer", "a resposta mudou; confira a que vale agora")
        avisado = respondida and d.get("entrega") != "pendente"
        volta = dict(LIMPA, id=d["id"], status="open", reaberta_at=agora().isoformat(), answered_at=None, answer=None, nao_sei_at=None, fora=None)
        if avisado:
            volta["desfeita"] = d.get("answer") or ""
        gravar(volta)
    return dict(ok=True, id=d["id"], avisado=avisado)


def levar(d, texto, aviso):
    maquina, local = maquina_de(d)
    if not maquina:
        return crew.module("crew_conversa").entregar(d, texto)
    argv = ["tell", "--", d["worker"], "Decisão %s: %s" % (local, texto)] if aviso else ["answer", "--", local, texto]
    return crew.module("crew_frota").repassar(maquina, argv).get("note")


def ao_agente(d, texto, aviso=False):
    try:
        return levar(d, texto, aviso)
    except (Fail, OSError, KeyError, ValueError) as e:
        return "not delivered: %s" % (getattr(e, "error", None) or e)


def ao_chief(texto):
    crew.tell_chief(crew.module("crew_conversa").chief_pane(), texto)


def curta(ident, texto):
    return texto if len(texto) <= AVISO_MAX else texto[:AVISO_MAX] + "... (inteira em `crew.py decisoes %s`)" % ident


def gravar_se(ident, campo, valor, **campos):
    with trancado():
        vale = crew.decisions()[ident].get(campo) == valor
        if vale:
            gravar(dict(id=ident, **campos))
    return vale


def entregar_desfeita(d):
    texto = "o dono DESFEZ a resposta «%s». Pare o que começou por causa dela e espere a nova." % d["desfeita"][:AVISO_MAX]
    nota = ao_agente(d, texto, aviso=True)
    ao_chief("[mesa] %s (%s, %s): %s%s" % (d["id"], titulo_de(d), d["worker"], texto, " [%s]" % nota if nota else ""))
    gravar_se(d["id"], "desfeita", d["desfeita"], desfeita=None)


def codigo_de(d):
    return crew.module("crew_recibo").codigo(d["id"], d["answered_at"], d["answer"])


def entregar_resposta(d):
    anda = lambda **campos: gravar_se(d["id"], "answered_at", d["answered_at"], **campos)
    nota, mais, fotos = d.get("nota"), d.get("complemento"), crew.module("crew_imagens").recado(d.get("imagens"))
    if d["entrega"] != "agente":
        if not anda(entrega="indo"):
            return
        nota = ao_agente(d, "o dono mandou MAIS, depois da resposta: " + mais if mais else d["answer"] + fotos, aviso=bool(mais))
        if not anda(entrega="agente", nota=nota):
            return
        crew.emit("decision_answered", d["worker"], id=d["id"], answer=d["answer"])
    recibo = crew.module("crew_recibo")
    ao_chief("[mesa] o dono %s %s (%s, %s): %s (%s; ele vê na página: marque com `crew.py decisoes %s --andamento` e, no fim, `--feita`)%s" % (
        "mandou MAIS em" if mais else "respondeu", d["id"], titulo_de(d), d["worker"], curta(d["id"], mais or d["answer"]) + ("" if mais else fotos), recibo.marca(codigo_de(d)), d["id"], " [%s]" % nota if nota else ""))
    anda(entrega="feita")


def envios_novos(d, sessao, ultima):
    todos = envios(d, sessao)
    if d["status"] == "open":
        return todos, len(todos)
    if d["status"] != "answered" or d["id"] != ultima or d.get("entrega") not in (None, "feita", "voltou"):
        return [], 0
    vistos = d.get("da_pagina")
    return todos[vistos:] if vistos is not None else [c for c in todos if hora(c["at"]) > hora(d["answered_at"])], len(todos)


def recolher_das_paginas():
    lavish = sessoes()
    com_pagina = [d for d in do_dono() if d.get("pagina")]
    ultimas = {d["pagina"]: d["id"] for d in sorted(com_pagina, key=lambda d: hora(d["at"]))}
    for d in com_pagina:
        novos, vistos = envios_novos(d, sessao_de(d, lavish), ultimas[d["pagina"]])
        if novos and segundos_desde(novos[-1]["at"]) >= QUIETO_S:
            texto = so_comentario(d, "\n".join("- " + c["text"] for c in novos))
            mais = dict(answer="%s\nDepois: %s" % (d.get("answer"), texto), complemento=texto) if d["status"] == "answered" else dict(answer=texto)
            gravar(dict(LIMPA, id=d["id"], status="answered", answered_at=agora().isoformat(), via="pagina", entrega="pendente", da_pagina=vistos, **mais))


def avisar_as_que_sairam():
    for d, motivo in separar()[1]:
        if d.get("fora") != motivo and not (d.get("nao_sei_at") and segundos_desde(d["nao_sei_at"]) < GRACA_S):
            ao_chief("[decisões] %s saiu da lista do dono sem resposta: %s («%s»). Refaça a pergunta, ou feche com `crew.py answer %s \"...\"`" % (
                d["id"], motivo, titulo_de(d)[:120], d["id"]))
            gravar_se(d["id"], "status", "open", fora=motivo)


def anotar_leituras():
    recibo, notas = crew.module("crew_recibo"), crew.module("crew_notas")
    respostas = {codigo_de(d): d["id"] for d in do_dono() if d.get("via") == "pagina" and d.get("entrega") == "feita" and not d.get("chief_leu_at")}
    das_notas = notas.esperando()
    lidos = recibo.ler(set(respostas) | set(das_notas)) if respostas or das_notas else {}
    for cod, quando in lidos.items():
        if cod in respostas:
            gravar(dict(id=respostas[cod], chief_leu_at=quando))
        else:
            notas.lido(das_notas[cod], quando)


def marcar(ident, campo):
    with trancado():
        d = achar(ident)
        if d.get("status") != "answered":
            raise Fail("decisoes", "%s está sem resposta do dono; não há o que marcar" % d["id"])
        gravar(dict(id=d["id"], **{campo: crew.now()}))
    return dict(ok=True, id=d["id"], marcada=campo)


def resumo_da_rodada(desde):
    desde = hora(desde)
    feitas = ["%s, %s: %s" % (d["id"], titulo_de(d)[:120], d["answer"][:200]) for d in do_dono()
              if d.get("status") == "answered" and d.get("via") == "pagina" and hora(d["answered_at"]) > desde]
    faltam = len(separar()[0])
    return feitas + crew.module("crew_notas").desde(desde) + (["%d sem resposta, continuam na fila" % faltam] if faltam else [])


def pronta(d):
    esperou = d.get("da_pagina") or segundos_desde(d.get("answered_at") or crew.now()) >= GRACA_S
    return d.get("status") == "answered" and d.get("via") == "pagina" and d.get("entrega") in ("pendente", "indo", "agente") and esperou


def rodada():
    crew.module("crew_notas").rodada()
    with trancado():
        anotar_leituras()
        recolher_das_paginas()
    for d in do_dono():
        if d.get("desfeita") is not None:
            entregar_desfeita(d)
        if pronta(d):
            entregar_resposta(d)
    avisar_as_que_sairam()


def comando(a):
    if a.servir:
        return crew.module("crew_decisoes_servidor").servir(a.porta, a.origem or [], getattr(a, "conversa", None), getattr(a, "volta", None))
    if a.andamento or a.feita:
        if not a.id:
            raise Fail("decisoes", "diga qual: crew.py decisoes D12 --andamento")
        return marcar(a.id.upper(), "feita_at" if a.feita else "andamento_at")
    if a.id:
        return dict(ok=True, decisao=achar(a.id.upper()))
    dentro, fora = separar()
    mostrar, esperam = com_teto(dentro)
    resumo = lambda d: dict(id=d["id"], worker=d["worker"], titulo=titulo_de(d)[:120], prazo=d.get("prazo"))
    return dict(ok=True, faltam=[resumo(d) for d in mostrar], esperam=[resumo(d) for d in esperam], fora=[dict(resumo(d), motivo=m) for d, m in fora])
