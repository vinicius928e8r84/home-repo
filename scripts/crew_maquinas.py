import contextlib
import json
import os
import re
import sys

Fail = None
crew = None

MAQUINAS = ("pc", "mac")
MUDA_SEGUNDOS = 600
RELATORIO_MAXIMO = 65536
SO_NA_MAQUINA = {"decision_needed", "question_for_chief", "decision_answered", "told_chief"}
NOME_DE_WORKER = re.compile(r"[a-z][a-z0-9_-]{0,31}")


def pasta(maquina):
    return os.path.join(crew.STATE, "_maquinas", maquina)


def ficha_de(maquina):
    return crew.file_state(os.path.join(pasta(maquina), "ficha.json"))


def gravar_ficha(maquina, ficha):
    crew.write_text(os.path.join(pasta(maquina), "ficha.json"), json.dumps(dict(ficha, eventos=crew.module("crew_visto").tamanho())))


@contextlib.contextmanager
def trava(maquina):
    os.makedirs(pasta(maquina), exist_ok=True)
    with open(os.path.join(pasta(maquina), "recebendo.lock"), "a+b") as arquivo:
        yield crew.module("crew_fila").tentar_travar(arquivo)


def ler_pacote(maquina, bruto):
    try:
        pacote = json.loads(bruto)
    except ValueError:
        raise Fail("receber", "o pacote não é JSON") from None
    eventos = pacote.get("eventos") if isinstance(pacote, dict) else None
    certo = isinstance(eventos, list) and all(isinstance(e, dict) and e.get("kind") for e in eventos)
    numeros = certo and all(isinstance(pacote.get(c), int) and pacote[c] >= 0 for c in ("desde", "total"))
    if not numeros or pacote.get("maquina") != maquina or not isinstance(pacote.get("log") or "", str):
        raise Fail("receber", "pacote inválido: precisa de maquina=%s, desde, total e eventos (cada um com kind); log, se vier, é texto" % maquina)
    return pacote


def refeita(ficha, pacote):
    outro_log = bool(ficha.get("log") and pacote.get("log")) and ficha["log"] != pacote["log"]
    return outro_log or pacote["total"] < ficha.get("cursor", 0)


def aceitar(cursor, pacote):
    desde, eventos = pacote["desde"], pacote["eventos"]
    if desde > cursor:
        return cursor, []
    return max(cursor, desde + len(eventos)), eventos[cursor - desde:]


def acrescentar(maquina, eventos, primeira, ficha):
    novos = [dict(e, maquina=maquina, posicao=posicao) for posicao, e in enumerate(eventos, primeira) if e["kind"] not in SO_NA_MAQUINA]
    crew.module("crew_registro").acrescentar(crew.EVENTS, crew.module("crew_visto").novos_da_maquina(ficha, novos))


def limpar(workers):
    achados = {}
    for nome, dados in (workers if isinstance(workers, dict) else {}).items():
        if NOME_DE_WORKER.fullmatch(str(nome)) and isinstance(dados, dict):
            relatorio = str(dados.get("relatorio") or "")[:RELATORIO_MAXIMO]
            achados[nome] = dict(dados, relatorio=relatorio)
    return achados


def guardar(maquina, pacote):
    ficha = ficha_de(maquina)
    reiniciou = refeita(ficha, pacote)
    antes = 0 if reiniciou else ficha.get("cursor", 0)
    cursor, novos = aceitar(antes, pacote)
    acrescentar(maquina, novos, antes, ficha)
    frota = crew.module("crew_frota")
    frota.receber_pedidos(maquina, pacote.get("pedidos"), reiniciou)
    crew.module("crew_resposta").fechar_respondidas(maquina, novos, pacote.get("pedidos"))
    frota.receber_avisos(maquina, novos)
    if reiniciou:
        crew.module("crew_visto").emitir_da_maquina(ficha, "maquina_reiniciada", maquina)
    if ficha.get("muda"):
        crew.module("crew_visto").emitir_da_maquina(ficha, "maquina_voltou", maquina)
    crew.write_text(os.path.join(pasta(maquina), "workers.json"), json.dumps(limpar(pacote.get("workers"))))
    abertos, fila = ([n for n in pacote.get(c) or [] if NOME_DE_WORKER.fullmatch(str(n))] for c in ("abertos", "fila"))
    log = pacote.get("log") or ficha.get("log")
    gravar_ficha(maquina, dict(cursor=cursor, log=log, recebido_em=crew.time.time(), em=crew.now(), abertos=abertos, fila=fila, muda=False))
    return dict(ok=True, cursor=cursor, gravados=len(novos), reiniciou=reiniciou)


def receber(a):
    pacote = ler_pacote(a.maquina, sys.stdin.read())
    with trava(a.maquina) as livre:
        if not livre:
            return dict(ok=True, ocupado=True, cursor=ficha_de(a.maquina).get("cursor", 0))
        return guardar(a.maquina, pacote)


def silenciosa(ficha):
    return bool(ficha.get("abertos")) and not ficha.get("muda") and crew.time.time() - ficha.get("recebido_em", 0) > MUDA_SEGUNDOS


def avisar_silencio(maquina):
    with trava(maquina) as livre:
        ficha = ficha_de(maquina)
        if livre and silenciosa(ficha):
            minutos = int((crew.time.time() - ficha["recebido_em"]) // 60)
            crew.module("crew_visto").emitir_da_maquina(ficha, "maquina_muda", maquina, minutos=minutos, abertos=ficha["abertos"])
            gravar_ficha(maquina, dict(ficha, muda=True))


def rodada():
    for maquina in MAQUINAS:
        try:
            avisar_silencio(maquina)
        except (OSError, ValueError) as e:
            return "%s: %s" % (maquina, e)
    return None


def texto(evento):
    maquina = evento["maquina"]
    if evento["kind"] == "maquina_muda":
        return "%s: não manda o estado há %d min (workers abertos lá: %s)" % (maquina, evento.get("minutos", 0), ", ".join(evento.get("abertos") or []))
    if evento["kind"] == "maquina_reiniciada":
        return "%s: perdeu o histórico de eventos (a pasta de estado foi refeita); o que ficou sem ser enviado não chega" % maquina
    return "%s: voltou a mandar o estado" % maquina


def registrar(sub):
    s = sub.add_parser("receber", help="the VPS takes what a machine's watcher pushes (a JSON package on stdin: its events from the cursor on, the state of its workers) and merges the events into events.jsonl; the reply carries the cursor the machine must resume from")
    s.add_argument("maquina", choices=MAQUINAS)
    s.set_defaults(fn=receber)
