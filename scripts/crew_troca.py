import json
import os

Fail = None
crew = None

TOKENS = 60000
MINIMO = 45000
MODELO = "claude-bridge/claude-sonnet-5-6"
PAGINA = "/home/factory/video-dados/links-do-dono"


def arquivo(sufixo):
    return os.path.join(crew.STATE, "_chief", "%s.%s" % (crew.module("crew_chefes").quem_sou(), sufixo))


def falas():
    juntas = {}
    for linha in crew.jsonl_entries(arquivo("falas.jsonl"), crew.jsonl_lines(arquivo("falas.jsonl")))[0]:
        juntas.setdefault(linha["chave"], {}).update(linha)
    return juntas


def ligar(a):
    if a.tokens < MINIMO:
        raise Fail("troca", "abaixo de %d a conversa trocaria a cada resposta" % MINIMO)
    config = dict(tokens=a.tokens, modelo=a.modelo, pagina=a.pagina if os.path.isdir(a.pagina) else None)
    os.makedirs(os.path.dirname(arquivo("troca.json")), exist_ok=True)
    crew.write_text(arquivo("troca.json"), json.dumps(config))
    return dict(ok=True, ligada=config)


def desligar(_a):
    if os.path.exists(arquivo("troca.json")):
        os.remove(arquivo("troca.json"))
    if os.path.exists(arquivo("notas.md")):
        os.replace(arquivo("notas.md"), arquivo("notas-antes-de-desligar.md"))
    return dict(ok=True, ligada=False)


def situacao(_a):
    trocas = crew.jsonl_entries(arquivo("trocas.jsonl"), crew.jsonl_lines(arquivo("trocas.jsonl")))[0]
    return dict(ok=True, ligada=crew.file_state(arquivo("troca.json")) or False, ultimas=trocas[-5:])


def fala(chave):
    achada = falas().get(chave)
    if not achada:
        raise Fail("troca", "não há fala %s; veja `crew.py troca falas`" % chave)
    return achada


def fechar(a):
    fala(a.chave)
    with open(arquivo("falas.jsonl"), "a", encoding="utf-8") as f:
        f.write(json.dumps(dict(chave=a.chave, fechada=a.onde), ensure_ascii=False) + "\n")
    return dict(ok=True, chave=a.chave, fechada=a.onde)


def listar(_a):
    abertas = [f for f in falas().values() if not f.get("fechada")]
    return dict(ok=True, abertas=[dict(chave=f["chave"], tipo=f["tipo"], at=f["at"], texto=crew.first_line(f["texto"])) for f in abertas])


def retrato(_a):
    chefes = crew.module("crew_chefes")
    nomes = sorted(m["name"] for m in chefes.meus_workers(chefes.quem_sou()))
    abertas = [d for d in crew.decisions().values() if d.get("status") == "open"]
    vivas = [d for d in abertas if d.get("worker") in nomes or d.get("para") != "chief"]
    linhas = ["Agentes abertos (%d): %s" % (len(nomes), ", ".join(nomes) or "nenhum"), "Perguntas sem resposta (%d, mais novas por último):" % len(vivas)]
    linhas += ["- %s %s: %s" % (d["id"], d.get("worker"), crew.first_line(d["question"])) for d in vivas[-15:]]
    return dict(ok=True, texto="\n".join(linhas))


def registrar(sub):
    s = sub.add_parser("troca", help="the Chief swaps its conversation early and keeps the state in files: `ligar`, `desligar`, `situacao`, `falas`, `ver`, `fechar`")
    acoes = s.add_subparsers(dest="acao", required=True)
    p = acoes.add_parser("ligar", help="swap at the end of the first turn above TOKENS (default 60000)")
    p.add_argument("tokens", nargs="?", type=int, default=TOKENS)
    p.add_argument("--modelo", default=MODELO, help="who writes the working notes")
    p.add_argument("--pagina", default=PAGINA, help="folder with the owner's page data, to know which requests are done")
    p.set_defaults(fn=ligar)
    acoes.add_parser("desligar", help="back to Pi's own compaction, at once").set_defaults(fn=desligar)
    acoes.add_parser("situacao", help="on or off, and the last swaps").set_defaults(fn=situacao)
    acoes.add_parser("falas", help="what the owner said and is still open").set_defaults(fn=listar)
    acoes.add_parser("retrato", help="open workers and questions, as text for the state").set_defaults(fn=retrato)
    p = acoes.add_parser("ver", help="one message in full")
    p.add_argument("chave")
    p.set_defaults(fn=lambda a: fala(a.chave))
    p = acoes.add_parser("fechar", help="close a request of the owner, saying where it ended")
    p.add_argument("chave")
    p.add_argument("onde")
    p.set_defaults(fn=fechar)
