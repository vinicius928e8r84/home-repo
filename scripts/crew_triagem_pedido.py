import re
import unicodedata

Fail = None
crew = None

ROTAS = ("fazer", "trava", "nota", "prototipo", "grill", "wayfinder")
TIPOS = ("implement", "fix", "prototype")
FORMATO = re.compile(r"^\s*([^\W\d_]+)\s*:\s*(\S.*?)\s*$", re.S)
DICA = "--triagem \"<rota>: <por quê>\", com rota em %s (ou \"nao: <por quê>\", que só registra o motivo e não abre worker). Critérios: .agents/skills/triagem-de-pedido/SKILL.md" % "|".join(ROTAS)


def sem_acento(texto):
    return "".join(c for c in unicodedata.normalize("NFKD", texto) if not unicodedata.combining(c)).lower()


def exige(a, tipo):
    return tipo in TIPOS or getattr(a, "etapa", None) == "fix"


def ler(texto):
    achou = FORMATO.match(texto or "")
    rota = sem_acento(achou.group(1)) if achou else None
    if rota not in (*ROTAS, "nao"):
        raise Fail("triagem", "todo pedido de implement, fix ou prototype passa pela triagem antes de abrir worker: dê %s. Veio %r." % (DICA, texto))
    return rota, achou.group(2)


def chave(nome):
    return "tarefa:%s" % nome


def registrar(nome, rota, motivo):
    uma = crew.module("crew_uma_revisao")
    livro = uma.ler_livro()
    livro.setdefault(chave(nome), {})["triagem"] = {"rota": rota, "motivo": motivo, "at": uma.agora()}
    uma.gravar_livro(livro)


def ja_registrada(nome):
    return "triagem" in crew.module("crew_uma_revisao").ler_livro().get(chave(nome), {})


def conferir(a, nome, tipo):
    if not exige(a, tipo):
        return None
    if getattr(a, "da_fila", False) and ja_registrada(nome):
        return None
    rota, motivo = ler(getattr(a, "triagem", None))
    dry = bool(getattr(a, "dry_run", False))
    if not dry:
        registrar(nome, rota, motivo)
    if rota == "nao":
        return {"ok": True, "aberto": False, "dry_run": dry, "triagem": "nao", "motivo": motivo, "guardado_em": chave(nome),
                "aviso": "a triagem disse nao: nenhum worker foi aberto, só o motivo ficou registrado"}
    return None


def nota_no_pedido(a, pedido):
    achou = FORMATO.match(getattr(a, "triagem", None) or "")
    if not achou:
        return pedido
    return "%s\n\n## Triagem do pedido\n\nRota: %s. Motivo: %s" % (pedido, sem_acento(achou.group(1)), achou.group(2))
