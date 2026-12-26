import json
import re
import statistics
import unicodedata
from datetime import timedelta

from scripts.coletor import guarda, robo_x

JANELA_DA_RESPOSTA, JANELA_DO_NICHO, JANELA_DOS_DELE = timedelta(hours=24), timedelta(days=3), timedelta(days=30)
TETO = {"respostas": 10, "citacoes": 10, "assuntos": 8}
POR_AUTOR = 2
QUENTE = 1.5
CURTAS = frozenset(["ai", "ia", "llm", "mcp", "gpu", "api", "seo"])
COMUNS = frozenset(
    ["that", "this", "with", "from", "your", "have", "just", "will", "what", "when", "they", "them", "their", "about", "more", "than", "been", "were", "into", "only", "over", "like", "some", "would", "could", "should", "there", "here", "make", "made", "much", "many", "very", "also", "even", "because", "while", "every", "still", "need", "want", "know", "think", "going", "thing", "things", "time", "people", "best", "most", "first", "last", "next", "back", "good", "great", "really", "actually", "https", "post", "today", "week", "year", "years", "being", "does", "doing", "done", "using", "used", "uses", "para", "como", "mais", "isso", "esse", "essa", "esta", "este", "está", "estão", "voce", "você", "uma", "por", "que", "nao", "não", "com", "sem", "dos", "das", "pelo", "pela", "muito", "muita", "também", "porque", "quando", "onde", "quem", "qual", "tudo", "todo", "toda", "cada", "ainda", "agora", "hoje", "aqui", "ali", "então", "entre", "sobre", "depois", "antes", "fazer", "feito", "vai", "vou", "tem", "têm", "ser", "estar", "foi", "era", "são", "meu", "minha", "seu", "sua", "nosso", "nossa", "eles", "elas", "dele", "dela", "mesmo", "mesma", "coisa", "coisas", "gente"]
)


def termos(texto):
    limpo = re.sub(r"https?://\S+|@\w+", " ", texto.lower())
    achados = re.findall(r"[^\W\d_][\w-]+", unicodedata.normalize("NFC", limpo))
    return {t for t in achados if t in CURTAS or (len(t) >= 4 and t not in COMUNS)}


def forca(post):
    numeros = post.get("numeros") or {}
    return (numeros.get("curtidas") or 0) + 2 * (numeros.get("respostas") or 0) + 2 * (numeros.get("reposts") or 0)


def _normais(registros):
    por_autor = {}
    for r in registros:
        por_autor.setdefault(r["autor"].lower(), {})[r["link"]] = forca(r)
    return {autor: statistics.median(v.values()) for autor, v in por_autor.items() if len(v) >= 3}


def _dentro(registro, agora, janela):
    return bool(registro.get("data")) and guarda.momento(registro["data"]) + janela >= agora


def interesses(persona, agora):
    dele = guarda.ler(persona / "robo-coleta/meus-posts.jsonl") + guarda.ler(persona / "bruto/github.jsonl")
    salvos = [r for r in guarda.ler(persona / "bruto/x-robo.jsonl") if r["secao"] == "bookmarks"]
    return set().union(*(termos(r["texto"]) for r in [*dele, *salvos] if _dentro(r, agora, JANELA_DOS_DELE)))


def _medido(post, normais, dele):
    normal = normais.get(post["autor"].lower())
    acima = round(forca(post) / max(normal, 1), 2) if normal is not None else 1.0
    campos = {k: post.get(k) for k in ("link", "autor", "texto", "data", "numeros")}
    return campos | {"acima_do_normal": acima, "cruza": sorted(termos(post["texto"]) & dele)[:5]}


def _escolher(medidos, ordem, teto, fora):
    escolhidos, por_autor = [], {}
    for post in sorted(medidos, key=ordem, reverse=True):
        autor = post["autor"].lower()
        if post["link"] in fora or por_autor.get(autor, 0) >= POR_AUTOR:
            continue
        por_autor[autor] = por_autor.get(autor, 0) + 1
        escolhidos.append(post)
        if len(escolhidos) == teto:
            break
    return escolhidos


def assuntos(nucleo, reforco):
    juntos = {}
    for post in nucleo:
        for termo in termos(post["texto"]):
            juntos.setdefault(termo, []).append(post)
    achados = []
    for termo, posts in juntos.items():
        autores = {p["autor"].lower() for p in posts}
        if len(autores) < 2:
            continue
        extra = {p["autor"].lower() for p in reforco if termo in termos(p["texto"])} - autores
        achados.append(
            {
                "termo": termo,
                "pessoas": len(autores),
                "reforco": len(extra),
                "quente": any(p["acima_do_normal"] >= QUENTE for p in posts),
                "links": [p["link"] for p in posts][:3],
            }
        )
    achados.sort(key=lambda a: (a["quente"], a["pessoas"], a["reforco"], a["termo"]), reverse=True)
    return achados[: TETO["assuntos"]]


def escolher(persona, agora):
    registros = guarda.ler(persona / "bruto/x-robo.jsonl")
    normais, dele = _normais(registros), interesses(persona, agora)
    recentes = {r["link"]: r for r in registros if _dentro(r, agora, JANELA_DO_NICHO) and r["autor"].lower() != robo_x.DELE}
    por_secao = {s: [_medido(r, normais, dele) for r in recentes.values() if r["secao"] == s] for s in ("marcados", "seguindo")}
    nucleo = por_secao["marcados"]
    frescos = [p for p in nucleo if _dentro(p, agora, JANELA_DA_RESPOSTA)]
    respostas = _escolher(frescos, lambda p: (bool(p["cruza"]), p["acima_do_normal"], p["data"]), TETO["respostas"], set())
    ja = {p["link"] for p in respostas}
    citacoes = _escolher(nucleo, lambda p: (p["acima_do_normal"], len(p["cruza"]), forca(p)), TETO["citacoes"], ja)
    nicho = assuntos(nucleo, por_secao["seguindo"])
    for assunto in nicho:
        assunto["cruza_com_ele"] = assunto["termo"] in dele
    return {"respostas": respostas, "citacoes": citacoes, "assuntos": nicho}


def gravar(persona, agora):
    escolha = escolher(persona, agora)
    pasta = guarda.pasta_privada(persona / "robo-coleta")
    guarda.trocar(pasta / "candidatos.json", json.dumps(escolha, ensure_ascii=False, indent=1))
    return escolha
