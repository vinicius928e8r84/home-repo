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
NUMERO = re.compile(r"\b\d\d-\d\d-[0-9a-f]{8}\b")
PRIVADA = "conversa privada"
ORIGENS = ("aberta", PRIVADA)
MARCA = f"veio de {PRIVADA}"
VOTO = re.compile(rf"^[\w-]+: (Aprovar|Mudar|Não)( \({MARCA}\))?(?:: (\".*\"))?$")


def ler(pasta=PASTA):
    estado = {"posts": [], "votos": [], "registro": [], "gasto": {}}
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


def _digesto(dados):
    return None if dados is None else hashlib.sha256(dados).hexdigest()


def selo(partes, imagem=None, origem=None):
    return hashlib.sha256(json.dumps([partes, _digesto(imagem), origem], ensure_ascii=False).encode()).hexdigest()


def selo_do_post(post, partes, pasta):
    return selo(partes, imagem_de(post, pasta), post.get("origem"))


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
    if pedido.get("origem") not in ORIGENS:
        raise ValueError(f"falta a origem do rascunho: {' ou '.join(ORIGENS)}")
    partes = [texto.composto(parte) for parte in pedido["partes"]]
    zona = fuso(pasta)
    quando = momento(pedido.get("quando") or agora.isoformat(), zona).astimezone(zona).isoformat()
    post = {"quando": quando, "partes": partes, "estado": "rascunho", "enviados": []}
    post |= {"origem": pedido["origem"], "criado_em": agora.isoformat()}
    dados = None
    if pedido.get("imagem"):
        post["imagem"], dados = _guardar_imagem(Path(pedido["imagem"]), pasta)
        post["sha_da_imagem"] = _digesto(dados)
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
    return [texto.composto(parte) for parte in partes if parte]


def _achados(post, partes):
    achados = [achado for parte in partes for achado in texto.problemas(parte)] or ([] if partes else ["vazio"])
    if len({texto.igual(parte) for parte in partes}) < len(partes):
        achados.append("partes repetidas")
    ja_no_ar = len(post.get("enviados", []))
    if partes[:ja_no_ar] != post["partes"][:ja_no_ar]:
        achados.append("mudou uma parte que já saiu")
    return achados


def _reprovar(post):
    post["estado"] = "parado" if post.get("enviados") else "rascunho"
    post.pop("selo", None)


def aprovar(post, partes, pasta, agora):
    achados = _achados(post, partes)
    if post.get("origem") not in ORIGENS:
        achados.append("sem a origem do rascunho")
    if post.get("imagem") and _digesto(imagem_de(post, pasta)) != post.get("sha_da_imagem"):
        achados.append("a imagem não é a que está no rascunho")
    if achados:
        _reprovar(post)
        return f"{post['id']}: não aprovado ({', '.join(achados)})"
    post.update(partes=partes, estado="aprovado", selo=selo_do_post(post, partes, pasta), aprovado_em=agora.isoformat())
    if agora - momento(post["quando"]) > VALIDADE:
        post["quando"] = agora.isoformat()
    return ""


def _entender(post, linhas):
    achado = VOTO.match(next(iter(linhas)))
    if len(linhas) > 1:
        raise ValueError("dois votos diferentes")
    if not achado:
        raise ValueError("voto que não entendi")
    voto, marca, escrito = achado.groups()
    if voto == "Não":
        return None
    partes = em_partes(json.loads(escrito)) if escrito else []
    if voto == "Aprovar" and escrito:
        raise ValueError("Aprovar não leva texto, para trocar é Mudar")
    if voto == "Mudar" and not partes:
        raise ValueError("Mudar precisa do texto novo")
    if bool(marca) != (post.get("origem") == PRIVADA):
        raise ValueError(f"a marca '{MARCA}' do voto não bate com a origem do rascunho")
    return partes or post["partes"]


def _votar(post, linhas, pasta, agora):
    try:
        partes = _entender(post, linhas)
    except ValueError as erro:
        _reprovar(post)
        return f"{post['id']}: não aprovado ({erro})"
    if partes is None:
        post["estado"] = "recusado"
        return ""
    return aprovar(post, partes, pasta, agora)


def _separar(votos):
    cabecalho, dados = [], {}
    for linha in filter(None, map(str.strip, votos.splitlines())):
        numeros = NUMERO.findall(linha.partition('"')[0])
        if not numeros:
            cabecalho.append(linha)
        for numero in numeros:
            dados.setdefault(numero, set()).add(linha)
    return cabecalho, dados


def _destino(estado, numero):
    post = next((p for p in estado["posts"] if p["id"] == numero), None)
    if not post:
        return None, f"não há post {numero} na fila: o voto não valeu"
    if post["estado"] not in VOTAVEIS:
        return None, f"{numero} está {post['estado']}: o voto não mudou nada"
    return post, ""


def aplicar_votos(estado, votos, pasta, agora):
    cabecalho, dados = _separar(votos)
    avisos = []
    for numero, linhas in dados.items():
        post, aviso = _destino(estado, numero)
        chave = _digesto("\n".join([*cabecalho, *sorted(linhas)]).encode())
        if post and chave in estado["votos"]:
            aviso = f"{numero}: esse sim já foi usado, um novo precisa vir de uma rodada nova"
        elif post:
            aviso = _votar(post, linhas, pasta, agora)
            if post["estado"] == "aprovado":
                estado["votos"].append(chave)
        avisos.append(aviso)
    return [aviso for aviso in avisos if aviso]


def liberar_link(estado, numero, pasta):
    post = achar(estado, numero)
    if not any(map(texto.tem_link, post["partes"])):
        raise ValueError(f"{numero} não tem link")
    post["link_liberado"] = selo_do_post(post, post["partes"], pasta)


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
