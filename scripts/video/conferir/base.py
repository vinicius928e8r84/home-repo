import json
import subprocess
from pathlib import Path

import numpy as np

LIMITES = json.loads(Path(__file__).with_name("limites.json").read_text(encoding="utf-8"))
FF = ["nice", "-n", "19", "ffmpeg", "-hide_banner", "-loglevel", "error", "-nostdin", "-threads", "2"]
TAXA = 48000
HOP = 240
JANELA = 480
PASSO_S = HOP / TAXA
OK, FALHA, AVISO, SEM, EXPERIMENTAL = "ok", "falha", "aviso", "sem medida", "experimental"
ROTULOS = {OK: "passou", FALHA: "REPROVOU", AVISO: "aviso", SEM: "não medido", EXPERIMENTAL: "experimental: reprovaria"}


class ErroDeConferencia(Exception):
    pass


def mmss(t):
    return f"{int(t // 60):02d}:{t % 60:05.2f}"


class Relatorio:
    def __init__(self):
        self.itens = []

    def anotar(self, grupo, nome, achado):
        estado, texto, detalhes = achado
        self.itens.append({"grupo": grupo, "nome": nome, "estado": estado, "texto": texto, "detalhes": list(detalhes)})

    def trava(self, grupo, nome, problemas, texto_ok):
        self.achar(grupo, nome, (problemas, texto_ok), FALHA)

    def trava_experimental(self, grupo, nome, problemas, texto_ok):
        self.achar(grupo, nome, (problemas, texto_ok), EXPERIMENTAL)

    def achar(self, grupo, nome, resultado, estado_se_reprova):
        problemas, texto_ok = resultado
        if problemas:
            self.anotar(grupo, nome, (estado_se_reprova, f"{len(problemas)} problema(s)", problemas))
        else:
            self.anotar(grupo, nome, (OK, texto_ok, ()))

    def aviso(self, grupo, nome, achados, texto_ok):
        if achados:
            self.anotar(grupo, nome, (AVISO, f"{len(achados)} aviso(s)", achados))
        else:
            self.anotar(grupo, nome, (OK, texto_ok, ()))

    def sem_medida(self, grupo, nome, motivo):
        self.anotar(grupo, nome, (SEM, motivo, ()))

    def falhas(self):
        return [i for i in self.itens if i["estado"] == FALHA]

    def contagem(self):
        return {e: sum(1 for i in self.itens if i["estado"] == e) for e in (OK, FALHA, AVISO, SEM, EXPERIMENTAL)}


def rodar(comando, **extra):
    return subprocess.run(comando, check=False, **extra)


def sondar(caminho):
    cmd = ["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", str(caminho)]
    r = rodar(cmd, capture_output=True, text=True)
    if r.returncode:
        raise ErroDeConferencia(f"o ffprobe não abriu {caminho}: {r.stderr.strip()}")
    return json.loads(r.stdout)


def fluxo(sonda, tipo):
    return next((s for s in sonda["streams"] if s.get("codec_type") == tipo), None)


def atraso_do_som(sonda):
    faixa = fluxo(sonda, "audio")
    try:
        return float(faixa.get("start_time", 0.0)) if faixa else 0.0
    except (TypeError, ValueError):
        return 0.0


def com_atraso(x, atraso, taxa=TAXA):
    n = int(round(atraso * taxa))
    if n > 0:
        return np.concatenate([np.zeros((n,) + x.shape[1:], dtype=x.dtype), x])
    return x[-n:] if n < 0 else x


def decodificar_som(caminho, canais=2, atraso=0.0):
    cmd = FF + ["-i", str(caminho), "-map", "0:a:0", "-ac", str(canais), "-ar", str(TAXA), "-f", "f32le", "-"]
    r = rodar(cmd, capture_output=True)
    if r.returncode or not r.stdout:
        raise ErroDeConferencia(f"não consegui decodificar o som de {caminho}")
    return com_atraso(np.frombuffer(r.stdout, dtype="<f4").astype(np.float32).reshape(-1, canais), atraso)


def nivel_db(x):
    c = np.concatenate([[0.0], np.cumsum(x.astype(np.float64) ** 2)])
    i = np.arange(0, len(x) - JANELA, HOP)
    return 10 * np.log10((c[i + JANELA] - c[i]) / JANELA + 1e-12)


def limiar_de_fala(db):
    s = LIMITES["som"]
    return float(np.percentile(db, s["percentil_forte"])) - s["abaixo_do_forte_db"]


def indice(t):
    return int(round(t / PASSO_S))
