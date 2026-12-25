import json
from datetime import timedelta
from statistics import median

from scripts.aprender import banco as leitura_diaria
from scripts.coletor import guarda, ideias

JANELA = timedelta(days=30)
IDADE_MINIMA = timedelta(hours=24)
AMOSTRA_PEQUENA = 8
MOSTRADOS = 10
AVISO = "veio de conversa privada"


def _posts(catalogo):
    if not catalogo.exists():
        return []
    posts = [json.loads(linha) for linha in catalogo.read_text(encoding="utf-8").split("\n") if linha]
    return [post for post in posts if isinstance(post.get("metricas", {}).get("visualizacoes"), int)]


def classificar(posts):
    if not posts:
        return {}
    fim = max(guarda.momento(post["medido_em"]) for post in posts)
    tipos = {}
    for post in posts:
        nasceu = guarda.momento(post["data"])
        if fim - nasceu <= JANELA and guarda.momento(post["medido_em"]) - nasceu >= IDADE_MINIMA:
            tipos.setdefault(post["formato"], []).append(post)
    return {tipo: _separar(lista) for tipo, lista in tipos.items()}


def _vistas(post):
    return post["metricas"]["visualizacoes"]


def _separar(posts):
    ordem = sorted(posts, key=_vistas, reverse=True)
    quarto = -(-len(ordem) // 4)
    alto, baixo = _vistas(ordem[quarto - 1]), _vistas(ordem[-quarto])
    return {
        "amostra": len(ordem),
        "mediana": median(map(_vistas, ordem)),
        "corte": alto,
        "certo": [post for post in ordem if _vistas(post) >= alto and alto > baixo],
        "errado": [post for post in reversed(ordem) if _vistas(post) <= baixo and alto > baixo],
    }


def _linha(post):
    texto = " ".join(post["texto"].split())[:140]
    return f"- {_vistas(post)} visualizações, {post['data'][:10]}: {texto} ({post.get('url', post['id'])})"


def pagina(tipos):
    linhas = ["# Melhores resultados e piores resultados", "", "Cada tipo só se compara com ele mesmo; certo é ficar entre os 25% mais vistos, nos últimos 30 dias."]
    for tipo, lido in sorted(tipos.items()):
        aviso = ", amostra pequena: não conclua" if lido["amostra"] < AMOSTRA_PEQUENA else ""
        linhas += ["", f"## {tipo} (amostra: {lido['amostra']}{aviso})", ""]
        linhas.append(f"Mediana {lido['mediana']:g}; entra nos 25% com {lido['corte']} (corte superior).")
        for titulo, chave in (("Renderam mais", "certo"), ("Renderam menos", "errado")):
            linhas += ["", f"### {titulo} ({len(lido[chave])} de {lido['amostra']})", ""]
            linhas += [_linha(post) for post in lido[chave][:MOSTRADOS]]
    return "\n".join(linhas) + "\n"


def banco(guardadas, da_voz=()):
    linhas = ["# Ideias guardadas"]
    guardadas = [ideia for ideia in guardadas if ideia.get("id") not in {nova["id"] for nova in da_voz}]
    if da_voz:
        linhas += ["", leitura_diaria.pagina(da_voz).rstrip()]
    for estado in ideias.SEGUINTES:
        deste = [ideia for ideia in guardadas if ideia["estado"] == estado]
        if deste:
            linhas += ["", f"## {estado.capitalize()} ({len(deste)})", ""]
        for ideia in reversed(deste):
            privada = any(fonte.startswith("whatsapp:") for fonte in ideia["fonte"])
            aviso = f" **[{AVISO}]**" if privada else ""
            linhas.append(f"- **{ideia['assunto']}** ({ideia['formato_sugerido']}, {ideia['privacidade']}){aviso}: {ideia['resumo']}")
            linhas.append(f"  - fonte: {', '.join(ideia['fonte'])}")
    return "\n".join(linhas) + "\n"


def escrever(pasta):
    guarda.trocar(pasta / "ideias/ranking.md", pagina(classificar(_posts(pasta / "catalogo.jsonl"))))
    guarda.trocar(pasta / "ideias/banco.md", banco(ideias.ler(pasta), leitura_diaria.ler(pasta)))
