import json
import re

from scripts import pessoal
from scripts.coletor.guarda import momento

AVISO = re.compile(
    r"\[(?:crew|time|resumo|lavish|chief|Lembrete de hora em hora|Request interrupted|Your context was compacted)\b"
    r"|The conversation history before this point"
)
AGENTE = re.compile(r"Chief do (?:PC|Mac)\b|Leia o arquivo\b|Reply with exactly\b")
DONO = "|".join(re.escape(nome) for nome in ("Dono", pessoal.dado("nome")) if nome)
REPASSE = re.compile(rf"\ufeff?(?:(?:{DONO}) \(via \w+\)|(?:Ordem|Nota|Recado|Complemento|Pedido(?: urgente)?) do (?:{DONO})\b)")
COLADO = re.compile(
    r"\*\*|Video review of |Set up \w+ for me: fetch |Part \d+ lines that are not"
    r"|[^\n]{0,120}\b(?:julgamento do dono|voto do dono)\b|#\d+ rodada \d"
)
EMENDA = re.compile(rf"{REPASSE.pattern}|\bVideo review of \S+: sent")
SKILL = re.compile(r"<skill\b[^>]*>.*?</skill>", re.S)
IMAGEM = re.compile(r"\S*/herdr-clipboard-images\S*")
ANEXO = re.compile(r"(?:https?://\S+|file://\S+|\[imagem\]|\s)+")
MARCA = '"role":"user"'
DADO_DO_WHATSAPP = re.compile(
    r"whatsapp\.jsonl|whatsapp-export|whatsapp-web/|voz/seca\.jsonl|_chat\.txt|ChatStorage\.sqlite"
    r"|persona/(?:filtrado|bruto|dia|autoconhecimento)\b|filtrado/\d{4}-\d{2}-\d{2}"
)
COMECO = 400


def texto_de(mensagem):
    conteudo = mensagem.get("content")
    if isinstance(conteudo, str):
        return conteudo
    partes = [parte.get("text", "") for parte in conteudo or [] if parte.get("type") == "text"]
    return "\n".join(partes)


def limpar(texto):
    texto = IMAGEM.sub("[imagem]", SKILL.sub("", texto)).strip()
    emenda = EMENDA.search(texto)
    return texto[: emenda.start()].strip() if emenda and emenda.start() else texto


def classificar(registro):
    texto = registro["texto"]
    if AVISO.match(texto):
        return "aviso", texto
    if AGENTE.match(texto) or (registro["worker"] and registro["primeira"]):
        return "agente", texto
    if REPASSE.match(texto):
        return "repasse", texto
    limpo = limpar(texto)
    if not limpo:
        return "skill", texto
    if ANEXO.fullmatch(limpo):
        return "anexo", limpo
    return ("colado" if COLADO.match(limpo) else "fala"), limpo


def _registro(linha, caminho):
    try:
        mensagem = json.loads(linha)
        momento(mensagem["timestamp"])
        return {
            "id": f"ia:{caminho.stem}:{mensagem['id']}",
            "fonte": "ia",
            "data": mensagem["timestamp"],
            "texto": texto_de(mensagem["message"]).strip(),
            "link": f"{caminho.parent.name}/{caminho.name}",
        }
    except (ValueError, KeyError, TypeError, AttributeError):
        return None


def ler_sessao(caminho):
    de_worker = "worktrees" in caminho.parent.name
    primeira = True
    with open(caminho, encoding="utf-8", errors="replace") as linhas:
        for linha in linhas:
            if MARCA not in linha[:COMECO]:
                continue
            registro = _registro(linha, caminho)
            if registro:
                registro |= {"worker": de_worker, "primeira": primeira}
            primeira = False
            if not registro:
                yield None
            elif registro["texto"] and (not de_worker or classificar(registro)[0] == "fala"):
                yield registro


def _chamadas(linha):
    try:
        partes = json.loads(linha)["message"]["content"]
        return [json.dumps(p.get("arguments"), ensure_ascii=False) for p in partes if p.get("type") == "toolCall"]
    except (ValueError, KeyError, TypeError, AttributeError):
        return [linha]


def leu_whatsapp(caminho):
    with open(caminho, encoding="utf-8", errors="replace") as linhas:
        suspeitas = (linha for linha in linhas if '"toolCall"' in linha and DADO_DO_WHATSAPP.search(linha))
        return any(DADO_DO_WHATSAPP.search(chamada) for linha in suspeitas for chamada in _chamadas(linha))


def coletar(pasta_das_sessoes, casa):
    for pasta in sorted(pasta_das_sessoes.iterdir()):
        de_worker = "worktrees" in pasta.name
        if casa not in pasta.name and not de_worker:
            continue
        for caminho in sorted(pasta.glob("*.jsonl")):
            if not (de_worker and leu_whatsapp(caminho)):
                yield from ler_sessao(caminho)
