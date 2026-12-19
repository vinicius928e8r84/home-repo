import argparse
import json
import os
import shutil
import signal
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import jornada
from jornada import PYTHON, REPO, VIVAS
from playwright.sync_api import Error as PlaywrightError

RAIZ = Path(os.environ.get("VERIFY_VIDEO_RAIZ", "/tmp/verify-video"))
MAPAS_PRONTOS = Path(os.environ.get("VERIFY_VIDEO_MAPAS", "/tmp/protos-web/mapas-todas/tldraw"))
JORNADAS = ("revisar", "voto", "kit", "mapa", "treino", "cli")


def porta_livre():
    while True:
        with socket.socket() as soquete:
            soquete.bind(("127.0.0.1", 0))
            porta = soquete.getsockname()[1]
        if porta not in VIVAS:
            return porta


def raiz_da(corrida):
    return RAIZ / corrida


def ler(corrida):
    arquivo = raiz_da(corrida) / "corrida.json"
    if not arquivo.is_file():
        sys.exit(f"a corrida {corrida} não existe: rode subir {corrida}")
    return json.loads(arquivo.read_text(encoding="utf-8"))


def gravar(dados):
    (Path(dados["raiz"]) / "corrida.json").write_text(json.dumps(dados, indent=2), encoding="utf-8")


def tem_treino(codigo):
    return (Path(codigo) / "scripts" / "video" / "prototipo_treino3" / "servidor.py").is_file()


def esperar_http(porta, segundos=20):
    fim = time.time() + segundos
    while time.time() < fim:
        try:
            urllib.request.urlopen(f"http://127.0.0.1:{porta}/", timeout=2).close()
            return True
        except OSError:
            time.sleep(0.3)
    return False


def servir(pasta, porta, log):
    return subprocess.Popen([sys.executable, "-m", "http.server", str(porta), "--bind", "127.0.0.1", "--directory", str(pasta)], stdout=open(log, "w"), stderr=subprocess.STDOUT, start_new_session=True)


def montar_kit(raiz, codigo):
    saida = raiz / "kit"
    feito = subprocess.run([*jornada.ESCOPO, PYTHON, "-m", "scripts.video.prototipo_kit.montar", "--saida", str(saida)], cwd=codigo, capture_output=True, text=True, check=False)
    (raiz / "montar-kit.txt").write_text(feito.stdout + feito.stderr, encoding="utf-8")
    return saida if feito.returncode == 0 else None


def montar_treino(raiz, codigo):
    saida = raiz / "treino"
    comando = [*jornada.ESCOPO, PYTHON, "-m", "scripts.video.prototipo_treino3.montar", "--saida", str(saida), "--sem-rede"]
    feito = subprocess.run(comando, cwd=codigo, capture_output=True, text=True, check=False)
    (raiz / "montar-treino.txt").write_text(feito.stdout + feito.stderr, encoding="utf-8")
    return saida if feito.returncode == 0 else None


def subir(corrida, codigo, treino_codigo=None):
    raiz = raiz_da(corrida)
    if raiz.exists():
        sys.exit(f"a corrida {corrida} já existe em {raiz}: use outro nome")
    (raiz / "evidencias").mkdir(parents=True)
    (raiz / "video-dados" / "retro-respostas").mkdir(parents=True)
    (raiz / "lavish-estado").mkdir()
    dados = {"corrida": corrida, "raiz": str(raiz), "codigo": str(codigo), "treino_codigo": str(treino_codigo) if treino_codigo else None, "portas": {"lavish": porta_livre()}, "pids": {}}
    kit = montar_kit(raiz, codigo)
    if kit is None:
        gravar(dados)
        sys.exit(f"o montar do kit falhou: veja {raiz / 'montar-kit.txt'}")
    dados["portas"]["kit"] = porta_livre()
    dados["pids"]["kit"] = servir(kit, dados["portas"]["kit"], raiz / "servidor-kit.log").pid
    if MAPAS_PRONTOS.is_dir():
        shutil.copytree(MAPAS_PRONTOS, raiz / "mapa")
        dados["portas"]["mapa"] = porta_livre()
        dados["pids"]["mapa"] = servir(raiz / "mapa", dados["portas"]["mapa"], raiz / "servidor-mapa.log").pid
    if treino_codigo and tem_treino(treino_codigo):
        treino = montar_treino(raiz, treino_codigo)
        if treino:
            dados["portas"]["treino"] = porta_livre()
            dados["pids"]["treino"] = servir(treino, dados["portas"]["treino"], raiz / "servidor-treino.log").pid
    gravar(dados)
    for nome in ("kit", "mapa", "treino"):
        if nome in dados["portas"] and not esperar_http(dados["portas"][nome]):
            sys.exit(f"o servidor {nome} não respondeu: veja {raiz}/servidor-{nome}.log")
    print(f"pronto: corrida {corrida} em {raiz}")
    print(json.dumps(dados["portas"]))
    return 0


