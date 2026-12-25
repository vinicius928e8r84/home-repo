import json
import os

Fail = None
crew = None


def interruptor():
    return os.path.join(crew.STATE, "avisos-de-rotina.ligado")


def ligado():
    return os.path.isfile(interruptor())


def arquivo():
    return os.path.join(crew.STATE, "calados.jsonl")


def anotar(por_destino):
    linhas = [dict(at=crew.now(), destino=destino, kind=a["kind"], worker=a["worker"], texto=" ".join(crew.module("crew_vigia").formatar(a).split()))
              for destino, avisos in por_destino.items() for a in avisos]
    if linhas:
        with open(arquivo(), "a", encoding="utf-8") as f:
            f.write("".join(json.dumps(linha, ensure_ascii=False) + "\n" for linha in linhas))


def sem_regra(evento):
    texto = "tipo de aviso sem regra: %s" % json.dumps(evento, ensure_ascii=False)[:600]
    return dict(kind=evento["kind"], worker=evento["worker"], item=texto, texto=texto)


def avisos(novos, eventos, agrupar):
    if not ligado():
        return agrupar(novos)
    regra = crew.module("crew_avisos_regra")
    com_relatorio = regra.relatados(eventos)
    partes = {regra.HORA: [], regra.LOTE: [], regra.CALADO: []}
    for evento in novos:
        partes[regra.destino(evento, com_relatorio)].append(evento)
    urgentes = agrupar(partes[regra.HORA]) + [sem_regra(e) for e in partes[regra.HORA] if not regra.tem_regra(e["kind"])]
    lote, calados = agrupar(partes[regra.LOTE]), agrupar(partes[regra.CALADO])
    try:
        anotar({regra.LOTE: lote, regra.CALADO: calados})
    except OSError as e:
        print(json.dumps(dict(ok=False, step="calados", error=str(e))), flush=True)
        return urgentes + lote + calados
    return urgentes + [dict(aviso, lote=True) for aviso in lote]


def lidos(desde=None, tipo=None):
    linhas = crew.jsonl_entries(arquivo(), crew.jsonl_lines(arquivo()))[0]
    return [linha for linha in linhas if linha["at"] >= (desde or "") and tipo in (None, linha["kind"])]


def totais(linhas):
    contas = {}
    for linha in linhas:
        contas[linha["kind"]] = contas.get(linha["kind"], 0) + 1
    return ["- %s: %d" % (tipo, n) for tipo, n in sorted(contas.items(), key=lambda par: (-par[1], par[0]))]


def comando(a):
    regra = crew.module("crew_avisos_regra")
    linhas = lidos(a.desde, a.tipo)
    texto = ["Resposta do código aos avisos de rotina: %s (o arquivo %s liga; apagar desliga)" % ("LIGADA" if ligado() else "desligada", interruptor())]
    for nome, destino in (("Calados", regra.CALADO), ("Entregues em lote", regra.LOTE)):
        do_destino = [linha for linha in linhas if linha["destino"] == destino]
        texto += ["", "## %s: %d" % (nome, len(do_destino))] + totais(do_destino)
        texto += [""] * bool(do_destino) + ["%s  %s" % (linha["at"], linha["texto"]) for linha in do_destino]
    return "\n".join(texto)


def registrar(sub):
    s = sub.add_parser("calados", help="os avisos de rotina que o código respondeu sem acordar o chief e os que foram em lote, com total por tipo")
    s.add_argument("--desde", help="só desde este dia (AAAA-MM-DD)")
    s.add_argument("--tipo", help="só este tipo de evento (merged, main_verde, ...)")
    s.set_defaults(fn=lambda a: crew.show(comando(a)))
    crew.module("crew_repasse").registrar(sub)
