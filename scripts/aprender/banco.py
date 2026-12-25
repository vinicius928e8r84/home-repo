import hashlib

from scripts.aprender import barrar, regras
from scripts.coletor import filtro, ideias, segredo

ARQUIVO = "ideias/da-voz.jsonl"
FORMATOS = ("vídeo", "post", "thread", "artigo", "reply", "quote")
FONTES = {
    "zap": "WhatsApp",
    "fala": "conversa com agente",
    "chief": "pedido ou decisão",
    "escolha": "decisão em página",
    "video": "gravação",
    "roteiro": "nota em roteiro",
    "ditado": "ditado",
    "wispr": "ditado do Wispr",
    "barra": "nota em página",
    "postou": "publicação",
    "resposta": "revisão de resposta",
    "post": "nota em post",
}
SEM_IDEIA = ("cortou",)
TETO_DA_IDEIA = 300
GUARDADAS = 300


def ler(pasta):
    return regras.ler(pasta / ARQUIVO)


def gravar(pasta, todas):
    regras.gravar(pasta / ARQUIVO, todas)


def ja_propostas(pasta):
    antigas = [{"id": i["id"], "ideia": i["assunto"], "formato": i["formato_sugerido"]} for i in ideias.ler(pasta)]
    nossas = {i["id"]: {campo: i[campo] for campo in ("id", "ideia", "formato")} for i in ler(pasta)}
    return list(({i["id"]: i for i in antigas} | nossas).values())


def serve(texto, limpar):
    if "[pessoa]" in texto or limpar(texto) != texto or segredo.sem_segredo(texto) != texto:
        return False
    return not barrar.motivo(texto, de_conversa=True) and not barrar.de_terceiro(texto)


def _formato(pedido):
    return next((f for f in FORMATOS if filtro.dobrar(f) == filtro.dobrar(str(pedido))), "")


def _lugar(item, por_id, limpar):
    if antiga := por_id.get(item.get("id")):
        return antiga
    texto, formato = " ".join(str(item.get("ideia", "")).split()), _formato(item.get("formato"))
    if not formato or not regras.MENOR_TRECHO <= len(texto) <= TETO_DA_IDEIA or regras.LINK.search(texto) or not serve(texto, limpar):
        return None
    numero = "voz-" + hashlib.sha256(filtro.dobrar(texto).encode()).hexdigest()[:8]
    return por_id.get(numero) or {"id": numero, "ideia": texto, "formato": formato, "vezes": 0, "grupos": [], "provas": []}


def _provas(item, unidades, limpar):
    lidas = (regras.prova(citada, unidades) for citada in item.get("provas") or [])
    return [p for p in lidas if p and p["origem"] not in SEM_IDEIA and serve(p["trecho"], limpar)]


def juntar(pasta, propostas, unidades, limpar):
    base = {i["id"]: i | {"vezes": 0, "grupos": [], "provas": []} for i in ja_propostas(pasta)}
    por_id = base | {i["id"]: i for i in ler(pasta)}
    aceitas = 0
    for item in propostas:
        if not isinstance(item, dict):
            continue
        provas = _provas(item, unidades, limpar)
        ideia = provas and _lugar(item, por_id, limpar)
        if not ideia:
            continue
        regras.somar(ideia, provas)
        por_id[ideia["id"]] = ideia
        aceitas += 1
    usadas = sorted((i for i in por_id.values() if i["vezes"]), key=_forca, reverse=True)
    gravar(pasta, usadas[:GUARDADAS])
    return aceitas


def _forca(ideia):
    return ideia["vezes"], max(p["data"] for p in ideia["provas"])


def pagina(todas):
    linhas = ["## Da leitura diária", "", "Rascunhos: publicar exige aprovação prévia da redação final."]
    for ideia in sorted(todas, key=_forca, reverse=True):
        privada = " **[veio de conversa privada]**" if any(p["origem"] == "zap" for p in ideia["provas"]) else ""
        linhas += ["", f"- **{ideia['ideia']}** ({ideia['formato']}; apareceu {ideia['vezes']}x){privada}"]
        linhas += [f"  - {p['data']}, {FONTES.get(p['origem'], p['origem'])}: «{p['trecho']}»" for p in ideia["provas"][-3:]]
    return "\n".join(linhas) + "\n"
