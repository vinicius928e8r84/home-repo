import json
import os
import sys
import unittest

MODOS_DE_ESCRITA = set("wax")


class Gravacao:
    def __init__(self):
        self.abertos = {}
        self.pastas = set()
        self.subprocessos = []

    def gancho(self, evento, args):
        if evento == "open":
            self.abrir(args[0], args[1])
        elif evento in ("os.listdir", "os.scandir"):
            self.listar(args[0])
        elif evento == "subprocess.Popen":
            self.subprocessos.append({"exe": str(args[0]), "args": [str(a) for a in args[1]], "cwd": _texto(args[2]) or os.getcwd()})
        elif evento in ("os.system", "os.exec", "os.posix_spawn", "os.fork", "os.forkpty"):
            self.subprocessos.append({"exe": "?", "args": [str(a) for a in args], "cwd": None})

    def abrir(self, caminho, modo):
        texto = _texto(caminho)
        if texto is None:
            return
        modo = modo if isinstance(modo, str) else ""
        escreve = bool(MODOS_DE_ESCRITA & set(modo)) and "+" not in modo
        so_escreveu = self.abertos.get(texto, True)
        self.abertos[texto] = so_escreveu and escreve

    def listar(self, caminho):
        texto = _texto(caminho) if caminho is not None else os.getcwd()
        if texto is not None:
            self.pastas.add(texto)

    def para_json(self, cwd, filhos_conhecidos=False):
        return {
            "filhos_conhecidos": filhos_conhecidos,
            "cwd": cwd,
            "abertos": self.abertos,
            "pastas": sorted(self.pastas),
            "subprocessos": self.subprocessos,
            "modulos": sorted({m.__file__ for m in list(sys.modules.values()) if isinstance(getattr(m, "__file__", None), str)}),
        }


def _texto(caminho):
    try:
        texto = os.fsdecode(caminho)
    except TypeError:
        return None
    if os.path.isabs(texto):
        return texto
    junto = os.path.join(os.getcwd(), texto)
    return junto if os.path.lexists(junto) else None


def rodar(modulo, saida):
    gravacao = Gravacao()
    cwd = os.getcwd()
    sys.addaudithook(gravacao.gancho)
    try:
        programa = unittest.main(module=None, argv=["unittest", modulo], exit=False)
        conhecidos = getattr(sys.modules.get(modulo), "FILHOS_CONHECIDOS", False) is True
        passou = programa.result.wasSuccessful()
    except unittest.SkipTest:
        passou = True
        conhecidos = False
    with open(saida, "w", encoding="utf-8") as arquivo:
        json.dump(gravacao.para_json(cwd, conhecidos), arquivo)
    return 0 if passou else 1


if __name__ == "__main__":
    sys.exit(rodar(sys.argv[1], sys.argv[2]))
