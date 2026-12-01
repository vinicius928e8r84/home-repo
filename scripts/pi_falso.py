import os
import sys

CABECALHO = "provider model context max-out thinking images\n"


def lista(janelas):
    return CABECALHO + "".join("%s %s %s 64K yes yes\n" % (*modelo.split("/"), janela) for modelo, janela in janelas.items())


def instalar(pasta, janelas):
    os.makedirs(pasta, exist_ok=True)
    with open(os.path.join(pasta, "fake_pi.py"), "w", encoding="utf-8", newline="\n") as f:
        f.write("import sys\nsys.stdout.write(%r)\n" % lista(janelas))
    python = sys.executable.replace("\\", "/")
    if os.name == "nt":
        nome, conteudo = "pi.cmd", '@"%s" "%%~dp0fake_pi.py" %%*\r\n' % python
    else:
        nome, conteudo = "pi", '#!/bin/sh\nexec "%s" "$(dirname "$0")/fake_pi.py" "$@"\n' % python
    with open(os.path.join(pasta, nome), "w", encoding="utf-8", newline="") as f:
        f.write(conteudo)
    os.chmod(os.path.join(pasta, nome), 0o755)
    return os.path.join(pasta, "pi").replace("\\", "/")
