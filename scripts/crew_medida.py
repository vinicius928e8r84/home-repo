import datetime
import json

TOKENS = (("entrada", "input"), ("saida", "output"), ("cache_lido", "cacheRead"), ("cache_escrito", "cacheWrite"))
DO_TURNO = ("user", "assistant", "toolResult")


def instante(texto):
    try:
        return datetime.datetime.fromisoformat(str(texto).replace("Z", "+00:00"))
    except ValueError:
        return None


def entradas_de(caminho):
    try:
        with open(caminho, encoding="utf-8", errors="replace") as f:
            linhas = f.read().splitlines()
    except OSError:
        return []
    achadas = []
    for linha in linhas:
        try:
            achadas.append(json.loads(linha))
        except ValueError:
            continue
    return [entrada for entrada in achadas if isinstance(entrada, dict)]


def papel_de(entrada):
    mensagem = entrada.get("message") if entrada.get("type") == "message" else None
    return mensagem.get("role") if isinstance(mensagem, dict) else None


def somar_tokens(medida, mensagem):
    uso = mensagem.get("usage") if isinstance(mensagem.get("usage"), dict) else {}
    for nome, campo in TOKENS:
        medida[nome] += int(uso.get(campo) or 0)


class Relogio:
    def __init__(self):
        self.comeco = self.ultimo = None
        self.segundos = 0.0

    def fechar(self):
        if self.comeco and self.ultimo:
            self.segundos += max(0.0, (self.ultimo - self.comeco).total_seconds())
        self.comeco = self.ultimo = None

    def ver(self, papel, quando):
        if papel == "user":
            self.fechar()
            self.comeco = quando
        self.ultimo = quando if self.comeco else None


def anotar(medida, relogio, entrada):
    quando, papel = instante(entrada.get("timestamp")), papel_de(entrada)
    if entrada.get("type") == "compaction":
        medida["compactacoes"].append(dict(em=entrada.get("timestamp"), tokensBefore=entrada.get("tokensBefore")))
    elif papel == "user":
        medida["turnos"] += 1
    elif papel == "assistant":
        somar_tokens(medida, entrada["message"])
    if quando and (papel in DO_TURNO or entrada.get("type") == "compaction"):
        relogio.ver(papel, quando)
        medida["inicio"] = medida["inicio"] or entrada["timestamp"]
        medida["fim"] = entrada["timestamp"]


def medir(caminhos):
    medida = dict(inicio=None, fim=None, minutos=0, turnos=0, compactacoes=[], **{nome: 0 for nome, _ in TOKENS})
    relogio = Relogio()
    for caminho in caminhos:
        for entrada in entradas_de(caminho):
            anotar(medida, relogio, entrada)
        relogio.fechar()
    medida["minutos"] = round(relogio.segundos / 60)
    return medida
