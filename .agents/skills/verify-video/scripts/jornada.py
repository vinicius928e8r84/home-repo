import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

from playwright.sync_api import Error as PlaywrightError

AQUI = Path(__file__).resolve().parent
REPO = AQUI.parents[3]
PYTHON = os.environ.get("VERIFY_VIDEO_PYTHON", os.path.expanduser("~/video-venv/bin/python"))
ESCOPO = ["systemd-run", "--user", "--scope", "-q", "-p", "MemoryMax=2G", "-p", "OOMPolicy=continue", "nice", "-n", "19"]
ARGS_DO_NAVEGADOR = ["--no-sandbox", "--autoplay-policy=no-user-gesture-required"]
VIVAS = (4388, 4396, 4398, 8446, 8449, 8091)


class Jornada:
    def __init__(self, nome, corrida):
        self.nome = nome
        self.corrida = corrida
        self.pasta = Path(corrida["raiz"]) / "evidencias" / nome
        self.pasta.mkdir(parents=True, exist_ok=True)
        self.falhas = 0
        self.passos = 0
        self.efeitos = {}
        self.puladas = []

    def linha(self, ok, texto):
        marca = "OK" if ok else "FALHOU"
        if not ok:
            self.falhas += 1
        self.escrever(f"{marca} [{self.nome}] {texto}")
        return ok

    def escrever(self, saida):
        sys.stdout.write(saida + "\n")
        sys.stdout.flush()
        with open(Path(self.corrida["raiz"]) / "evidencias" / "resultado.txt", "a", encoding="utf-8") as arquivo:
            arquivo.write(saida + "\n")

    def pulada(self, motivo):
        self.puladas.append(motivo)
        self.efeito("pulada", motivo)
        self.escrever(f"PULADA [{self.nome}] {motivo}")

    def nota(self, texto):
        self.escrever(f"NOTA [{self.nome}] {texto}")

    def exigir(self, condicao, texto, visto=None):
        return self.linha(bool(condicao), texto if condicao or visto is None else f"{texto} (viu: {visto})")

    def foto(self, pagina, nome):
        self.passos += 1
        base = self.pasta / f"{self.passos:02d}-{nome}"
        pagina.screenshot(path=str(base) + ".png")
        try:
            Path(str(base) + ".aria.yml").write_text(pagina.locator("body").aria_snapshot(), encoding="utf-8")
        except PlaywrightError as erro:
            Path(str(base) + ".aria.yml").write_text(f"sem arvore de acessibilidade: {erro}", encoding="utf-8")

    def efeito(self, chave, valor):
        self.efeitos[chave] = valor
        (self.pasta / "efeitos.json").write_text(json.dumps(self.efeitos, indent=2, ensure_ascii=False, default=str), encoding="utf-8")

    def comando(self, nome, argv, **opcoes):
        cwd, env, esperado, pesado, timeout = (opcoes.pop(k, v) for k, v in (("cwd", None), ("env", None), ("esperado", 0), ("pesado", False), ("timeout", 900)))
        completo = [*ESCOPO, *argv] if pesado else list(argv)
        feito = subprocess.run(completo, cwd=cwd or self.corrida["codigo"], env={**os.environ, "PYTHONPATH": self.corrida["codigo"], **(env or {})}, capture_output=True, text=True, timeout=timeout, check=False)
        (self.pasta / f"{nome}.txt").write_text(f"$ {' '.join(map(str, argv))}\nexit {feito.returncode}\n--- stdout\n{feito.stdout}\n--- stderr\n{feito.stderr}", encoding="utf-8")
        certo = feito.returncode == esperado if isinstance(esperado, int) else feito.returncode in esperado
        self.linha(certo, f"{nome}: saiu com {feito.returncode} (esperado {esperado})")
        return feito

    def resultado(self):
        return self.falhas


def ambiente_da_corrida(corrida):
    raiz = Path(corrida["raiz"])
    return {
        "LAVISH_AXI_PORT": str(corrida["portas"]["lavish"]),
        "LAVISH_AXI_STATE_DIR": str(raiz / "lavish-estado"),
        "LAVISH_AXI_NO_OPEN": "1",
        "LAVISH_AXI_IDLE_TIMEOUT_MS": "off",
        "LAVISH_AXI_DISCONNECT_GRACE_MS": "off",
        "LAVISH_AXI_TELEMETRY": "0",
        "VIDEO_DADOS": str(raiz / "video-dados"),
    }


def pasta_limpa(corrida, nome):
    pasta = Path(corrida["raiz"]) / "trabalho" / nome
    shutil.rmtree(pasta, ignore_errors=True)
    pasta.mkdir(parents=True)
    return pasta


def navegador(playwright):
    return playwright.chromium.launch(args=ARGS_DO_NAVEGADOR)


def recusar_porta_viva(porta):
    if int(porta) in VIVAS:
        sys.stderr.write(f"recusado: a porta {porta} é de uma instância do dono\n")
        raise SystemExit(2)
