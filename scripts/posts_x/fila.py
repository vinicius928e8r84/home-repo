import hashlib
import json
import re
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from scripts.coletor import guarda
from scripts.posts_x import texto
from scripts.posts_x.caminho import eh_video

PASTA = Path.home() / "video-dados/persona/posts"
VALIDADE = timedelta(hours=24)
CAMINHOS = ("api", "site")
ABERTOS = "na-mao-abertos.json"
DO_X = "x"
FORMATOS = (".png", ".jpg", ".jpeg", ".gif", ".webp", ".mp4")
MAIOR_IMAGEM = 5 * 1024 * 1024
MAIOR_VIDEO = 512 * 1024 * 1024
VOTAVEIS = ("rascunho", "aprovado", "parado")
SEPARADOR = "---"
NUMERO = re.compile(r"(?<![0-9a-f])\d\d-\d\d-[0-9a-f]{8}(?![0-9a-f])", re.I)
PALAVRA_DE_VOTO = re.compile(r"\b(?:aprovar|mudar|n[ãa]o)\b", re.I)
PALAVRA_NAO = re.compile(r"\bn[ãa]o\b", re.I)
PRIVADA = "conversa privada"
ORIGENS = ("aberta", PRIVADA)
MARCA = f"veio de {PRIVADA}"
VOTO = re.compile(rf"^\d\d-\d\d-[0-9a-f]{{8}}(?:#(\d+))?: (Aprovar|Mudar|Não)( \({MARCA}\))?(?:: (\".*\"))?$")


def ler(pasta=PASTA):
    estado = {"posts": [], "registro": [], "gasto": {}}
    caminho = pasta / "fila.json"
    if caminho.exists():
        estado |= json.loads(caminho.read_text(encoding="utf-8"))
    return estado


def gravar(estado, pasta=PASTA):
    guarda.trocar(pasta / "fila.json", json.dumps(estado, ensure_ascii=False, indent=1))


def abertos_a_mao(pasta):
    arquivo = pasta / ABERTOS
    return json.loads(arquivo.read_text(encoding="utf-8")) if arquivo.exists() else {}


def rede_de(dados):
    return dados.get("rede", DO_X)


def com(estado, *situacoes, rede=DO_X):
    return sorted((p for p in estado["posts"] if p["estado"] in situacoes and rede_de(p) == rede), key=lambda p: p["quando"])


def achar(estado, numero):
    for post in estado["posts"]:
        if post["id"] == numero and rede_de(post) == DO_X:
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


def anexo_de(post, pasta):
    if not post.get("anexo"):
        return None
    arquivo = pasta / "anexos" / post["anexo"]
    return arquivo.read_bytes() if arquivo.exists() else b""


def _digesto(dados):
    return None if dados is None else hashlib.sha256(dados).hexdigest()


def anexo_da_parte(post, pasta, indice):
    if indice == 0:
        return anexo_de(post, pasta)
    if indice == 1:
        return anexo_de({"anexo": post.get("anexo_resposta")}, pasta)
    return None


def selo(partes, anexo=None, origem=None, segundo=None):
    conteudo = [partes, _digesto(anexo), origem] + ([] if segundo is None else [_digesto(segundo)])
    return hashlib.sha256(json.dumps(conteudo, ensure_ascii=False).encode()).hexdigest()


def selo_do_post(post, partes, pasta):
    return selo(partes, anexo_de(post, pasta), post.get("origem"), anexo_da_parte(post, pasta, 1))


def nome_do_pedido(post):
    pedido = post.get("pedido", 1)
    return post["id"] if pedido == 1 else f"{post['id']}#{pedido}"


def _gastar_o_pedido(post):
    post["pedido"] = post.get("pedido", 1) + 1


def _guardar_anexo(origem, pasta):
    extensao = origem.suffix.lower()
    if extensao not in FORMATOS:
        raise ValueError(f"anexo precisa ser {', '.join(FORMATOS)}")
    dados = origem.read_bytes()
    if eh_video(dados) != (extensao == ".mp4"):
        raise ValueError(f"{origem.name}: o conteúdo não bate com a extensão")
    if len(dados) > (MAIOR_VIDEO if eh_video(dados) else MAIOR_IMAGEM):
        raise ValueError("vídeo passa de 512 MB" if eh_video(dados) else "imagem passa de 5 MB")
    nome = hashlib.sha256(dados).hexdigest()[:16] + extensao
    destino = guarda.pasta_privada(pasta / "anexos") / nome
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
    if pedido.get("anexo"):
        post["anexo"], dados = _guardar_anexo(Path(pedido["anexo"]), pasta)
        post["sha_do_anexo"] = _digesto(dados)
    if pedido.get("peca"):
        post["peca"] = pedido["peca"]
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
    post.pop("toque", None)


def aprovar(post, partes, pasta, agora):
    achados = _achados(post, partes)
    if post.get("origem") not in ORIGENS:
        achados.append("sem a origem do rascunho")
    if post.get("anexo") and _digesto(anexo_de(post, pasta)) != post.get("sha_do_anexo"):
        achados.append("o anexo não é o que está no rascunho")
    if achados:
        _reprovar(post)
        return f"{post['id']}: não aprovado ({', '.join(achados)})"
    post.update(partes=partes, estado="aprovado", selo=selo_do_post(post, partes, pasta), aprovado_em=agora.isoformat())
    _gastar_o_pedido(post)
    post.pop("toque", None)
    if agora - momento(post["quando"]) > VALIDADE:
        post["quando"] = agora.isoformat()
    return ""


