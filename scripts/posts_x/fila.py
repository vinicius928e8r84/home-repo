import hashlib
import json
import re
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from scripts.coletor import guarda
from scripts.posts_x import texto

PASTA = Path.home() / "video-dados/persona/posts"
VALIDADE = timedelta(hours=24)
CAMINHOS = ("api", "site")
FORMATOS = (".png", ".jpg", ".jpeg", ".gif", ".webp")
MAIOR_IMAGEM = 5 * 1024 * 1024
VOTAVEIS = ("rascunho", "aprovado", "parado")
SEPARADOR = "---"
VOTO = re.compile(r"^([\w-]+): (Aprovar|Mudar|Não)(?:: (\".*\"))?$")


def ler(pasta=PASTA):
    estado = {"posts": [], "usados": [], "registro": [], "gasto": {}}
    caminho = pasta / "fila.json"
    if caminho.exists():
        estado |= json.loads(caminho.read_text(encoding="utf-8"))
    return estado


def gravar(estado, pasta=PASTA):
    guarda.trocar(pasta / "fila.json", json.dumps(estado, ensure_ascii=False, indent=1))


def com(estado, *situacoes):
    return sorted((p for p in estado["posts"] if p["estado"] in situacoes), key=lambda p: p["quando"])


def achar(estado, numero):
    for post in estado["posts"]:
        if post["id"] == numero:
            return post
    raise ValueError(f"não há post {numero} na fila")


def fuso(pasta=PASTA):
    arquivo = pasta.parent / "fuso.txt"
    nomes = arquivo.read_text(encoding="utf-8").split() if arquivo.exists() else []
    return ZoneInfo(nomes[0]) if nomes else None


def momento(data, zona=None):
    lido = datetime.fromisoformat(data)
    if lido.tzinfo:
        return lido
    return lido.replace(tzinfo=zona) if zona else lido.astimezone()


def imagem_de(post, pasta):
    if not post.get("imagem"):
        return None
    arquivo = pasta / "imagens" / post["imagem"]
    return arquivo.read_bytes() if arquivo.exists() else b""


def selo(partes, imagem=None):
    digesto = None if imagem is None else hashlib.sha256(imagem).hexdigest()
    return hashlib.sha256(json.dumps([partes, digesto], ensure_ascii=False).encode()).hexdigest()


def _guardar_imagem(origem, pasta):
    extensao = origem.suffix.lower()
    if extensao not in FORMATOS:
        raise ValueError(f"imagem precisa ser {', '.join(FORMATOS)}")
    dados = origem.read_bytes()
    if len(dados) > MAIOR_IMAGEM:
        raise ValueError("imagem passa de 5 MB")
    nome = hashlib.sha256(dados).hexdigest()[:16] + extensao
    destino = guarda.pasta_privada(pasta / "imagens") / nome
    destino.touch(mode=0o600)
    destino.write_bytes(dados)
    return nome, dados


def incluir(estado, pedido, pasta, agora):
    partes = pedido["partes"]
    zona = fuso(pasta)
    quando = momento(pedido.get("quando") or agora.isoformat(), zona).astimezone(zona).isoformat()
    post = {"quando": quando, "partes": partes, "estado": "rascunho", "enviados": []}
    dados = None
    if pedido.get("imagem"):
        post["imagem"], dados = _guardar_imagem(Path(pedido["imagem"]), pasta)
    post["id"] = f"{quando[8:10]}-{quando[5:7]}-{selo(partes, dados)[:8]}"
    if any(p["id"] == post["id"] for p in estado["posts"]):
        raise ValueError(f"{post['id']} já está na fila")
    estado["posts"].append(post)
    return post


def em_partes(escrito):
    partes, atual = [], []
    for linha in [*escrito.split("\n"), SEPARADOR]:
        if linha.strip() == SEPARADOR:
            partes.append("\n".join(atual).strip())
            atual = []
        else:
            atual.append(linha)
    return [parte for parte in partes if parte]


def _achados(post, partes):
    achados = [achado for parte in partes for achado in texto.problemas(parte)] or ([] if partes else ["vazio"])
    if len({texto.igual(parte) for parte in partes}) < len(partes):
        achados.append("partes repetidas")
    ja_no_ar = len(post.get("enviados", []))
    if partes[:ja_no_ar] != post["partes"][:ja_no_ar]:
        achados.append("mudou uma parte que já saiu")
    return achados


def aprovar(post, partes, pasta, agora):
    achados = _achados(post, partes)
    if achados:
        return f"{post['id']}: não aprovado ({', '.join(achados)})"
    post.update(partes=partes, estado="aprovado", selo=selo(partes, imagem_de(post, pasta)), aprovado_em=agora.isoformat())
    if agora - momento(post["quando"]) > VALIDADE:
        post["quando"] = agora.isoformat()
    return ""


def aplicar_votos(estado, votos, pasta, agora):
    por_id = {p["id"]: p for p in com(estado, *VOTAVEIS)}
    avisos = []
    for linha in votos.splitlines():
        achado = VOTO.match(linha.strip())
        post = por_id.get(achado[1]) if achado else None
        if not post:
            continue
        if achado[2] == "Não":
            post["estado"] = "recusado"
        else:
            partes = em_partes(json.loads(achado[3])) if achado[3] else post["partes"]
            avisos.append(aprovar(post, partes, pasta, agora))
    return [aviso for aviso in avisos if aviso]


def liberar_link(estado, numero, pasta):
    post = achar(estado, numero)
    if not any(map(texto.tem_link, post["partes"])):
        raise ValueError(f"{numero} não tem link")
    post["link_liberado"] = selo(post["partes"], imagem_de(post, pasta))


def desfazer(estado, numero):
    post = achar(estado, numero)
    if post["estado"] not in VOTAVEIS:
        raise ValueError(f"{numero} está {post['estado']}: não dá para desfazer por aqui")
    post["estado"] = "recusado" if post.get("enviados") else "rascunho"
    post.pop("selo", None)
    return post["estado"]


def escolher_caminho(estado, nome, numero=None):
    if nome not in CAMINHOS:
        raise ValueError(f"caminho é {' ou '.join(CAMINHOS)}")
    if not numero:
        estado["caminho_padrao"] = nome
        return
    post = achar(estado, numero)
    if post["estado"] not in VOTAVEIS:
        raise ValueError(f"{numero} está {post['estado']}: só troca de caminho depois de provado que não saiu (use retomar)")
    post["caminho"] = nome
