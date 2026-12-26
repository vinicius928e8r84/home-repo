import json
import os
import re

Fail = None
crew = None

EVENTO = re.compile(r"[0-9a-f]{16,40}")
TEXTO_MAX = 5000
CURTO_MAX = 200
QUIETO_S = 20
DITA_MAX = 200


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


def mexida(n):
    return n.get("mexida_at") or n["at"]


def cartao(n):
    campos = {k: n.get(k) for k in ("evento", "elemento", "opcao", "trecho", "x", "y", "texto")}
    return dict(campos, imagens=crew.module("crew_imagens").nomes(n.get("imagens")), passos=crew.module("crew_recibo").passos(n, mexida(n)))


def nova(pedido, ident, texto):
    return dict(evento=pedido["evento"], decisao=ident, at=crew.now(), texto=texto, elemento=curto(pedido.get("elemento")) or "tela", opcao=curto(pedido.get("opcao")),
                trecho=curto(pedido.get("trecho")), x=ponto(pedido.get("x")), y=ponto(pedido.get("y")), imagens=pedido.get("imagens") or [], entrega="pendente")


def guardar(pedido, ident, texto):
    antiga = ler().get(pedido["evento"])
    if antiga is None:
        gravar(nova(pedido, ident, texto))
    elif antiga["texto"] == texto and (antiga.get("imagens") or []) == (pedido.get("imagens") or []):
        crew.module("crew_decisoes").sincronizar(arquivo())
    else:
        exigir(not antiga.get("apagada_at") and antiga["decisao"] == ident, "essa nota foi apagada")
        gravar(dict(evento=antiga["evento"], texto=texto, imagens=pedido.get("imagens") or [], mexida_at=crew.module("crew_decisoes").agora().isoformat(), entrega="pendente", chief_leu_at=None))


def anotar(pedido):
    evento, texto = evento_de(pedido), pedido.get("texto")
    exigir(isinstance(texto, str) and (texto.strip() or pedido.get("imagens")) and len(texto) <= TEXTO_MAX, "a nota veio vazia ou passou de %d letras" % TEXTO_MAX)
    d = crew.module("crew_decisoes").achar(pedido.get("id"))
    with trancado():
        guardar(pedido, d["id"], texto.strip())
        return dict(ok=True, id=d["id"], nota=cartao(ler()[evento]))


def apagar(pedido):
    evento = evento_de(pedido)
    with trancado():
        nota = ler().get(evento)
        if nota and not nota.get("apagada_at"):
            gravar(dict(evento=evento, apagada_at=crew.now(), mexida_at=crew.module("crew_decisoes").agora().isoformat(), entrega="pendente"))
    return dict(ok=True)


def da_decisao(todas, ident):
    return [cartao(n) for n in todas.values() if n["decisao"] == ident and not n.get("apagada_at")]


def desde(momento):
    quando = crew.module("crew_decisoes").hora
    return ["nota em %s, %s: %s" % (n["decisao"], onde(n), dito(n)[:200]) for n in ler().values() if not n.get("apagada_at") and quando(mexida(n)) > momento]


def onde(n):
    return ", ".join(filter(None, (n["elemento"], "opção %s" % n["opcao"] if n["opcao"] else "", "«%s»" % n["trecho"] if n["trecho"] else "")))


def dito(n):
    return " ".join(n["texto"].split()) or crew.module("crew_imagens").SO_IMAGEM


def frase(n):
    texto, dita = dito(n), n.get("dita")
    if n.get("apagada_at"):
        return "APAGOU a nota «%s»" % dita
    return "em %s: %s%s" % (onde(n), "MUDOU a nota «%s» para: " % dita if dita else "", texto + crew.module("crew_imagens").recado(n.get("imagens")))


def recado(notas, d):
    return "%s do dono no slide «%s». É comentário, não é resposta nem aprovação:\n%s" % (
        "1 nota" if len(notas) == 1 else "%d notas" % len(notas), crew.module("crew_decisoes").titulo_de(d), "\n".join("%d. %s" % (i, frase(n)) for i, n in enumerate(notas, 1)))


def marcar(notas, **campos):
    with trancado():
        agora = ler()
        for n in notas:
            if mexida(agora[n["evento"]]) == mexida(n) and agora[n["evento"]]["texto"] == n["texto"]:
                gravar(dict(evento=n["evento"], **campos))


def entregar(ident, notas):
    decisoes, recibo = crew.module("crew_decisoes"), crew.module("crew_recibo")
    caladas = [n for n in notas if n.get("apagada_at") and not n.get("dita")]
    marcar(caladas, entrega="feita")
    dizer = [n for n in notas if n not in caladas]
    if not dizer:
        return
    d, lote = decisoes.achar(ident), recibo.codigo(ident, *(n["evento"] + mexida(n) + n["texto"] for n in dizer))
    texto = recado(dizer, d)
    for n in dizer:
        marcar([n], entrega="indo", lote=lote, dita=dito(n)[:DITA_MAX])
    nota = decisoes.ao_agente(d, texto, aviso=True)
    decisoes.ao_chief("[mesa] %s (%s): %s (%s)%s" % (d["id"], d["worker"], texto, recibo.marca(lote), " [%s]" % nota if nota else ""))
    marcar(dizer, entrega="feita")


def rodada():
    if not os.path.exists(arquivo()):
        return
    grupos = {}
    for n in ler().values():
        if n.get("entrega") != "feita":
            grupos.setdefault(n["decisao"], []).append(n)
    for ident, notas in grupos.items():
        if crew.module("crew_decisoes").segundos_desde(max(map(mexida, notas))) >= QUIETO_S:
            entregar(ident, notas)


def lido(eventos, quando):
    for evento in eventos:
        gravar(dict(evento=evento, chief_leu_at=quando))


def esperando():
    lotes = {}
    for n in ler().values():
        if n.get("lote") and n.get("entrega") == "feita" and not n.get("chief_leu_at") and not n.get("apagada_at"):
            lotes.setdefault(n["lote"], []).append(n["evento"])
    return lotes
