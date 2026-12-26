import argparse
import base64
import binascii
import json
import re
import subprocess
import sys
import tempfile
import time
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import NamedTuple
from zoneinfo import ZoneInfo

from scripts.coletor import guarda, robo_x_assuntos

AQUI = Path(__file__).resolve().parent
PERSONA = Path.home() / "video-dados/persona"
TETOS = {"bookmarks": 20, "seguindo": 40, "marcados": 20}
LONGE_DO_POST = timedelta(minutes=45)
ESPERA_DO_PC = 420
LINK = re.compile(r"^https://x\.com/(\w{1,15})/status/(\d{5,20})$")
ANUNCIO = re.compile(r"^(Ad|Promoted|Anúncio|Promovido)$")
DELE = "fromvinicius"
PAREI = {
    "alerta": "o X mostrou aviso, captcha ou limite",
    "login": "o X pediu login",
    "conta": "não confirmei a conta dele",
    "tela": "tela desconhecida",
    "erro": "o roteiro no PC quebrou",
}
ESPERA = {
    "uso": "o PC estava em uso",
    "post": "o Robô de posts estava rodando",
    "voltou": "ele voltou ao PC no meio da visita",
    "janela": "não achei a janela privada com o X aberto",
}
SEM_AVISO = ("parado até alguém olhar", "já houve visita hoje")
LANCA = r"""$ProgressPreference='SilentlyContinue'; [Console]::OutputEncoding=[Text.Encoding]::UTF8
$saida="$env:USERPROFILE\Downloads\robo\coleta-saida.txt"
Remove-Item $saida -ErrorAction SilentlyContinue
$c='. ([scriptblock]::Create((Get-Content -Raw -Encoding utf8 (Join-Path $env:USERPROFILE Downloads\robo\coleta.ps1))))'
$b=[Convert]::ToBase64String([Text.Encoding]::Unicode.GetBytes($c))
$eu=New-ScheduledTaskPrincipal -UserId (whoami) -LogonType Interactive
Register-ScheduledTask -TaskName robo-coleta -Action (New-ScheduledTaskAction -Execute conhost.exe -Argument "--headless powershell -NoProfile -STA -EncodedCommand $b") -Principal $eu -Force | Out-Null
Start-ScheduledTask -TaskName robo-coleta
foreach($i in 1..ESPERA){ if(Test-Path $saida){break}; Start-Sleep 1 }
Start-Sleep 1
Unregister-ScheduledTask -TaskName robo-coleta -Confirm:$false
if (Test-Path $saida) { Get-Content -Encoding utf8 $saida; Remove-Item $saida }
"""


def roteiro(conhecidos, falso=False):
    numeros = ",".join(f"'{n}'" for n in conhecidos if n.isdigit())
    inicio = (
        f"$falso=${'true' if falso else 'false'}\n$conhecidos=@({numeros})\n"
        f"$tetoBookmarks={TETOS['bookmarks']}; $tetoSeguindo={TETOS['seguindo']}; $tetoMarcados={TETOS['marcados']}\n"
    )
    return inicio + (AQUI / "robo_x.ps1").read_text(encoding="utf-8")


