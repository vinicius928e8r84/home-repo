import argparse
import json
import os
import subprocess
import sys
import time
from pathlib import Path

from scripts.aprender import modelo
from scripts.coletor import guarda, leitor_vps, rascunhos_x, robo_x, vps_chrome

DAS, ATE = 7, 23
NA_VEZ = (("meus", 7, 1), ("bookmarks", 7, 1), ("seguindo", 7, 1), ("meus", 19, 2))
TIMER = "leitor-vps.timer"


def devidas(feitas, hora):
    pendentes = [parte for parte, desde, vezes in NA_VEZ if hora >= desde and feitas.get(parte, 0) < vezes]
    return ["marcados", *pendentes[:1]]


def desligar():
    subprocess.run(["systemctl", "--user", "disable", "--now", TIMER], capture_output=True, timeout=30, check=False)


def _medir(pasta, medida):
    with open(os.open(pasta / "medidas.jsonl", os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600), "a", encoding="utf-8") as saida:
        saida.write(json.dumps(medida, ensure_ascii=False) + "\n")


def _fazer(persona, mundo, parte, relogio):
    pasta = persona / "robo-coleta"
    inicio, agora = relogio(), leitor_vps.dia_dele(persona, mundo.agora())
    medida = {"dia": agora.date().isoformat(), "hora": agora.strftime("%H:%M"), "parte": parte, "novos": 0}
    try:
        ficha = leitor_vps.ler_passo(parte, persona, mundo, 0)
    except vps_chrome.Adiar as motivo:
        _medir(pasta, medida | {"segundos": round(relogio() - inicio), "resultado": f"adiado: {motivo}"})
        raise
    except Exception:
        _medir(pasta, medida | {"segundos": round(relogio() - inicio), "resultado": "parou"})
        raise
    _medir(pasta, medida | {"segundos": round(relogio() - inicio), "resultado": "ok", "novos": ficha["posts"]})


def _rascunhar(persona, mundo):
    try:
        rascunhos_x.lote(persona, mundo.agora())
    except Exception as erro:  # noqa: BLE001
        _medir(persona / "robo-coleta", {"dia": leitor_vps.dia_dele(persona, mundo.agora()).date().isoformat(), "parte": "rascunhos", "novos": 0, "segundos": 0, "resultado": f"adiado: modelo ({type(erro).__name__})"})


def _rodar_partes(persona, mundo, relogio, agora):
    pasta, dia = persona / "robo-coleta", agora.date().isoformat()
    estado = leitor_vps._ler_json(pasta / "rotina.json")
    if estado.get("dia") != dia:
        estado = {"dia": dia, "feitas": {}}
    for parte in devidas(estado["feitas"], agora.hour):
        _fazer(persona, mundo, parte, relogio)
        estado["feitas"][parte] = estado["feitas"].get(parte, 0) + 1
        leitor_vps._trocar_json(pasta / "rotina.json", estado)
        robo_x._anotar(pasta, {"dia": dia, "resultado": "ok", "motivo": "VPS"})


def rodada(persona, mundo, desligar=desligar, relogio=time.monotonic):
    pasta = guarda.pasta_privada(persona / "robo-coleta")
    if (pasta / "PARADO").exists():
        return "parado até alguém olhar"
    agora = leitor_vps.dia_dele(persona, mundo.agora())
    if not DAS <= agora.hour < ATE:
        return "fora do horário"
    try:
        with guarda.tranca(pasta):
            _rodar_partes(persona, mundo, relogio, agora)
    except vps_chrome.Adiar:
        return "adiado"
    except Exception as erro:  # noqa: BLE001
        leitor_vps.parar(persona, mundo, agora.date().isoformat(), erro)
        desligar()
        return "parou"
    _rascunhar(persona, mundo)
    return "ok"


def resumo(persona):
    pasta = persona / "robo-coleta"
    somas = {}
    linhas = (pasta / "medidas.jsonl").read_text(encoding="utf-8").splitlines() if (pasta / "medidas.jsonl").exists() else []
    for medida in map(json.loads, linhas):
        soma = somas.setdefault((medida["dia"], medida["parte"]), {"visitas": 0, "adiadas": 0, "segundos": 0, "novos": 0})
        if medida["resultado"].startswith("adiado"):
            soma["adiadas"] += 1
            continue
        soma["visitas"] += 1
        soma["segundos"] += medida["segundos"]
        soma["novos"] += medida["novos"]
    saida = [
        f"{dia} {parte}: {s['visitas']} visitas, {s['segundos'] / max(s['visitas'], 1):.0f} s cada, "
        f"{s['novos'] / max(s['visitas'], 1):.1f} novos por visita, {s['adiadas']} adiadas"
        for (dia, parte), s in sorted(somas.items())
    ]
    tokens = [f"{dia} tokens: {total}" for dia, total in sorted(modelo.gastos(pasta).items())]
    return "\n".join([*saida, *tokens]) or "nada medido ainda"


def main(lista=None):
    analisador = argparse.ArgumentParser(prog="python -m scripts.coletor.rotina_vps")
    analisador.add_argument("acao", choices=("rodar", "medidas"))
    analisador.add_argument("--pasta", type=Path, default=robo_x.PERSONA)
    opcoes = analisador.parse_args(lista)
    if opcoes.acao == "medidas":
        print(resumo(opcoes.pasta))
        return 0
    resultado = rodada(opcoes.pasta, vps_chrome.Mundo())
    print(resultado)
    return int(resultado == "parou")


if __name__ == "__main__":
    sys.exit(main())
