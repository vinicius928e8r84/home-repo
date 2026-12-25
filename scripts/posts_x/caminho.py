def link(numero):
    return f"https://x.com/i/web/status/{numero}"


def eh_video(dados):
    return dados[4:8] == b"ftyp"


class NaoPublicou(RuntimeError):
    pass


class Duvida(RuntimeError):
    pass
