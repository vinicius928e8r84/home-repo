import datetime
import json
import os

Fail = None
crew = None

TITULO = "## Precisa do dono"
DIAS_DE_ESPERA = 7
NADA = "nada precisa de você agora"
LER_ESTADO_DO_LAVISH = 'cat "${LAVISH_AXI_STATE_DIR:-$HOME/.lavish-axi}/state.json" 2>/dev/null || echo "{}"'


def arquivo():
    return os.path.join(crew.STATE, "dono.jsonl")


def itens_locais():
    out = {}
    for entrada in crew.jsonl_entries(arquivo(), crew.jsonl_lines(arquivo()))[0]:
        out.setdefault(entrada["id"], {}).update(entrada)
    return out


def gravar(entrada):
    os.makedirs(crew.STATE, exist_ok=True)
    with open(arquivo(), "a", encoding="utf-8") as f:
        f.write(json.dumps(entrada, ensure_ascii=False) + "\n")


def adicionar(texto):
    if not texto:
        raise Fail("dono", "o texto está vazio: diga o que o dono precisa fazer")
    with crew.module("crew_fila").trancar(arquivo(), "dono", "a lista do dono está trancada"):
        ident = "L%d" % (len(itens_locais()) + 1)
        gravar(dict(id=ident, at=crew.now(), text=texto, status="open"))
    return dict(ok=True, id=ident)


def comando(a):
    if a.acao == "add":
        return adicionar(" ".join(a.valor.split()))
    itens = itens_locais()
    ident = a.valor.upper()
    if ident not in itens:
        raise Fail("dono", "não há item %s na lista (veja `mesa`)" % a.valor)
    if itens[ident]["status"] != "open":
        raise Fail("dono", "%s já estava feito" % ident)
    gravar(dict(id=ident, status="done", done_at=crew.now()))
    return dict(ok=True, id=ident)


def recente(sessao):
    parado = datetime.datetime.now(datetime.timezone.utc) - datetime.datetime.fromisoformat(sessao["updated_at"].replace("Z", "+00:00"))
    return parado < datetime.timedelta(days=DIAS_DE_ESPERA)


def espera_o_dono(sessao, decisoes):
    if sessao.get("status") != "open":
        return False
    if sessao.get("url") and sessao["url"] in decisoes:
        return True
    chat = sessao.get("chat") or []
    return recente(sessao) and not (chat and chat[-1].get("role") == "user")


def paginas_abertas(texto, decisoes=""):
    sessoes = json.loads(texto).get("sessions", {}).values()
    return [(s["file"].replace("\\", "/"), s.get("url")) for s in sessoes if espera_o_dono(s, decisoes)]


def hosts():
    return [h for h in os.environ.get("CREW_LAVISH_HOSTS", "vps").split(",") if h.strip()]


def ler_do_pc():
    pasta = os.environ.get("LAVISH_AXI_STATE_DIR") or os.path.join(os.path.expanduser("~"), ".lavish-axi")
    return crew.file_text(os.path.join(pasta, "state.json")) or "{}"


def ler_de(host):
    return crew.remote().ssh(host, LER_ESTADO_DO_LAVISH, "lavish")


def arquivos_esperando(decisoes):
    achadas, avisos = [], []
    salvo = crew.module("crew_busca").lavish_salvo
    for onde, (texto, aviso) in [("o PC", (ler_do_pc(), None))] + [(h, salvo(h)) for h in hosts()]:
        try:
            achadas += [p for p in paginas_abertas(texto, decisoes) if p not in achadas]
        except (ValueError, KeyError) as e:
            aviso = e
        if aviso:
            avisos.append("não consegui ler as páginas lavish de %s: %s" % (onde, aviso))
    return achadas, avisos


def paginas(decisoes):
    achadas, avisos = arquivos_esperando(decisoes)
    return [(os.path.splitext(os.path.basename(arquivo))[0], link) for arquivo, link in achadas], avisos


def paginas_esperando(decisoes):
    crew.module("crew_busca").lavish(agora=True)
    achadas, avisos = arquivos_esperando(decisoes)
    return None if avisos else [arquivo.casefold() for arquivo, _ in achadas]


def tem_pagina(pasta, arquivos):
    raiz = pasta.replace("\\", "/").rstrip("/").casefold() + "/"
    return arquivos is None or any(arquivo.startswith(raiz) for arquivo in arquivos)


def linhas(decisoes_abertas):
    out = [TITULO]
    itens = []
    for d in sorted(decisoes_abertas, key=lambda d: d["at"]):
        itens.append("- **%s** [%s] %s. Responder: `python scripts/crew.py answer %s \"...\"`" % (d["id"], d["worker"], crew.first_line(d["question"]), d["id"]))
    achadas, avisos = paginas(" ".join("%s %s" % (d["question"], d.get("recommend") or "") for d in decisoes_abertas))
    for nome, link in achadas:
        itens.append("- **página** [%s] responder na página%s" % (nome, " — " + link if link else ""))
    for item in itens_locais().values():
        if item["status"] == "open":
            itens.append("- **%s** %s. Quando fizer: `python scripts/crew.py dono done %s`" % (item["id"], item["text"], item["id"]))
    out += itens or ["- " + NADA]
    out += ["- (%s)" % aviso for aviso in avisos]
    return out + [""]