def no_pc(texto):
    lanca = LANCA.replace("ESPERA", str(ESPERA_DO_PC))
    codificado = base64.b64encode(lanca.encode("utf-16-le")).decode()
    ssh = ["ssh", "-o", "ConnectTimeout=8", "-o", "BatchMode=yes", "windows-pc"]
    with tempfile.TemporaryDirectory() as vazia:
        arquivo = Path(vazia) / "coleta.ps1"
        arquivo.write_text(texto, encoding="utf-8-sig")
        subprocess.run(["scp", "-q", "-o", "BatchMode=yes", str(arquivo), "windows-pc:Downloads/robo/"], timeout=30, check=True)
        feito = subprocess.run(
            [*ssh, f"powershell -NoProfile -EncodedCommand {codificado}"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=ESPERA_DO_PC + 40,
            check=True,
        )
    return feito.stdout


def _post_perto(persona, agora):
    try:
        fila = json.loads((persona / "posts/fila.json").read_text(encoding="utf-8"))
        return any(abs(guarda.momento(post["quando"]) - agora) <= LONGE_DO_POST for post in fila["posts"])
    except (OSError, ValueError, KeyError, TypeError):
        return True


def visitas(pasta):
    try:
        return json.loads((pasta / "visitas.json").read_text(encoding="utf-8"))
    except FileNotFoundError:
        return []


def _anotar(pasta, visita):
    outras = [v for v in visitas(pasta) if v["dia"] != visita["dia"]]
    guarda.trocar(pasta / "visitas.json", json.dumps([*outras, visita][-90:], ensure_ascii=False, indent=1))


def motivo_para_pular(persona, agora, dia):
    pasta = persona / "robo-coleta"
    if (pasta / "PARADO").exists():
        return "parado até alguém olhar"
    if any(v["dia"] == dia for v in visitas(pasta)):
        return "já houve visita hoje"
    if (persona / "posts/PARAR").exists():
        return "o Robô está parado por ordem dele"
    if (persona / "posts/PARADO-site").exists():
        return "o Robô de posts está parado e alguém precisa olhar antes"
    if _post_perto(persona, agora):
        return "perto de post reservado, ou sem a fila para conferir"
    return ""


def ler_saida(texto):
    linhas = [linha for linha in texto.replace("\r", "").split("\n") if linha]
    if not linhas:
        return "pulado", "o PC não respondeu (desligado, bloqueado ou sem sessão)", linhas
    for linha in linhas:
        if linha.startswith("ESPERA: "):
            return "pulado", ESPERA.get(linha[8:], "o PC não estava livre"), linhas
        if linha.startswith("PAREI: "):
            return "parou", PAREI.get(linha[7:], "motivo desconhecido"), linhas
    if "fim" not in linhas or any(f"FEITO {secao}" not in linhas for secao in TETOS):
        return "parou", "a leitura não terminou", linhas
    return "ok", "", linhas


def _item(linha, agora):
    try:
        _, secao, carga = linha.split(" ", 2)
        lido = json.loads(base64.b64decode(carga, validate=True))
        achado = LINK.match(lido["link"])
        textos = [t for t in lido["textos"] if isinstance(t, str)]
    except (ValueError, KeyError, TypeError, binascii.Error):
        return None
    if secao not in TETOS or not achado or any(ANUNCIO.match(t) for t in textos):
        return None
    autor, numero = achado.groups()
    if autor.lower() == DELE and secao != "bookmarks":
        return None
    nascido = datetime.fromtimestamp(((int(numero) >> 22) + 1288834974657) / 1000, UTC)
    return {
        "id": f"x-robo:{secao}:{numero}",
        "fonte": "x-robo",
        "data": nascido.isoformat(),
        "texto": "\n".join(textos)[:2000],
        "secao": secao,
        "autor": autor,
        "link": lido["link"],
        "visto_em": agora.isoformat(),
    }


def itens(linhas, agora):
    lidos = [item for linha in linhas if linha.startswith("ITEM ") and (item := _item(linha, agora))]
    return [item for secao, teto in TETOS.items() for item in [i for i in lidos if i["secao"] == secao][:teto]]


def desligar():
    subprocess.run(["systemctl", "--user", "disable", "--now", "coletor-robo.timer"], capture_output=True, timeout=30, check=False)


def ao_chief(texto):
    crew = Path.home() / "home-repo/scripts/crew.py"
    subprocess.run([sys.executable, str(crew), "tell", "chief", texto], timeout=120, check=False)


class Vps(NamedTuple):
    pc: Callable = no_pc
    avisar: Callable = ao_chief
    desligar: Callable = desligar
    relogio: Callable = time.monotonic


def visitar(persona, agora, vps=None):
    vps = vps or Vps()
    pasta = guarda.pasta_privada(persona / "robo-coleta")
    fuso = ZoneInfo((persona / "fuso.txt").read_text(encoding="utf-8").strip())
    dia = agora.astimezone(fuso).date().isoformat()
    with guarda.tranca(pasta):
        if motivo := motivo_para_pular(persona, agora, dia):
            if motivo not in SEM_AVISO:
                vps.avisar(f"coletor-audio: a leitura do X pelo Robô não aconteceu hoje: {motivo}.")
            return "pulado", motivo
        visita = {"dia": dia, "resultado": "começou"}
        _anotar(pasta, visita)
        bruto = persona / "bruto/x-robo.jsonl"
        conhecidos = [r["id"].rsplit(":", 1)[1] for r in guarda.ler(bruto) if r.get("secao") == "bookmarks"]
        inicio = vps.relogio()
        try:
            resultado, motivo, linhas = ler_saida(vps.pc(roteiro(conhecidos[-200:])))
        except subprocess.TimeoutExpired:
            resultado, motivo, linhas = "parou", "o PC não devolveu a leitura a tempo", []
        except (OSError, subprocess.SubprocessError):
            resultado, motivo, linhas = "pulado", "o PC está desligado ou sem rede", []
        novos = itens(linhas, agora)
        guarda.acrescentar(bruto, novos)
        contagem = {secao: sum(i["secao"] == secao for i in novos) for secao in TETOS}
        visita |= {"resultado": resultado, "motivo": motivo, "segundos": round(vps.relogio() - inicio), **contagem}
        _anotar(pasta, visita)
        if resultado == "parou":
            guarda.trocar(pasta / "PARADO", f"{dia}: {motivo}\n")
            vps.desligar()
            vps.avisar(f"coletor-audio: a leitura do X pelo Robô parou e ficou desligada: {motivo}. Não tento de novo sem alguém olhar.")
        elif resultado == "pulado":
            vps.avisar(f"coletor-audio: a leitura do X pelo Robô não aconteceu hoje: {motivo}.")
    return resultado, motivo


def ensaiar(pc=no_pc):
    resultado, motivo, linhas = ler_saida(pc(roteiro([], falso=True)))
    contagem = {secao: sum(linha.startswith(f"ITEM {secao} ") for linha in linhas) for secao in TETOS}
    print(resultado, motivo, contagem)
    return 0 if resultado == "ok" else 1


def _visitar_e_montar(acao, persona, agora):
    codigo = 0
    if acao == "visitar":
        resultado, motivo = visitar(persona, agora)
        print(resultado, motivo)
        codigo = int(resultado == "parou")
    print(f"ganchos: {robo_x_assuntos.montar(persona, agora)}")
    return codigo


def main(lista=None):
    analisador = argparse.ArgumentParser(prog="python -m scripts.coletor.robo_x")
    analisador.add_argument("acao", choices=("visitar", "assuntos", "ensaio", "liberar"))
    analisador.add_argument("--pasta", type=Path, default=PERSONA)
    opcoes = analisador.parse_args(lista)
    if opcoes.acao == "liberar":
        (opcoes.pasta / "robo-coleta/PARADO").unlink(missing_ok=True)
        return 0
    if opcoes.acao == "ensaio":
        return ensaiar()
    try:
        return _visitar_e_montar(opcoes.acao, opcoes.pasta, datetime.now(UTC))
    except Exception as erro:  # noqa: BLE001
        ao_chief(f"coletor-audio: a leitura do X pelo Robô quebrou ({type(erro).__name__}); confira o coletor-robo.service.")
        return 1


if __name__ == "__main__":
    sys.exit(main())
