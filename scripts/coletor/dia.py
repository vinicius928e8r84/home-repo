from collections import Counter, defaultdict

from scripts.coletor import filtro, ia, lavish
from scripts.coletor.guarda import momento
from scripts.coletor.temas import temas_intimos

GUARDADOS = ("fala", "repasse", "escolha", "colado", "anexo", "zap", "zap_outro")
TETO_DO_TRECHO = 1500
PUBLICAS = ("github", "x")
DE_OUTROS = ("mencao", "zap_outro")


def classificar(registro):
    if registro["fonte"] in PUBLICAS:
        return registro["tipo"], registro["texto"], []
    if registro["fonte"] == "lavish":
        return lavish.classificar(registro)
    if registro["fonte"] == "whatsapp":
        return ("zap" if registro["autor"] == "eu" else "zap_outro"), registro["texto"], []
    return *ia.classificar(registro), []


def filtrar(registros, trocar, fuso=None):
    vistos = set()
    for registro in sorted(registros, key=lambda registro: momento(registro["data"])):
        tipo, texto, comentarios = classificar(registro)
        publica = registro["fonte"] in PUBLICAS
        if registro["fonte"] == "x":
            texto = filtro.sem_perfil(texto)
        quando = momento(registro["data"], fuso)
        chave = registro["id"] if publica or registro["fonte"] == "whatsapp" else (quando.date(), filtro.dobrar(texto))
        if chave in vistos or not texto or not (publica or tipo in GUARDADOS):
            continue
        vistos.add(chave)
        limpo = {**registro, "tipo": tipo, "texto": trocar(texto), "dia": f"{quando:%Y-%m-%d}", "hora": f"{quando:%H:%M}"}
        if comentarios:
            limpo["comentarios"] = [trocar(comentario) for comentario in comentarios]
        if "link" in registro and not publica:
            limpo["link"] = trocar(registro["link"])
        temas = [] if publica and tipo not in DE_OUTROS else temas_intimos("\n".join([texto, *comentarios]))
        if limpo.pop("intima", False):
            temas = ["conversa íntima", *temas]
        if temas:
            limpo["intimo"] = temas
        yield limpo


def por_dia(registros):
    dias = defaultdict(list)
    for registro in registros:
        dias[registro["dia"]].append(registro)
    return dias


def separar(registros):
    abertos = [registro for registro in registros if not registro.get("intimo")]
    return abertos, [registro for registro in registros if registro.get("intimo") and registro["tipo"] not in DE_OUTROS]


def _encurtar(texto):
    return texto if len(texto) <= TETO_DO_TRECHO else texto[:TETO_DO_TRECHO].rstrip() + " (continua no filtrado)"


def _citar(texto):
    return "\n".join(f"> {linha}".rstrip() for linha in _encurtar(texto).splitlines())


def _falas(registros):
    return [f"**{registro['hora']}**\n{_citar(registro['texto'])}\n" for registro in registros]


def _conversas(registros):
    grupos = defaultdict(list)
    for registro in registros:
        grupos[registro["conversa"]].append(registro)
    for conversa, itens in grupos.items():
        yield f"### Conversa {conversa}"
        yield from (f"- {item['hora']} {_encurtar(' '.join(item['texto'].split()))}" for item in itens)


def _feito(registros):
    grupos = defaultdict(list)
    for registro in registros:
        grupos[(registro["repo"], registro["publico"])].append(registro)
    linhas = []
    for (repo, publico), itens in sorted(grupos.items()):
        linhas.append(f"### {repo}" + ("" if publico else " (privado: perguntar antes de publicar)"))
        linhas += [f"- [{item['texto']}]({item['link']})" for item in itens]
    return linhas


def pagina(dia, registros):
    abertos, intimos = separar(registros)
    tipos = defaultdict(list)
    for registro in abertos:
        tipos[registro["tipo"]].append(registro)
    contas = Counter(registro["tipo"] for registro in abertos)
    secoes = (
        ("Entregou (PRs mescladas)", _feito(tipos["pr_mesclada"])),
        ("Postou no X", _falas(tipos["post"] + tipos["citacao"] + tipos["fio"])),
        ("Respondeu no X", _falas(tipos["resposta"])),
        ("Falaram com ele no X", _falas(tipos["mencao"])),
        ("Decidiu nas páginas", _falas(tipos["escolha"])),
        ("Disse", _falas(tipos["fala"])),
        ("Disse no WhatsApp", list(_conversas(tipos["zap"]))),
        ("Pediu por outro agente (resumo, não é a voz dele)", _falas(tipos["repasse"])),
        ("Abriu para fazer", _feito(tipos["issue_aberta"])),
    )
    linhas = [f"# {dia}", ""]
    linhas.append(
        f"{contas['fala']} falas, {contas['escolha']} decisões, {contas['pr_mesclada']} PRs mescladas, "
        f"{contas['issue_aberta']} issues abertas e {contas['issue_fechada']} fechadas. "
        f"{len(intimos)} trechos íntimos ficaram na pasta de autoconhecimento e "
        f"{len(registros) - len(abertos) - len(intimos)} de outras pessoas ficaram só no bruto."
    )
    for titulo, corpo in secoes:
        if corpo:
            linhas += ["", f"## {titulo}", "", *corpo]
    return "\n".join(linhas) + "\n"


def pagina_intima(dia, registros):
    linhas = [f"# {dia}: autoconhecimento, privado", ""]
    for registro in registros:
        ditos = [registro["texto"], *(nota for nota in registro.get("comentarios", []) if nota not in registro["texto"])]
        linhas.append(f"**{registro['hora']}** ({', '.join(registro['intimo'])})\n{_citar(chr(10).join(ditos))}\n")
    return "\n".join(linhas)
