import fcntl
import json
import os
import subprocess
import sys
import time
from pathlib import Path

from scripts import agy_contas

MEMORIA_GIB = float(os.environ.get("DEPOIS_MEMORIA_GIB", "5"))
ESPERA_MAXIMA = float(os.environ.get("DEPOIS_ESPERA_S", str(3 * 3600)))
PEDIDO_NEON = """Você é o revisor por IA (Neon) do vídeo {video}. Siga a seção "Por IA" de {repo}/docs/video/processo.md e o guia {repo}/docs/video/estilo.md.
Veja e ouça o vídeo inteiro e escreva, em {pasta}/neon/notas.json, no máximo 20 notas, as mais graves, cada uma com t, o_que, conserto, gravidade e tipo.
Escreva um resumo em {pasta}/neon/report.md. Não altere nenhum outro arquivo."""


def pasta_do_depois(P):
    return P.trab / "depois"


def travar(pasta):
    arquivo = open(pasta / "trava", "w")
    try:
        fcntl.flock(arquivo, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        arquivo.close()
        return None
    return arquivo


def iniciar(comando, **opcoes):
    try:
        return subprocess.Popen(comando, **opcoes)
    except OSError as erro:
        print(f"não consegui iniciar {comando[0]}: {erro}", file=sys.stderr)
        return None


def marca_do(video):
    estado = os.stat(video)
    return f"{estado.st_mtime_ns}:{estado.st_size}"


def ler_pedido(pasta):
    try:
        return json.loads((Path(pasta) / "pedido.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def disparar(P, repo_principal=None):
    repo = Path(repo_principal or os.environ.get("HOME_REPO_PRINCIPAL") or Path.home() / "home-repo")
    pasta = pasta_do_depois(P)
    (pasta / "neon").mkdir(parents=True, exist_ok=True)
    pedido = dict(video=str(P.saida), parte=str(P.arq), raiz=str(P.raiz), pasta=str(pasta), repo=str(repo), marca=marca_do(P.saida))
    (pasta / "pedido.json").write_text(json.dumps(pedido), encoding="utf-8")
    (pasta / "PRONTO").unlink(missing_ok=True)
    trava = travar(pasta)
    if trava is None:
        return pasta
    trava.close()
    with open(pasta / "runner.log", "ab") as log:
        subprocess.Popen([sys.executable, "-m", "scripts.video.montar.depois", str(pasta / "pedido.json")], cwd=repo, stdout=log, stderr=log, start_new_session=True)
    return pasta


def memoria_livre_gib():
    with open("/proc/meminfo", encoding="utf-8") as arquivo:
        for linha in arquivo:
            if linha.startswith("MemAvailable:"):
                return int(linha.split()[1]) / 1024 / 1024
    return 0.0


def esperar_memoria():
    limite = time.monotonic() + ESPERA_MAXIMA
    while memoria_livre_gib() < MEMORIA_GIB:
        if time.monotonic() > limite:
            return False
        time.sleep(30)
    return True


def avisar_o_chief(mensagem):
    crew = Path(os.environ.get("DEPOIS_CREW") or Path.home() / "home-repo" / "scripts" / "crew.py")
    subprocess.run([sys.executable, str(crew), "tell", "chief", mensagem], check=False, timeout=60)


def comando_conferir(p):
    return [sys.executable, "-m", "scripts.video", "conferir", p["video"], "--parte", p["parte"], "--raiz", p["raiz"],
            "--relatorio", p["pasta"] + "/conferir.md", "--saida", p["pasta"] + "/conferir.json"]


def comando_neon(p, casa=None):
    if os.environ.get("DEPOIS_NEON"):
        return [os.environ["DEPOIS_NEON"], p["pasta"] + "/neon"]
    pedido = PEDIDO_NEON.format(**p)
    binario = Path(casa if casa in agy_contas.CONTAS else agy_contas.CONTAS[0], "bin", "agy")
    return [str(binario), "-p", pedido, "--model", "gemini-4-neon-medium", "--dangerously-skip-permissions", "--add-dir", os.path.expanduser("~/video-dados"),
            "--add-dir", p["repo"], "--add-dir", p["pasta"], "--output-format", "stream-json"]


def rodar(p):
    pasta = Path(p["pasta"])
    trava = travar(pasta)
    if trava is None:
        return 2
    while True:
        saiu = passo(p)
        trava.close()
        novo = ler_pedido(pasta)
        if saiu or not novo or novo.get("marca") == p.get("marca"):
            break
        trava = travar(pasta)
        if trava is None:
            return saiu
        p = novo
    if not saiu:
        (pasta / "PRONTO").touch()
    return saiu


def rodar_neon(p):
    pasta = Path(p["pasta"]) / "neon"

    def tentar(casa, log):
        env = agy_contas.ambiente(casa) if casa else os.environ
        processo = iniciar(comando_neon(p, casa), stdout=log, stderr=subprocess.STDOUT, env=env)
        return processo.wait() if processo else 127

    if os.environ.get("DEPOIS_NEON"):
        with (pasta / "rodada.jsonl").open("wb") as log:
            return tentar(None, log)
    try:
        return agy_contas.neon(pasta, tentar, os.environ.get("DEPOIS_HOME_NEON"), ("notas.json", "report.md"))
    except agy_contas.SemCota as erro:
        avisar_o_chief(str(erro))
        return 3


def passo(p):
    pasta = Path(p["pasta"])
    avisar_o_chief(f"render pronto ({Path(p['video']).name}): conferir e Neon esperam memória livre e rodam em seguida; resultados em {pasta}")
    if not esperar_memoria():
        avisar_o_chief(f"conferir e Neon de {Path(p['video']).name} não rodaram: a memória livre não chegou a {MEMORIA_GIB} GiB")
        return 1
    from scripts.video import transcricao_pc
    env_conferir = transcricao_pc.ambiente_padrao(os.environ)
    with open(pasta / "conferir.log", "wb") as log_c:
        avisar_o_chief(f"conferir e Neon de {Path(p['video']).name} rodando; resultados em {pasta}")
        conferir = iniciar(comando_conferir(p), stdout=log_c, stderr=subprocess.STDOUT, env=env_conferir)
        rc_neon = rodar_neon(p)
        rc_conferir = conferir.wait() if conferir else 127
    (pasta / "resultado.json").write_text(json.dumps({"conferir": rc_conferir, "neon": rc_neon, "video": p["video"], "marca": p.get("marca")}), encoding="utf-8")
    avisar_o_chief(f"conferir e Neon de {Path(p['video']).name} prontos (conferir saiu {rc_conferir}, Neon saiu {rc_neon}); resultados em {pasta}")
    return 0


if __name__ == "__main__":
    sys.exit(rodar(json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))))
