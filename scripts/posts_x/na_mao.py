from urllib.parse import quote, urlencode

from scripts.coletor import guarda
from scripts.posts_x import checks, fila, marcar, revisar, saiu, texto

COMPOR = "https://x.com/intent/post"


def _para_postar(pasta, numero, selo):
    post = revisar._achar(revisar.ler(pasta), numero)
    if post["estado"] != "aprovado":
        return "este post não está aprovado"
    marcar._conferir_tela(pasta, post["versoes"][-1], selo)
    revisar.conferir_que_nao_saiu(pasta, post)
    return ""


def _versao(pasta, numero):
    return revisar._achar(revisar.ler(pasta), numero)["versoes"][-1]


def _guardar(pasta, numero, ficha):
    with guarda.tranca(pasta):
        estado = fila.ler(pasta)
        fichas = estado.get("a_mao", {}) | {numero: ficha}
        estado["a_mao"] = {n: f for n, f in fichas.items() if f}
        if ficha:
            estado.get("conferencias", {}).pop(numero, None)
        fila.gravar(estado, pasta)


def abrir(pasta, pedido):
    numero, selo = pedido.get("id"), pedido.get("selo")
    if not selo or not pedido.get("aparelho"):
        raise revisar.Recusa("pedido ilegível")
    marcar._conferir_tela(pasta, _versao(pasta, numero), selo)
    ja_aberto = numero in marcar.abertos_a_mao(pasta)
    if not ja_aberto:
        impedido = marcar.impedimento_a_mao(fila.ler(pasta), numero)
        if impedido:
            raise revisar.Recusa(impedido)
        checks.barrar(pasta, numero, pedido.get("ciente") is True)
    if revisar._achar(revisar.ler(pasta), numero)["estado"] == "para revisar":
        revisar.agir(pasta, "aprovar", {"id": numero, "versao": pedido.get("versao")})
    marcar.abrir_a_mao(pasta, numero, str(pedido["aparelho"])[:80], lambda: _para_postar(pasta, numero, selo))
    partes = [{"texto": texto.composto(p["texto"]), "imagem": p["imagem"]} for p in marcar.partes_de(_versao(pasta, numero))]
    if not ja_aberto:
        _guardar(pasta, numero, {"partes": partes, "quando": marcar.agora_no_fuso(pasta).isoformat()})
    return {"abrir": endereco(partes[0]["texto"])}, f"x-posts: o dono ABRIU O X para postar à mão {numero}"


def endereco(frase):
    return f"{COMPOR}?{urlencode({'text': frase}, quote_via=quote)}"


def anotar(pasta, partes, peca):
    agora = marcar.agora_no_fuso(pasta)
    for parte in partes:
        if not saiu.anotado(pasta, agora, parte["texto"]):
            saiu.anotar_na_mao(pasta, agora.isoformat(timespec="seconds"), parte["texto"], peca)


def ficha(pasta, estado, numero):
    guardada = estado.get("a_mao", {}).get(numero)
    if guardada:
        return guardada
    partes = [{"texto": texto.composto(p["texto"]), "imagem": p["imagem"]} for p in marcar.partes_de(_versao(pasta, numero))]
    return {"partes": partes, "quando": (marcar.agora_no_fuso(pasta) - fila.VALIDADE).isoformat()}


def fechar(pasta, estado, numero):
    post = revisar._achar(revisar.ler(pasta), numero)
    aberta = ficha(pasta, estado, numero)
    anotar(pasta, aberta["partes"], post.get("peca"))
    estado["a_mao"] = estado.get("a_mao", {}) | {numero: aberta | {"postei": marcar.agora_no_fuso(pasta).isoformat()}}
    marcar.esquecer_a_mao(pasta, numero)


def postei(pasta, numero):
    with guarda.tranca(pasta):
        if numero not in marcar.abertos_a_mao(pasta):
            raise revisar.Recusa("este post não está aberto para postar à mão")
        estado = fila.ler(pasta)
        fechar(pasta, estado, numero)
        fila.gravar(estado, pasta)
    return {}, f"x-posts: o dono disse que POSTOU À MÃO {numero}"


def nao_postei(pasta, numero):
    marcar.soltar_a_mao(pasta, numero)
    if numero in fila.ler(pasta).get("a_mao", {}):
        _guardar(pasta, numero, None)
