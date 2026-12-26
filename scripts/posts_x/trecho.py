import re

TRECHO = re.compile(r"bytes=(\d*)-(\d*)")
PEDACO = 1 << 20


def trecho(pedido, tamanho):
    achado = TRECHO.fullmatch(pedido or "")
    if not achado or achado.groups() == ("", ""):
        return None
    inicio, fim = achado.groups()
    if not inicio:
        return max(0, tamanho - int(fim)), tamanho - 1
    return int(inicio), min(int(fim or tamanho - 1), tamanho - 1)


def _mandar(pedido, arquivo, inicio, fim):
    with open(arquivo, "rb") as aberto:
        aberto.seek(inicio)
        while inicio < fim:
            pedaco = aberto.read(min(PEDACO, fim - inicio))
            if not pedaco:
                return
            pedido.wfile.write(pedaco)
            inicio += len(pedaco)


def entregar(pedido, arquivo, tipo):
    tamanho = arquivo.stat().st_size
    parte = trecho(pedido.headers.get("Range"), tamanho)
    inicio, fim = parte or (0, tamanho - 1)
    if inicio > fim:
        pedido.send_response(416)
        pedido.send_header("Content-Range", f"bytes */{tamanho}")
        pedido.send_header("Content-Length", "0")
        return pedido.end_headers()
    pedido.send_response(206 if parte else 200)
    if parte:
        pedido.send_header("Content-Range", f"bytes {inicio}-{fim}/{tamanho}")
    for cabecalho, valor in (("Content-Type", tipo), ("Accept-Ranges", "bytes")):
        pedido.send_header(cabecalho, valor)
    pedido.send_header("Content-Length", str(fim - inicio + 1))
    pedido.send_header("Cache-Control", "no-store")
    pedido.end_headers()
    return _mandar(pedido, arquivo, inicio, fim + 1)
