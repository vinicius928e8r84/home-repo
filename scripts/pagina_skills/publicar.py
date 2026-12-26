import argparse
import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.request
from collections.abc import Mapping
from pathlib import Path
from urllib.parse import urlsplit

from .ajustes import guardar_ajustes, ler_ajustes
from .guarda import Guarda, preparar_pasta
from .kit import API
from .kit_conta import ChaveRecusadaError, KitForaError
from .ligacao import AJUSTES, procurar_formulario
from .porta_web import NginxRecusouError, PortaWeb
from .vigia import pagina_publica, responde

RAIZ = Path(__file__).resolve().parents[2]
UNIDADES = Path.home() / ".config" / "systemd" / "user"
SERVICO, VIGIA, RELOGIO = "pagina-skills.service", "pagina-skills-vigia.service", "pagina-skills-vigia.timer"
CATALOGO = Path(__file__).parent / "catalogo.json"
ESPERA_DO_SERVICO = 20
ENSAIO = ".ts.net"


def montar_unidades(porta: int, dados: Path, foto: Path) -> dict[str, str]:
    base = f"[Service]\nWorkingDirectory={RAIZ}\n"
    modulo = f"ExecStart={sys.executable} -m scripts.pagina_skills"
    servidor = f"{modulo}.servidor --porta {porta} --dados {dados} --foto {foto}\nRestart=always\nRestartSec=5\n"
    vigia = f"Type=oneshot\n{modulo}.vigia --dados {dados} --url http://127.0.0.1:{porta}/skills\n"
    return {
        SERVICO: f"[Unit]\nDescription=Página das skills\n\n{base}{servidor}\n[Install]\nWantedBy=default.target\n",
        VIGIA: f"[Unit]\nDescription=Vigia da página das skills\n\n{base}{vigia}",
        RELOGIO: "[Unit]\nDescription=Vigia da página das skills a cada 5 minutos\n\n"
                 "[Timer]\nOnActiveSec=5min\nOnUnitActiveSec=5min\n\n[Install]\nWantedBy=timers.target\n",
    }


def systemctl(*partes: str) -> None:
    subprocess.run(["systemctl", "--user", *partes], check=True)


def skill_no_ar(url: str) -> bool:
    try:
        with urllib.request.urlopen(url, timeout=15) as resposta:
            return resposta.status == 200
    except (urllib.error.URLError, OSError):
        return False


def skills_fora_do_ar() -> list[str]:
    faltam = []
    for pagina in json.loads(CATALOGO.read_text(encoding="utf-8")).values():
        base = f"https://raw.githubusercontent.com/{pagina['repositorio']}/{pagina['ramo']}/{pagina['pasta']}"
        faltam += [skill for skill in pagina["skills"] if not skill_no_ar(f"{base}/{skill}/SKILL.md")]
    return faltam


def pendencias(pasta: Path, foto: Path, ambiente: Mapping[str, str]) -> list[str]:
    faltas = []
    try:
        procurar_formulario(pasta, ambiente.get("KIT_API_URL") or API)
    except (ChaveRecusadaError, KitForaError) as erro:
        faltas.append(f"o Kit não confirmou a chave: {erro}")
    ajustes = ler_ajustes(pasta)
    faltas += [f"falta o ajuste {nome}" for nome in AJUSTES if not ajustes.get(nome)]
    faltas += [f"a skill {skill} não está na main pública" for skill in skills_fora_do_ar()]
    if not foto.is_file():
        faltas.append("falta a foto")
    if (urlsplit(ajustes.get("PAGINA_ENDERECO", "")).hostname or "").endswith(ENSAIO):
        faltas.append("o endereço ainda é o do ensaio, na tailnet")
    return faltas


def conferir_raiz(raiz: Path) -> None:
    if not (raiz / ".git").is_dir() or not (raiz / "state" / "crew").is_dir():
        raise SystemExit("Rode do clone principal: worktree some na limpeza, e de outro clone o vigia não acha o chief")