class PedidoAntigo(ValueError):
    def __init__(self, troca_o_texto):
        super().__init__("pedido antigo")
        self.troca_o_texto = troca_o_texto


def _entender(post, linhas):
    achado = VOTO.match(next(iter(linhas)))
    if len(linhas) > 1:
        raise ValueError("dois votos diferentes")
    if not achado:
        raise ValueError("voto que não entendi")
    pedido, voto, marca, escrito = achado.groups()
    if voto == "Não":
        return None
    partes = em_partes(json.loads(escrito)) if escrito else []
    if voto == "Aprovar" and escrito:
        raise ValueError("Aprovar não leva texto, para trocar é Mudar")
    if voto == "Mudar" and not partes:
        raise ValueError("Mudar precisa do texto novo")
    if int(pedido or 1) != post.get("pedido", 1):
        raise PedidoAntigo(bool(partes) and partes != post["partes"])
    if bool(marca) != (post.get("origem") == PRIVADA):
        raise ValueError(f"a marca '{MARCA}' do voto não bate com a origem do rascunho")
    return partes or post["partes"]


def _sem_os_vencidos(post, linhas):
    lidos = {linha: VOTO.match(linha) for linha in linhas}
    pedidos = {linha: int(a[1] or 1) for linha, a in lidos.items() if a and a[2] != "Não"}
    corte = min(post.get("pedido", 1), max(pedidos.values(), default=1))
    return {linha for linha in linhas if pedidos.get(linha, corte) >= corte}


def _votar(post, linhas, pasta, agora):
    try:
        partes = _entender(post, _sem_os_vencidos(post, linhas))
    except PedidoAntigo as antigo:
        if antigo.troca_o_texto:
            _reprovar(post)
        return f"{post['id']}: esse voto é de um pedido antigo, o de agora se chama {nome_do_pedido(post)}"
    except ValueError as erro:
        _reprovar(post)
        return f"{post['id']}: não aprovado ({erro})"
    if partes is None:
        post["estado"] = "recusado"
        post.pop("toque", None)
        return ""
    return aprovar(post, partes, pasta, agora)


def _separar(votos):
    soltas, dados = [], {}
    for linha in filter(None, map(str.strip, votos.splitlines())):
        numeros = NUMERO.findall(_sem_o_texto(linha))
        if not numeros and PALAVRA_DE_VOTO.search(linha):
            soltas.append(linha)
        for numero in numeros:
            dados.setdefault(numero.lower(), set()).add(linha)
    return soltas, dados


def _sem_o_texto(linha):
    return re.split(r':\s*"', linha)[0]


def _anotar_na_duvida(post, linhas):
    lidos = [VOTO.match(linha) for linha in linhas]
    if all(achado and achado[2] == "Aprovar" for achado in lidos):
        return f"{post['id']} está {post['estado']}: o voto não mudou nada"
    if any(PALAVRA_NAO.search(_sem_o_texto(linha)) for linha in linhas):
        post["sim_retirado"] = "Não"
    post.setdefault("sim_retirado", "Mudar")
    return f"{post['id']} está {post['estado']}: anotei o voto; depois do retomar ele não sai sem um sim novo"


def _destino(estado, numero, linhas):
    post = next((p for p in estado["posts"] if p["id"] == numero), None)
    if not post:
        return None, f"não há post {numero} na fila: o voto não valeu"
    if post["estado"] in ("duvida", "enviando"):
        return None, _anotar_na_duvida(post, linhas)
    if post["estado"] not in VOTAVEIS:
        return None, f"{numero} está {post['estado']}: o voto não mudou nada"
    return post, ""


def _parar_tudo(soltas, pasta):
    if not any(PALAVRA_NAO.search(linha) for linha in soltas):
        return []
    (pasta / "PARAR").touch()
    return [f"há um 'não' sem número de post, por segurança parei tudo; para voltar, apague {pasta / 'PARAR'}"]


def aplicar_votos(estado, votos, pasta, agora):
    soltas, dados = _separar(votos)
    avisos = _parar_tudo(soltas, pasta) + [f"linha de voto sem número de post, não valeu: {linha[:60]}" for linha in soltas]
    for numero, linhas in dados.items():
        post, aviso = _destino(estado, numero, linhas)
        if post:
            aviso = _votar(post, linhas, pasta, agora)
        avisos.append(aviso)
    return [aviso for aviso in avisos if aviso]


def liberar_link(estado, numero, pasta):
    post = achar(estado, numero)
    if not any(map(texto.tem_link, post["partes"])):
        raise ValueError(f"{numero} não tem link")
    post["link_liberado"] = selo_do_post(post, post["partes"], pasta)


def desfazer(estado, numero):
    post = achar(estado, numero)
    recusado_sem_sair = post["estado"] == "recusado" and not post.get("enviados")
    if post["estado"] not in VOTAVEIS and not recusado_sem_sair:
        raise ValueError(f"{numero} está {post['estado']}: não dá para desfazer por aqui")
    post["estado"] = "recusado" if post.get("enviados") else "rascunho"
    post.pop("selo", None)
    post.pop("toque", None)
    _gastar_o_pedido(post)
    return post["estado"]


def largar(estado, post):
    if post["enviados"]:
        post.update(estado="parado", aviso="você tirou da agenda com a thread pela metade")
        post.pop("selo", None)
        post.pop("toque", None)
    else:
        desfazer(estado, post["id"])
        post.pop("aviso", None)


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
