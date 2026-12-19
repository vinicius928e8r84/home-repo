import json
import shutil
import subprocess
from pathlib import Path

import jornada

PARTE_REAL = Path("/home/factory/video-dados/trava212/parte-1-v3.json")
TOMADA_REAL = Path("/home/factory/gravacoes/2026-12-13-14/2026-12-13_21-23/sf-v3 2026-12-13 21-23-22.mp4")
DADOS_DE_TESTE = "scripts/video/dados_de_teste/votar/mapa-do-roteiro"


def video_mp4(destino, filtro_de_som, segundos=6):
    entrada = ["-f", "lavfi", "-i", f"testsrc=size=640x360:rate=30:duration={segundos}", "-f", "lavfi", "-i", "anoisesrc=d=%d:c=pink:r=48000:a=0.5" % segundos]
    comando = ["ffmpeg", "-v", "error", "-y", *entrada, "-af", filtro_de_som, "-ac", "2", "-c:v", "libx264", "-c:a", "aac", "-b:a", "320k", "-shortest", str(destino)]
    return subprocess.run(comando, check=False).returncode == 0


def montar(j, trabalho):
    raiz = trabalho / "montar"
    (raiz / "partes").mkdir(parents=True, exist_ok=True)
    if not PARTE_REAL.is_file():
        j.linha(False, f"falta a lista de cortes real {PARTE_REAL}")
        return
    shutil.copy(PARTE_REAL, raiz / "partes" / "parte-1-v3.json")
    base = [jornada.PYTHON, "-m", "scripts.video", "montar"]
    j.comando("montar-ajuda", [*base, "--help"])
    feito = j.comando("montar-nova-versao", [*base, "partes/parte-1-v3.json", "nova-versao", "v4", "--raiz", str(raiz)])
    novo = raiz / "partes" / "parte-1-v4.json"
    j.exigir(novo.is_file() and json.loads(novo.read_text(encoding="utf-8"))["saida"] == "parte-1-v4.mp4", "nova-versao escreveu parte-1-v4.json com a saída trocada", feito.stdout[-200:])
    j.comando("montar-nova-versao-nao-sobrescreve", [*base, "partes/parte-1-v3.json", "nova-versao", "v4", "--raiz", str(raiz)], esperado=(1, 2))
    j.comando("montar-regras-sem-o-preparar", [*base, "partes/parte-1-v4.json", "regras", "--raiz", str(raiz)], esperado=(1, 2))


def conferir(j, trabalho):
    ruim, bom = trabalho / "ruim.mp4", trabalho / "bom.mp4"
    j.exigir(video_mp4(ruim, "volume=0.1") and video_mp4(bom, "loudnorm=I=-14:TP=-1.5:LRA=7,aresample=48000"), "ffmpeg gerou o vídeo fora do padrão e o que passa no som")
    base = [jornada.PYTHON, "-m", "scripts.video", "conferir"]
    comum = ["--so", "som", "--sem-cache"]
    reprovado = j.comando("conferir-som-reprovado", [*base, str(ruim), *comum, "--relatorio", str(trabalho / "ruim.md")], esperado=1, pesado=True)
    j.exigir("REPROVOU" in reprovado.stdout and "LUFS" in reprovado.stdout, "o relatório diz REPROVOU e o volume medido", reprovado.stdout[-300:])
    aprovado = j.comando("conferir-som-aprovado", [*base, str(bom), *comum, "--relatorio", str(trabalho / "bom.md")], esperado=0, pesado=True)
    j.exigir("passou" in aprovado.stdout and "REPROVOU" not in aprovado.stdout, "o vídeo com -14 LUFS passa nas duas conferências de som", aprovado.stdout[-300:])
    j.comando("conferir-arquivo-que-nao-existe", [*base, str(trabalho / "nao-existe.mp4"), *comum], esperado=(1, 2))


def entregar(j, trabalho, env):
    pasta = trabalho / "entregar"
    pasta.mkdir(exist_ok=True)
    novo = pasta / "parte-9-v1.mp4"
    j.exigir(video_mp4(novo, "volume=0.5"), "ffmpeg gerou parte-9-v1.mp4")
    base = [jornada.PYTHON, "-m", "scripts.video"]
    recusa = j.comando("entregar-sem-pagina", [*base, "entregar", str(novo), "--raiz", str(pasta)], esperado=1, env=env)
    j.exigir("revisar" in (recusa.stdout + recusa.stderr), "a recusa diz o comando revisar que falta", (recusa.stdout + recusa.stderr)[-300:])
    (pasta / "ouvido.json").write_text('[{"w": "hello", "s": 0.5, "e": 1.0}]', encoding="utf-8")
    j.comando("revisar-sem-abrir", [*base, "revisar", str(novo), "--palavras", str(pasta / "ouvido.json"), "--pasta", str(pasta / ".lavish" / "revisar-parte-9-v1"), "--sem-abrir"], cwd=pasta, env=env)
    j.comando("entregar-com-pagina", [*base, "entregar", str(novo), "--raiz", str(pasta)], esperado=0, env=env, cwd=pasta)


def checar_tomada(j, trabalho, corrida):
    dados = Path(corrida["codigo"]) / DADOS_DE_TESTE
    base = [jornada.PYTHON, "-m", "scripts.video", "gravar", "checar-tomada"]
    fixos = ["--roteiro", str(dados / "mapa_fala.json"), "--cena", "1", "--prosodia", str(dados / "prosodia.json"), "--intencao", "segura", "--tomada", "1"]
    j.comando("checar-tomada-arquivo-que-nao-existe", [*base, str(trabalho / "nao-existe.mp4"), *fixos], esperado=(1, 2))
    if not TOMADA_REAL.is_file():
        j.linha(False, f"falta a tomada real {TOMADA_REAL}")
        return
    feito = j.comando("checar-tomada-real", [*base, str(TOMADA_REAL), *fixos], esperado=1, pesado=True, timeout=600)
    saida = feito.stdout
    j.exigir("REPROVADO" in saida and "sincronia" in saida and "transcricao" in saida, "a checagem imprime uma linha por checagem e o veredito REPROVADO", saida[-400:])


def cli(j, corrida):
    trabalho = jornada.pasta_limpa(corrida, "cli")
    env = jornada.ambiente_da_corrida(corrida)
    montar(j, trabalho)
    conferir(j, trabalho)
    entregar(j, trabalho, env)
    checar_tomada(j, trabalho, corrida)
