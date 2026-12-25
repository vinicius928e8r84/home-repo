from datetime import date, timedelta

AVISAR_ANTES = timedelta(days=10)


def perto_de_vencer(dados, agora):
    vence = dados.get("vence_em")
    if vence and date.fromisoformat(vence) - agora.date() <= AVISAR_ANTES:
        return f"o acesso vence em {vence}"
    return ""


def link(numero):
    return f"https://x.com/i/web/status/{numero}"


def eh_video(dados):
    return dados[4:8] == b"ftyp"


class NaoPublicou(RuntimeError):
    pass


class Duvida(RuntimeError):
    pass
