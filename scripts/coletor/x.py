import html
import json
import re
from datetime import UTC, datetime, timedelta
from urllib.parse import urlencode

from scripts.coletor import filtro, guarda
from scripts.coletor.x_conta import API, Recusou, http

MARCAS = {"24h": timedelta(days=1), "7d": timedelta(days=7), "30d": timedelta(days=30)}
SO_DO_DONO = ("24h", "7d")
TETO_DE_LEITURAS = 1000
POR_PAGINA = 100
ATRASO = timedelta(minutes=1)
CAMPOS = "created_at,text,conversation_id,entities,attachments,public_metrics"
NOMES = (("post.fields", "note_post"), ("tweet.fields", "note_tweet"))
METRICAS = {
    "visualizacoes": ("impression_count",),
    "curtidas": ("like_count",),
    "respostas": ("reply_count",),
    "reposts": ("repost_count", "retweet_count"),
    "citacoes": ("quote_count",),
    "salvos": ("bookmark_count",),
    "cliques_no_link": ("url_link_clicks",),
    "cliques_no_perfil": ("user_profile_clicks",),
}
OBRIGATORIAS = ("visualizacoes", "curtidas", "respostas", "reposts")
LINK_DE_POST = re.compile(r"https://(?:x|twitter)\.com/\w+/status/\d+")


class GastoAlto(RuntimeError):
    pass


class Leitor:
    def __init__(self, conta, chamar=http):
        self.usuario, self.cabecalhos = conta
        self.chamar = chamar
        self.lidos = 0

    def _pagina(self, lista, campos, extras):
        for posicao, (parametro, texto_longo) in enumerate(NOMES):
            consulta = urlencode({**extras, parametro: f"{campos},{texto_longo}"})
            try:
                return self.chamar(f"{API}/users/{self.usuario}/{lista}?{consulta}", None, self.cabecalhos)
            except Recusou as erro:
                if erro.codigo != 400 or posicao == len(NOMES) - 1:
                    raise

    def ler(self, lista, inicio, fim, campos=CAMPOS, **extras):
        extras |= {"max_results": POR_PAGINA, "start_time": _hora(inicio), "end_time": _hora(fim)}
        while True:
            if self.lidos >= TETO_DE_LEITURAS:
                raise GastoAlto(f"passou de {TETO_DE_LEITURAS} leituras")
            resposta = self._pagina(lista, campos, extras)
            itens = resposta.get("data", [])
            self.lidos += len(itens)
            yield from itens
            proxima = resposta.get("meta", {}).get("next_token")
            if not proxima:
                return
            extras["pagination_token"] = proxima


def _hora(quando):
    return f"{quando.astimezone(UTC):%Y-%m-%dT%H:%M:%SZ}"


def _texto(item):
    longo = item.get("note_post") or item.get("note_tweet") or {}
    return html.unescape(longo.get("text") or item["text"])


def _tipo(item):
    if item["conversation_id"] != item["id"]:
        return "resposta" if item["text"].startswith("@") else "fio"
    urls = item.get("entities", {}).get("urls", [])
    return "citacao" if any(LINK_DE_POST.match(url.get("expanded_url", "")) for url in urls) else "post"


def registro(item, tipo=None):
    return {
        "id": f"x:{item['id']}",
        "fonte": "x",
        "data": item["created_at"],
        "tipo": tipo or _tipo(item),
        "texto": filtro.sem_segredo(_texto(item)),
        "link": f"https://x.com/i/status/{item['id']}",
        "midia": bool(item.get("attachments")),
    }


def medicao(item, marca, agora):
    contagens = {**item.get("public_metrics", {}), **item.get("non_public_metrics", {})}
    numeros = {
        nome: next(contagens[chave] for chave in chaves if chave in contagens)
        for nome, chaves in METRICAS.items()
        if any(chave in contagens for chave in chaves)
    }
    faltam = [nome for nome in OBRIGATORIAS if nome not in numeros]
    if faltam:
        raise ValueError(f"o X não mandou {', '.join(faltam)}")
    return {
        "id": f"x:{item['id']}:{marca}",
        "fonte": "x",
        "data": _hora(agora),
        "texto": "",
        "post": f"x:{item['id']}",
        "marca": marca,
        "metricas": numeros,
    }


def _janelas(anterior, agora, primeira):
    yield ("historico" if primeira else "chegada"), anterior, agora
    if not primeira:
        for marca, idade in MARCAS.items():
            yield marca, anterior - idade, agora - idade


def _ler_tudo(leitor, anterior, agora, primeira):
    posts, medicoes = [], []
    for marca, inicio, fim in _janelas(anterior, agora, primeira):
        campos = CAMPOS + (",non_public_metrics" if marca in SO_DO_DONO else "")
        for item in leitor.ler("tweets", inicio, fim, campos, exclude="retweets"):
            posts.append(registro(item))
            medicoes.append(medicao(item, marca, agora))
    for item in leitor.ler("mentions", anterior, agora, "created_at,text,conversation_id"):
        posts.append(registro(item, "mencao"))
    return posts, medicoes


def coletar(pasta, leitor, desde, agora=None):
    caminho = pasta / "bruto/x-estado.json"
    estado = json.loads(caminho.read_text(encoding="utf-8")) if caminho.exists() else {}
    if estado.get("parado"):
        raise GastoAlto("parado pelo teto de leituras")
    agora = (agora or datetime.now(UTC)) - ATRASO
    primeira = "ate" not in estado
    anterior = guarda.momento(f"{desde}T00:00:00Z" if primeira else estado["ate"])
    if agora - anterior < ATRASO:
        return 0
    try:
        posts, medicoes = _ler_tudo(leitor, anterior, agora, primeira)
    except GastoAlto:
        guarda.trocar(caminho, json.dumps({**estado, "parado": True}))
        raise
    novos = guarda.acrescentar(pasta / "bruto/x.jsonl", posts)
    guarda.acrescentar(pasta / "bruto/x-medicoes.jsonl", medicoes)
    guarda.trocar(caminho, json.dumps({"ate": _hora(agora), "lidos": leitor.lidos}))
    return novos


def catalogo(posts, medicoes):
    por_post = {}
    for medida in medicoes:
        por_post.setdefault(medida["post"], {})[medida["marca"]] = medida
    for post in posts:
        medidas = por_post.get(post["id"])
        if medidas:
            ultima = max(medidas.values(), key=lambda medida: medida["data"])
            yield {
                "id": post["id"],
                "rede": "x",
                "url": post["link"],
                "data": post["data"],
                "formato": post["tipo"],
                "midia": post["midia"],
                "texto": post["texto"],
                "metricas": ultima["metricas"],
                "medido_em": ultima["data"],
                "por_idade": {marca: medida["metricas"] for marca, medida in medidas.items()},
            }
