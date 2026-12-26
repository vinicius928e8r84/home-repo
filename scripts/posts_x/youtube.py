import re
from datetime import timedelta

from scripts.coletor import guarda
from scripts.posts_x import fila, item, pacote
from scripts.posts_x.revisar import Recusa
from scripts.video.publicar import pacote as pacotes

ACOES = ("anotar", "recusar", "trazer")
LIBERADO = "LIGADO-teste-ab"
ESTADOS = {
    "rascunho": "decidir", "parado": "falhou", "aprovado": "marcado", "enviando": "robo", "confirmando": "robo",
    "duvida": "duvida", "publicado": "saiu", "recusado": "recusado",
}
ENCERRADOS = ("publicado", "recusado")
ENCERRADOS_NA_TELA = timedelta(days=14)
MAIOR_NOTA = 1000
MAIS_NOTAS = 30
BLOCO = re.compile(r"\n\s*\n")
CAPA = re.compile(r"capa-(\d)")


def _da_tela(post, agora):
    if fila.rede_de(post) != "youtube" or post["estado"] not in ESTADOS:
        return False
    return post["estado"] not in ENCERRADOS or agora - fila.momento(post["quando"]) < ENCERRADOS_NA_TELA


def _falas(legenda):
    achadas = []
    for bloco in BLOCO.split(legenda.replace("\r\n", "\n")):
        tempos = pacotes.falas(bloco)
        escrito = bloco.split("\n", 2)[2:]
        if tempos and escrito:
            achadas.append([tempos[0][0], " ".join(escrito[0].split())])
    return achadas


def _conteudo(post):
    vazio = {"curto": not post.get("pacote"), "duracao": 0, "falas": [], "capitulos": [], "pares": []}
    try:
        vazio["pares"] = [par["titulo"] for par in item.pares(post)]
        if post.get("pacote"):
            lido = pacotes.ler(post["pacote"])
            falas = _falas(lido.arquivo("legenda").read_text(encoding="utf-8"))
            vazio |= {"duracao": lido.dados["duracao_s"], "falas": falas, "capitulos": pacotes.capitulos(lido.descricao())}
    except pacote.ERROS:
        pass
    return vazio


def _estado(post):
    if post["estado"] in ("rascunho", "parado") and pacote.refazendo(post):
        return "mudando"
    return ESTADOS[post["estado"]]


def _cartao(estado, post, pasta, agora):
    cartao = pacote._cartao(estado, post, pasta, agora) | _conteudo(post)
    todos = list(range(len(cartao["pares"])))
    inicial = item.par_inicial(post)
    padrao = {"par": inicial, "teste": [inicial] if cartao["curto"] and todos else todos}
    link = post["links"][0] if post["estado"] == "publicado" and post.get("links") else ""
    return cartao | {
        "estado": _estado(post), "escolha": post.get("escolha") or padrao, "link": link,
        "notas": post.get("notas_do_dono", []) if _estado(post) == "mudando" else [], "no_canal": bool(post.get("midia")),
    }


def montar(pasta, agora=None):
    agora, estado = pacote._agora(pasta, agora), pacote._trocar_o_que_mudou(pasta)
    posts = sorted((p for p in estado["posts"] if _da_tela(p, agora)), key=lambda p: fila.momento(p["quando"]))
    return {
        "itens": [_cartao(estado, post, pasta, agora) for post in posts], "parado": (pasta / "PARAR").exists(),
        "lido": f"{agora:%H:%M}", "teste_liberado": (pasta / LIBERADO).exists(),
    }


def _capa(post, numero, pasta):
    capas = item.pares(post)
    if numero >= len(capas):
        return None
    nome = capas[numero]["miniatura"]
    return pacotes.ler(post["pacote"]).pasta / nome if post.get("pacote") else pasta / "anexos" / nome


