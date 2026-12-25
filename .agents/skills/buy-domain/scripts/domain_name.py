import re

ROTULO = re.compile(r"[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?", re.ASCII)


def check_domain(name):
    rotulos = name.lower().split(".")
    if not name.isascii() or len(name) > 253 or len(rotulos) < 2 or not all(ROTULO.fullmatch(r) for r in rotulos):
        raise ValueError("not a valid domain name: %r" % name)
    return ".".join(rotulos)
