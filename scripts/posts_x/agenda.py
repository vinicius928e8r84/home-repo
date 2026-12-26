import subprocess
import sys
from pathlib import Path

UNIDADES = Path.home() / ".config/systemd/user"
REPO = Path(__file__).resolve().parents[2]
HORARIOS = {"publicar": "*-*-* *:*:00"}
ARGUMENTOS = {"publicar": " --relogio"}
SININHO = {"sininho": "*-*-* *:2/15:00"}


def unidades(repo=REPO, horarios=HORARIOS):
    for nome, quando in horarios.items():
        yield (
            f"posts-x-{nome}.service",
            f"[Unit]\nDescription=Posts do X: {nome}\n\n[Service]\nType=oneshot\nWorkingDirectory={repo}\n"
            f"Environment=PATH={Path.home()}/.local/share/crew/bin:/usr/local/bin:/usr/bin:/bin\n"
            f"ExecStart={sys.executable} -m scripts.posts_x {nome}{ARGUMENTOS.get(nome, '')}\nTimeoutStartSec=45min\n",
        )
        yield (
            f"posts-x-{nome}.timer",
            f"[Unit]\nDescription=Posts do X: {nome}\n\n[Timer]\nOnCalendar={quando}\nAccuracySec=1s\nPersistent=true\n\n"
            "[Install]\nWantedBy=timers.target\n",
        )


def instalar(pasta=UNIDADES, chamar=subprocess.run, horarios=HORARIOS):
    pasta.mkdir(parents=True, exist_ok=True)
    for nome, conteudo in unidades(horarios=horarios):
        (pasta / nome).write_text(conteudo, encoding="utf-8")
    chamar(["systemctl", "--user", "daemon-reload"], check=True)
    chamar(["systemctl", "--user", "enable", "--now", *(f"posts-x-{nome}.timer" for nome in horarios)], check=True)
    return "agendado; só sai o que ele tocar em /postar, ou tudo o que for aprovado se existir LIGADO-api ou LIGADO-site"



def instalar_sininho(pasta=UNIDADES, chamar=subprocess.run):
    instalar(pasta, chamar, SININHO)
    return "agendado; nada é lido até existir LIGADO-sininho em ~/video-dados/persona/posts"
