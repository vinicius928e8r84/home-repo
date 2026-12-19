import time

from scripts.video.montar.base import dizer


def duracao_curta(segundos):
    segundos = int(round(segundos))
    return f"{segundos // 3600}h{segundos % 3600 // 60:02d}" if segundos >= 3600 else f"{segundos // 60}min{segundos % 60:02d}s"


def estimativa(feitos, total, decorrido):
    if feitos <= 0 or total <= 0:
        return None
    return decorrido / feitos * (total - feitos)


def linha(rotulo, feitos, total, decorrido):
    falta = estimativa(feitos, total, decorrido)
    sobra = "sem estimativa ainda" if falta is None else f"faltam cerca de {duracao_curta(falta)}"
    return f"{rotulo}: {feitos} de {total} ({feitos * 100 // max(total, 1)}%), {duracao_curta(decorrido)} decorridos, {sobra}"


class Andamento:
    def __init__(self, P, rotulo, total, relogio=time.monotonic):
        self.arq, self.rotulo, self.total, self.relogio = P.trab / "andamento.txt", rotulo, total, relogio
        self.inicio, self.feitos = relogio(), 0

    def um(self):
        self.feitos += 1
        texto = linha(self.rotulo, self.feitos, self.total, self.relogio() - self.inicio)
        dizer(texto, flush=True)
        self.arq.parent.mkdir(parents=True, exist_ok=True)
        self.arq.write_text(texto + "\n", encoding="utf-8")