def vivo(pid):
    try:
        os.waitpid(pid, os.WNOHANG)
    except ChildProcessError:
        pass
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def doctor(corrida=None):
    achados = []

    def checar(ok, texto, conserto):
        print(("OK     " if ok else "FALHOU ") + texto + ("" if ok else f" -> {conserto}"))
        if not ok:
            achados.append(texto)

    checar(Path(PYTHON).is_file(), f"venv do vídeo em {PYTHON}", "crie o venv ou ponha VERIFY_VIDEO_PYTHON")
    checar(subprocess.run([PYTHON, "-c", "import playwright, numpy"], capture_output=True, check=False).returncode == 0, "playwright e numpy no venv", "pip install playwright numpy no venv do vídeo")
    checar(any(Path.home().glob(".cache/ms-playwright/chromium*")), "Chromium do Playwright", "python -m playwright install chromium")
    checar(bool(shutil.which("ffmpeg")), "ffmpeg", "instale o ffmpeg")
    checar(bool(shutil.which("npx")), "npx (para o lavish-axi)", "instale o Node")
    checar(bool(shutil.which("systemd-run")), "systemd-run (escopo de 2 GB)", "rode num host com systemd de usuário")
    checar(MAPAS_PRONTOS.is_dir(), f"página do tldraw pronta em {MAPAS_PRONTOS}", "ponha VERIFY_VIDEO_MAPAS na pasta com index.html, app.js e mapa.json")
    if corrida:
        dados = ler(corrida)
        for nome, pid in dados["pids"].items():
            checar(vivo(pid), f"servidor {nome} vivo (pid {pid})", f"rode limpar {corrida} e suba outra corrida")
        for nome, porta in dados["portas"].items():
            checar(int(porta) not in VIVAS, f"porta {nome}={porta} não é de instância do dono", "suba outra corrida")
            if nome != "lavish":
                checar(esperar_http(porta, 3), f"porta {nome}={porta} responde", f"rode limpar {corrida} e suba outra corrida")
    print("doctor: vale dirigir" if not achados else f"doctor: {len(achados)} falha(s)")
    return 1 if achados else 0


def veredito(falhas, puladas, permitidas):
    sem_licenca = [(nome, motivo) for nome, motivo in puladas if nome not in permitidas]
    if falhas:
        return f"RESULTADO: FALHOU ({falhas})", 1
    if sem_licenca:
        return "RESULTADO: " + "; ".join(f"PARCIAL: {nome} pulada ({motivo})" for nome, motivo in sem_licenca), 1
    return "RESULTADO: tudo certo", 0


