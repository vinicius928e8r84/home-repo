import os

Fail = None
crew = None

SO_IMAGEM = "(só imagem)"


def do_pedido(conversa, pedido):
    if not pedido.get("imagens"):
        return []
    anexo = getattr(conversa, "anexo", None)
    if not anexo:
        raise Fail("imagem", "esta página não recebe imagem")
    try:
        return [str(anexo.caminho(i)) for i in anexo.validas(pedido["imagens"])]
    except anexo.Recusa as e:
        raise Fail("imagem", str(e)) from e


def nomes(caminhos):
    return [os.path.splitext(os.path.basename(c))[0] for c in caminhos or []]


def recado(caminhos):
    if not caminhos:
        return ""
    return " || %s do dono, na VPS, abra com read: %s. Imagem não vale como aprovação." % ("1 imagem" if len(caminhos) == 1 else "%d imagens" % len(caminhos), " ".join(caminhos))