def arquivo(pasta, numero, nome):
    post = next((p for p in fila.ler(pasta)["posts"] if p["id"] == numero and fila.rede_de(p) == "youtube"), None)
    capa = CAPA.fullmatch(nome)
    try:
        if post and capa:
            return _capa(post, int(capa[1]), pasta)
        if post and nome == "video":
            return pacotes.ler(post["pacote"]).arquivo("video") if post.get("pacote") else item.arquivo(post, pasta)
    except pacote.ERROS:
        pass
    return None


def recado(pasta, numeros, acao):
    if acao == "anotar":
        posts = [post for post in fila.ler(pasta)["posts"] if post["id"] in numeros]
        return "".join(f"\n- {nota['trecho']}\n  nota: {nota['texto']}" for post in posts for nota in post["notas_do_dono"])
    return _recado_do_sim(pasta, numeros) if acao == "aprovar" else ""


def _recado_do_sim(pasta, numeros):
    recados = []
    for post in fila.ler(pasta)["posts"]:
        escolha = post.get("escolha")
        if post["id"] not in numeros or not escolha:
            continue
        numero = escolha["par"] + 1
        if not post.get("pacote"):
            recados.append(f"short com a capa {numero}, falta pôr à mão no YouTube Studio")
        elif len(escolha["teste"]) > 1:
            recados.append(f"sobe o par {numero}; teste A/B pedido com os pares {', '.join(str(n + 1) for n in escolha['teste'])}, falta ligar no YouTube Studio")
    return "".join(f"; {recado}" for recado in recados)


def _notas(tocado):
    notas = tocado.get("notas")
    if not isinstance(notas, list) or not 0 < len(notas) <= MAIS_NOTAS:
        raise Recusa("pedido ilegível")
    limpas = [{campo: str(nota.get(campo, "")).strip()[:MAIOR_NOTA] for campo in ("alvo", "trecho", "texto")} for nota in notas if isinstance(nota, dict)]
    if len(limpas) != len(notas) or not all(nota["texto"] for nota in limpas):
        raise Recusa("falta escrever a nota")
    return limpas


def _conferir(post, tocado, pasta):
    if post["estado"] not in fila.VOTAVEIS:
        raise Recusa(f"este vídeo {pacote.FICOU[post['estado']]}")
    if pacote._visto(post, pacote._selo(post, pasta)) != tocado.get("visto"):
        raise Recusa("o vídeo mudou depois que a tela abriu. Veja o de agora")


def _anotar(post, tocado, pasta):
    notas = _notas(tocado)
    _conferir(post, tocado, pasta)
    if post["estado"] == "aprovado":
        fila._reprovar(post)
    post.update(notas_do_dono=notas, refazer=post["mostrado"])
    fila._gastar_o_pedido(post)


def _recusar(post, tocado, pasta):
    _conferir(post, tocado, pasta)
    fila._reprovar(post)
    post["estado"] = "recusado"
    fila._gastar_o_pedido(post)


def _trazer(post, _tocado, _pasta):
    if post["estado"] != "recusado" and not pacote.refazendo(post):
        raise Recusa("este vídeo não está recusado nem sendo refeito")
    post["estado"] = "rascunho"
    post.pop("refazer", None)
    post.pop("notas_do_dono", None)
    fila._gastar_o_pedido(post)


def agir(pasta, acao, tocados):
    if not isinstance(tocados, list) or len(tocados) != 1 or not isinstance(tocados[0], dict):
        raise Recusa("pedido ilegível")
    tocado = tocados[0]
    with guarda.tranca(pasta):
        estado = fila.ler(pasta)
        post = next((p for p in estado["posts"] if p["id"] == tocado.get("id") and fila.rede_de(p) == "youtube"), None)
        if not post:
            raise Recusa("este vídeo não está mais na fila")
        try:
            {"anotar": _anotar, "recusar": _recusar, "trazer": _trazer}[acao](post, tocado, pasta)
        except pacote.ERROS as erro:
            raise Recusa(f"não consegui conferir o conteúdo ({type(erro).__name__})") from erro
        fila.gravar(estado, pasta)
    return [post["id"]]
