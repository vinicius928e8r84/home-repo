import argparse
import json
import os
import re
import subprocess
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

from scripts.coletor import guarda, saude
from scripts.coletor.saude_comum import CORES, ler_texto

LEMBRAR_VERMELHO = timedelta(hours=24)
CHIEF = Path("~/home-repo/scripts/crew.py").expanduser()
UNIDADES = {"coletor": "coletor-diario", "whatsapp": "whatsapp-web-diario"}
AVISADO_POR_OUTRO = "whatsapp"


def _tipo(item):
    return re.sub(r"(hoje|ontem|amanhã|[\d/]+) às [\d:]+|\d+", "#", item["frase"])


def _ja_avisado(item, marca, agora):
    if not marca or CORES.index(item["cor"]) > CORES.index(marca["cor"]):
        return False
    if marca.get("tipo", _tipo(item)) != _tipo(item):
        return False
    return (
        item["cor"] != "vermelho"
        or agora - datetime.fromisoformat(marca["em"]) < LEMBRAR_VERMELHO
    )


def avisar_novos(estado, marcas, agora, avisar):
    novas, textos, seguem = {}, [], {}
    todos = estado["fontes"] + estado["conversas"]
    for item in (i for i in todos if not i["chave"].startswith(AVISADO_POR_OUTRO)):
        chave, marca = item["chave"], marcas.get(item["chave"])
        if not item["problema"]:
            if marca and item.get("conferindo"):
                seguem[chave] = marca
            continue
        atual = {"cor": item["cor"], "tipo": _tipo(item)}
        if _ja_avisado(item, marca, agora):
            seguem[chave] = {**atual, "em": marca["em"]}
            continue
        textos.append(f"{item['nome']} ({item['cor']}): {item['frase']}")
        novas[chave] = {**atual, "em": agora.isoformat()}
        if marca:
            seguem[chave] = marca
    if textos and avisar("[coletor painel] " + " | ".join(textos)):
        seguem |= novas
    return seguem


def _systemctl(*argumentos):
    return subprocess.run(
        ["systemctl", "--user", *argumentos],
        capture_output=True,
        text=True,
        timeout=60,
        check=True,
    ).stdout


def _propriedades(unidade, nomes, chamar):
    saida = chamar("show", unidade, *(f"--property={nome}" for nome in nomes))
    return dict(linha.split("=", 1) for linha in saida.splitlines() if "=" in linha)


def ler_servico(nome, agora, chamar=_systemctl):
    try:
        return _consultar(nome, agora, chamar)
    except (OSError, ValueError, subprocess.SubprocessError):
        return saude.Servico(None, "", False, consultado=False)


def _consultar(nome, agora, chamar):
    ligado = (
        _propriedades(f"{nome}.timer", ["ActiveState"], chamar).get("ActiveState")
        == "active"
    )
    servico = _propriedades(f"{nome}.service", ["ActiveState", "Result"], chamar)
    rodando = servico.get("ActiveState") in ("active", "activating")
    proxima = None
    if ligado:
        agenda = json.loads(
            chamar("list-timers", "--all", "--output=json", f"{nome}.timer") or "[]"
        )
        micros = agenda[0].get("next") if agenda else None
        proxima = datetime.fromtimestamp(micros / 1_000_000, UTC) if micros else agora
    return saude.Servico(proxima, servico.get("Result", ""), rodando)


def _mandar_ao_chief(texto):
    return (
        subprocess.run(
            [sys.executable, str(CHIEF), "tell", "chief", texto],
            timeout=120,
            check=False,
        ).returncode
        == 0
    )


def _ler_json(caminho):
    try:
        return json.loads(ler_texto(caminho))
    except ValueError:
        return {}


def _gravar(caminho, valor):
    novo = caminho.with_suffix(".novo")
    novo.write_text(json.dumps(valor, ensure_ascii=False), encoding="utf-8")
    novo.replace(caminho)


def rodar(lugares, saida, avisar, agora):
    saida.mkdir(mode=0o700, parents=True, exist_ok=True)
    with guarda.tranca(saida):
        servicos = {chave: ler_servico(nome, agora) for chave, nome in UNIDADES.items()}
        antes = _ler_json(saida / "dias.json")
        estado = saude.montar(lugares, servicos, agora, antes)
        _gravar(saida / "estado.json", estado)
        _gravar(saida / "dias.json", saude.passo_de_dias(antes, estado, agora))
        if avisar:
            _gravar(
                saida / "avisados.json",
                avisar_novos(estado, _ler_json(saida / "avisados.json"), agora, avisar),
            )
    return estado


def main(argumentos=None):
    conteudo = Path("~/video-dados/mapa-conteudo").expanduser()
    analisador = argparse.ArgumentParser(
        description="Confere a saúde do coletor, grava o estado e avisa o chief"
    )
    analisador.add_argument(
        "--persona", type=Path, default=Path("~/video-dados/persona").expanduser()
    )
    analisador.add_argument("--rotina", type=Path, default=conteudo / "rotina")
    analisador.add_argument("--web", type=Path, default=conteudo / "whatsapp-web")
    analisador.add_argument(
        "--saida", type=Path, default=conteudo / "painel-coletor/estado"
    )
    analisador.add_argument(
        "--sem-avisar", action="store_true", help="para conferir numa cópia"
    )
    opcoes = analisador.parse_args(argumentos)
    os.umask(0o077)
    lugares = saude.Lugares(opcoes.persona, opcoes.rotina, opcoes.web)
    rodar(
        lugares,
        opcoes.saida,
        None if opcoes.sem_avisar else _mandar_ao_chief,
        datetime.now(UTC),
    )


if __name__ == "__main__":
    main()