def dirigir(corrida, nomes, permitidas=()):
    dados = ler(corrida)
    import jornadas_cli
    import jornadas_lavish
    import jornadas_paginas

    todas = {"revisar": jornadas_lavish.revisar, "voto": jornadas_lavish.voto, "kit": jornadas_paginas.kit, "mapa": jornadas_paginas.mapa, "treino": jornadas_paginas.treino, "cli": jornadas_cli.cli}
    falhas, puladas = 0, []
    for nome in nomes or JORNADAS:
        if nome not in todas:
            sys.exit(f"jornada desconhecida: {nome}; as que existem: {', '.join(JORNADAS)}")
        j = jornada.Jornada(nome, dados)
        try:
            todas[nome](j, dados)
        except (AssertionError, PlaywrightError, OSError, subprocess.SubprocessError, KeyError, ValueError) as erro:
            j.linha(False, f"a jornada parou: {type(erro).__name__}: {erro}")
        falhas += j.resultado()
        puladas += [(nome, motivo) for motivo in j.puladas]
    texto, saiu = veredito(falhas, puladas, permitidas)
    print(texto)
    with open(Path(dados["raiz"]) / "evidencias" / "resultado.txt", "a", encoding="utf-8") as arquivo:
        arquivo.write(texto + "\n")
    return saiu


def parar_lavish(dados):
    ambiente = {**os.environ, **jornada.ambiente_da_corrida(dados)}
    subprocess.run(["npx", "-y", "lavish-axi", "stop"], env=ambiente, capture_output=True, timeout=90, check=False)


def limpar(corrida):
    dados = ler(corrida)
    raiz = Path(dados["raiz"])
    porta = dados["portas"]["lavish"]
    if int(porta) not in VIVAS:
        parar_lavish(dados)
    for pid in dados["pids"].values():
        try:
            os.killpg(os.getpgid(pid), signal.SIGTERM)
        except OSError:
            pass
    time.sleep(0.5)
    sobrou = [nome for nome, pid in dados["pids"].items() if vivo(pid)]
    for pasta in ("kit", "mapa", "treino", "video-dados", "lavish-estado", "trabalho"):
        shutil.rmtree(raiz / pasta, ignore_errors=True)
    arquivos = sum(1 for p in (raiz / "evidencias").rglob("*") if p.is_file())
    print(f"limpar: evidências mantidas em {raiz / 'evidencias'} ({arquivos} arquivos)")
    if sobrou:
        print(f"FALHOU: ainda vivos: {', '.join(sobrou)}")
        return 1
    return 0


def provar(corrida, codigo, treino_codigo, escolha):
    nomes, permitidas = escolha
    codigo_de_saida = 0
    try:
        subir(corrida, codigo, treino_codigo)
        codigo_de_saida = doctor(corrida) or dirigir(corrida, nomes, permitidas)
    finally:
        if (raiz_da(corrida) / "corrida.json").is_file():
            codigo_de_saida = limpar(corrida) or codigo_de_saida
    return codigo_de_saida


def main(argv):
    p = argparse.ArgumentParser(prog="verificar.py")
    sub = p.add_subparsers(dest="comando", required=True)
    for nome in ("subir", "provar"):
        s = sub.add_parser(nome)
        s.add_argument("corrida")
        s.add_argument("--codigo", default=str(REPO), help="o checkout a verificar (padrão: este)")
        s.add_argument("--treino-codigo", help="checkout que tem prototipo_treino3 (hoje só a branch pi/treino3)")
        if nome == "provar":
            s.add_argument("jornadas", nargs="*")
            s.add_argument("--permitir-pulada", action="append", default=[], metavar="JORNADA", help="aceita que esta jornada fique pulada sem estragar o resultado")
    d = sub.add_parser("doctor")
    d.add_argument("corrida", nargs="?")
    r = sub.add_parser("dirigir")
    r.add_argument("corrida")
    r.add_argument("jornadas", nargs="*")
    r.add_argument("--permitir-pulada", action="append", default=[], metavar="JORNADA")
    sub.add_parser("limpar").add_argument("corrida")
    sub.add_parser("jornadas")
    a = p.parse_args(argv)
    if a.comando == "subir":
        return subir(a.corrida, Path(a.codigo), a.treino_codigo)
    if a.comando == "provar":
        return provar(a.corrida, Path(a.codigo), a.treino_codigo, (a.jornadas, a.permitir_pulada))
    if a.comando == "doctor":
        return doctor(a.corrida)
    if a.comando == "dirigir":
        return dirigir(a.corrida, a.jornadas, a.permitir_pulada)
    if a.comando == "limpar":
        return limpar(a.corrida)
    print("\n".join(JORNADAS))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
