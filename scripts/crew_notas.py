import json
import os
import re

Fail = None
crew = None

EVENTO = re.compile(r"[0-9a-f]{16,40}")
TEXTO_MAX = 5000
CURTO_MAX = 200


def arquivo():
    return os.path.join(crew.STATE, "_decisoes", "notas.jsonl")


def ler():
    notas = {}
    try:
        with open(arquivo(), "rb") as f:
            linhas = f.read().split(b"\n")
    except FileNotFoundError:
        return notas
    for linha in linhas:
        try:
            entrada = json.loads(linha)
        except ValueError:
            continue
        notas.setdefault(entrada["evento"], {}).update(entrada)
    return notas


def gravar(entrada):
    os.makedirs(os.path.dirname(arquivo()), exist_ok=True)
    crew.module("crew_decisoes").anexar(arquivo(), entrada)


def trancado():
    return crew.module("crew_fila").trancar(arquivo(), "notas", "as notas estão trancadas")


def exigir(certo, motivo):
    if not certo:
        raise Fail("anotar", motivo)


def curto(valor):
    return " ".join(valor.split())[:CURTO_MAX] if isinstance(valor, str) else ""


def ponto(valor):
    return round(min(1, max(0, valor)), 4) if type(valor) in (int, float) else 0


def evento_de(pedido):
    evento = pedido.get("evento")
    exigir(isinstance(evento, str) and EVENTO.fullmatch(evento), "pedido inválido")
    return evento


def cartao(n):
    campos = {k: n.get(k) for k in ("evento", "elemento", "opcao", "trecho", "x", "y", "texto")}
    return dict(campos, passos=crew.module("crew_recibo").passos(n, n["at"]))


def anotar(pedido):
    evento, texto = evento_de(pedido), pedido.get("texto")
    exigir(isinstance(texto, str) and texto.strip() and len(texto) <= TEXTO_MAX, "a nota veio vazia ou passou de %d letras" % TEXTO_MAX)
    d = crew.module("crew_decisoes").achar(pedido.get("id"))
    os.makedirs(os.path.dirname(arquivo()), exist_ok=True)
    with trancado():
        if evento not in ler():
            gravar(dict(evento=evento, decisao=d["id"], at=crew.now(), texto=texto.strip(), elemento=curto(pedido.get("elemento")) or "tela", opcao=curto(pedido.get("opcao")),
                        trecho=curto(pedido.get("trecho")), x=ponto(pedido.get("x")), y=ponto(pedido.get("y")), entrega="pendente"))
        return dict(ok=True, id=d["id"], nota=cartao(ler()[evento]))


def apagar(pedido):
    evento = evento_de(pedido)
    with trancado():
        nota = ler().get(evento)
        exigir(nota, "essa nota não existe")
        gravar(dict(evento=evento, apagada_at=crew.now(), avisar=nota.get("entrega") != "pendente" and not nota.get("apagada_at")))
    return dict(ok=True)


def da_decisao(todas, ident):
    return [cartao(n) for n in todas.values() if n["decisao"] == ident and not n.get("apagada_at")]


def onde(n):
    return ", ".join(filter(None, (n["elemento"], "opção %s" % n["opcao"] if n["opcao"] else "", "«%s»" % n["trecho"] if n["trecho"] else "")))


def frase(n, d):
    return "nota do dono no slide «%s», em %s: %s. É comentário, não é resposta nem aprovação" % (crew.module("crew_decisoes").titulo_de(d), onde(n), " ".join(n["texto"].split()))


def entregar(n):
    decisoes, recibo = crew.module("crew_decisoes"), crew.module("crew_recibo")
    d = decisoes.achar(n["decisao"])
    if n.get("apagada_at"):
        if n.get("avisar"):
            decisoes.ao_chief("[mesa] %s (%s): o dono APAGOU a nota «%s»" % (d["id"], d["worker"], n["texto"][:200]))
        gravar(dict(evento=n["evento"], entrega="feita", avisar=False))
        return
    if n["entrega"] == "pendente":
        nota = decisoes.ao_agente(d, frase(n, d), aviso=True)
        gravar(dict(evento=n["evento"], entrega="agente", falhou=nota))
        n["falhou"] = nota
    decisoes.ao_chief("[mesa] %s (%s): %s (%s)%s" % (d["id"], d["worker"], frase(n, d), recibo.marca(recibo.codigo(n["evento"])), " [%s]" % n["falhou"] if n.get("falhou") else ""))
    gravar(dict(evento=n["evento"], entrega="feita"))


def rodada():
    if not os.path.exists(arquivo()):
        return
    with trancado():
        for n in ler().values():
            if n.get("entrega") != "feita" or n.get("avisar"):
                entregar(n)


def esperando():
    recibo = crew.module("crew_recibo")
    return {recibo.codigo(n["evento"]): n["evento"] for n in ler().values() if n.get("entrega") == "feita" and not n.get("chief_leu_at") and not n.get("apagada_at")}
