from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

FORTALEZA = ZoneInfo("America/Fortaleza")
LIMITE_SEM_RODAR = timedelta(hours=26)
CORES = ("verde", "amarelo", "vermelho")


class Sinais:
    def __init__(self):
        self.cor, self.frase, self.problema = "verde", "Tudo certo.", False

    def _marcar(self, cor, frase, problema):
        peso = (CORES.index(cor), problema)
        if peso > (CORES.index(self.cor), self.problema):
            self.cor, self.frase, self.problema = cor, frase, problema

    def vermelho(self, frase):
        self._marcar("vermelho", frase, True)

    def amarelo(self, frase, problema=True):
        self._marcar("amarelo", frase, problema)

    def item(self, **campos):
        return {
            **campos,
            "cor": self.cor,
            "frase": self.frase,
            "problema": self.problema,
        }


def ler_texto(caminho):
    try:
        return caminho.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


def mudou_em(caminho):
    try:
        return datetime.fromtimestamp(caminho.stat().st_mtime, UTC)
    except OSError:
        return None


def quando(momento, agora):
    if momento is None:
        return "sem registro"
    local = momento.astimezone(FORTALEZA)
    dias = (local.date() - agora.astimezone(FORTALEZA).date()).days
    dia = {0: "hoje", -1: "ontem", 1: "amanhã"}.get(dias, f"{local:%d/%m}")
    return f"{dia} às {local:%H:%M}"


def entraram(item, antes, agora, na_rodada=None):
    chave, total = item
    hoje = str(agora.astimezone(FORTALEZA).date())
    anteriores = sorted(dia for dia in antes if dia < hoje and chave in antes[dia])
    if anteriores:
        return f"{max(total - antes[anteriores[-1]][chave], 0)} hoje"
    if na_rodada is not None:
        return f"{na_rodada} na última rodada"
    return "começa a contar amanhã"