def ligar_servico(porta: int, dados: Path, foto: Path) -> bool:
    conferir_raiz(RAIZ)
    UNIDADES.mkdir(parents=True, exist_ok=True)
    for nome, texto in montar_unidades(porta, dados, foto).items():
        (UNIDADES / nome).write_text(texto, encoding="utf-8")
    systemctl("daemon-reload")
    systemctl("enable", SERVICO, RELOGIO)
    systemctl("restart", SERVICO, RELOGIO)
    return esperar(f"http://127.0.0.1:{porta}/skills")


def esperar(url: str) -> bool:
    for _ in range(ESPERA_DO_SERVICO):
        if responde(url):
            return True
        time.sleep(0.5)
    return False


def preparar(porta: int, dados: Path, foto: Path) -> None:
    if not foto.is_file():
        raise SystemExit("Falta a foto")
    if not ligar_servico(porta, dados, foto):
        parar()
        raise SystemExit("O servidor não respondeu")


def parar() -> None:
    systemctl("disable", "--now", SERVICO, RELOGIO)


def ligar(porta_web: PortaWeb, dados: Path, foto: Path) -> None:
    if faltas := pendencias(dados, foto, os.environ):
        raise SystemExit("Não liguei:\n- " + "\n- ".join(faltas))
    preparar(porta_web.porta, dados, foto)
    try:
        porta_web.ligar()
    except NginxRecusouError as erro:
        raise SystemExit(f"Não liguei: {erro}") from None
    if not esperar(f"https://{porta_web.dominio}/skills"):
        raise SystemExit("Liguei, mas a página não abre por fora. Confira o DNS e o modo SSL na Cloudflare, ou desligue.")


def situacao(dados: Path) -> str:
    publica = pagina_publica(dados)
    if not publica:
        return "fora do ar"
    return "no ar" if responde(publica) else "ligada, mas não abre por fora:"


def abrir_porta(dados: Path, porta: int, endereco: str | None) -> PortaWeb:
    antigo = urlsplit(ler_ajustes(dados).get("PAGINA_ENDERECO", "")).hostname
    novo = urlsplit(endereco).hostname if endereco else antigo
    if not novo:
        raise SystemExit("Falta o endereço: use --endereco https://site.com")
    if antigo and novo != antigo and PortaWeb(antigo, porta).ligada:
        raise SystemExit(f"A página está no ar em {antigo}. Desligue antes de trocar o endereço.")
    if endereco:
        guardar_ajustes(dados, {"PAGINA_ENDERECO": endereco.rstrip("/")})
    return PortaWeb(novo, porta)


def main():
    opcoes = argparse.ArgumentParser(description="Liga e desliga a página pública das skills.")
    opcoes.add_argument("acao", choices=["preparar", "ligar", "desligar", "parar", "estado"])
    opcoes.add_argument("--dados", type=Path, required=True)
    opcoes.add_argument("--foto", type=Path, required=True)
    opcoes.add_argument("--porta", type=int, default=4520)
    opcoes.add_argument("--endereco", help="guarda o endereço público, como https://site.com")
    escolhas = opcoes.parse_args()
    dados, foto = preparar_pasta(escolhas.dados), escolhas.foto.expanduser().resolve()
    porta_web = abrir_porta(dados, escolhas.porta, escolhas.endereco)
    if escolhas.acao == "preparar":
        preparar(escolhas.porta, dados, foto)
    elif escolhas.acao == "ligar":
        ligar(porta_web, dados, foto)
    elif escolhas.acao == "desligar":
        porta_web.desligar()
    elif escolhas.acao == "parar":
        if porta_web.ligada:
            raise SystemExit("A página está no ar. Desligue antes de parar o servidor.")
        parar()
    print(situacao(dados), ler_ajustes(dados)["PAGINA_ENDERECO"])
    print("para mandar ao Kit:", len(Guarda(dados).na_espera()))
    print("\n".join(pendencias(dados, foto, os.environ)) or "nada falta para ligar")


if __name__ == "__main__":
    main()
