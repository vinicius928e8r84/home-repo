import os
import re

CHAMADAS = (
    "openat,open,openat2,stat,lstat,newfstatat,statx,access,faccessat,faccessat2,readlink,readlinkat,execve,execveat,"
    "connect,unlink,unlinkat,rename,renameat,renameat2,mkdir,mkdirat,rmdir,chdir,fchdir,clone,clone3,fork,vfork"
)
PREFIXO_DO_COMANDO = ("-f", "-qq", "-y", "-s", "4096", "--seccomp-bpf", "-e", f"trace={CHAMADAS}")
LINHA_COM_PID = re.compile(r"^(\d+)\s+(.*)$")
RETOMADA = re.compile(r"^<\.\.\. \w+ resumed>(.*)$")
CHAMADA = re.compile(r"^(\w+)\((.*)\)\s+=\s+(-?\d+|\?)")
TEXTO = re.compile(r'"((?:[^"\\]|\\.)*)"')
ESCAPE = re.compile(r"\\(?:x([0-9a-fA-F]{2})|([0-7]{1,3})|(.))")
DIRFD = re.compile(r"^(?:AT_FDCWD|\d+<([^>]*)>|\d+)")
SINALIZADOS = {"n": 10, "t": 9, "r": 13, "v": 11, "f": 12, "a": 7, "b": 8, "e": 27}
SEM_CAMINHO = {"fork", "vfork", "clone", "clone3", "connect", "fchdir"}
DIRETORIO_DO_FD = re.compile(r"^\d+<([^>]*)>")
CRIA_OU_REMOVE = {"unlink", "unlinkat", "rename", "renameat", "renameat2", "mkdir", "mkdirat", "rmdir"}
ENDERECO = re.compile(r'(?:inet_addr\("([^"]+)"\)|inet_pton\(AF_INET6, "([^"]+)")')
PORTA = re.compile(r"sin6?_port=htons\((\d+)\)")


def _desfazer(texto):
    def trocar(m):
        if m.group(1):
            return bytes([int(m.group(1), 16)]).decode("latin-1")
        if m.group(2):
            return bytes([int(m.group(2), 8) & 255]).decode("latin-1")
        return chr(SINALIZADOS.get(m.group(3), ord(m.group(3))))
    return ESCAPE.sub(trocar, texto).encode("latin-1", errors="replace").decode("utf-8", errors="replace")


def linhas_inteiras(texto):
    pendentes = {}
    for bruta in texto.splitlines():
        achado = LINHA_COM_PID.match(bruta)
        if not achado:
            continue
        pid, resto = int(achado.group(1)), achado.group(2)
        retomada = RETOMADA.match(resto)
        if retomada:
            resto = pendentes.pop(pid, "") + retomada.group(1)
        elif resto.endswith("<unfinished ...>"):
            pendentes[pid] = resto[: -len("<unfinished ...>")].rstrip()
            continue
        yield pid, resto


def _base(pid, args, cwds, raiz):
    achado = DIRFD.match(args)
    if achado and achado.group(1):
        return achado.group(1)
    return cwds.get(pid, raiz)


def _absoluto(base, caminho):
    return os.path.normpath(caminho if os.path.isabs(caminho) else os.path.join(base, caminho))


def _rede(args):
    if "AF_INET" not in args:
        return None
    endereco = ENDERECO.search(args)
    nome = (endereco.group(1) or endereco.group(2)) if endereco else "?"
    local = nome.startswith("127.") or nome == "::1"
    return None if local else nome


def _evento_de_abertura(args, ok, caminho):
    achado = TEXTO.search(args)
    marcas = set(re.findall(r"O_[A-Z_]+", args[achado.end():] if achado else ""))
    if not ok:
        return ("existe", caminho, False, False)
    if "O_CREAT" in marcas:
        return ("cria", caminho)
    if "O_DIRECTORY" in marcas:
        return ("lista", caminho)
    if "O_WRONLY" in marcas and "O_RDWR" not in marcas:
        return ("escreve", caminho)
    return ("le", caminho)


def _eventos_do_caminho(chamada, args, ok, caminhos):
    base = caminhos[1]
    caminhos = caminhos[0]
    caminho = _absoluto(base, caminhos[0])
    if chamada in ("execve", "execveat"):
        return [("exec", caminho, ok)]
    if chamada in ("openat", "open", "openat2"):
        return [_evento_de_abertura(args, ok, caminho)]
    if chamada in CRIA_OU_REMOVE:
        return [("cria", _absoluto(base, c)) for c in caminhos] if ok else []
    if chamada == "chdir":
        return [("chdir", caminho, ok)]
    return [("existe", caminho, ok, "S_IFDIR" in args)]


def _nova_pasta(chamada, args, retorno, estado):
    ok = retorno not in ("-1", "?")
    pid, cwds, eventos = estado["pid"], estado["cwds"], estado["eventos"]
    if chamada == "fchdir":
        pasta = DIRETORIO_DO_FD.match(args)
        if pasta and ok:
            cwds[pid] = pasta.group(1)
        elif ok:
            eventos.append(("sempre", "fchdir sem o caminho do descritor"))
    else:
        if ok and int(retorno) > 0:
            cwds.setdefault(int(retorno), cwds.get(pid, estado["raiz"]))


def _com_caminho(chamada, args, retorno, estado):
    ok = retorno not in ("-1", "?")
    caminhos = [_desfazer(c) for c in TEXTO.findall(args)]
    if not caminhos or chamada in SEM_CAMINHO or (chamada.startswith("rename") and not ok):
        return
    pid, cwds = estado["pid"], estado["cwds"]
    for evento in _eventos_do_caminho(chamada, args, ok, (caminhos, _base(pid, args, cwds, estado["raiz"]))):
        if evento[0] != "chdir":
            estado["eventos"].append(evento)
        elif evento[2]:
            cwds[pid] = evento[1]


def interpretar(texto, raiz):
    estado = {"eventos": [], "cwds": {}, "raiz": raiz, "pid": 0}
    for pid, resto in linhas_inteiras(texto):
        achado = CHAMADA.match(resto)
        if not achado:
            continue
        chamada, args, retorno = achado.groups()
        estado["pid"] = pid
        if chamada in ("clone", "clone3", "fork", "vfork", "fchdir"):
            _nova_pasta(chamada, args, retorno, estado)
        elif chamada == "connect":
            destino = _rede(args)
            if destino:
                estado["eventos"].append(("sempre", f"rede: {destino}"))
        else:
            _com_caminho(chamada, args, retorno, estado)
    return estado["eventos"]


def sem_rede(eventos):
    return [e for e in eventos if not (e[0] == "sempre" and e[1].startswith("rede:"))]


def ler(caminho, raiz):
    try:
        with open(caminho, encoding="utf-8", errors="replace") as arquivo:
            eventos = interpretar(arquivo.read(), raiz)
    except OSError:
        return None
    return eventos if any(e[0] == "exec" and e[2] for e in eventos) else None
