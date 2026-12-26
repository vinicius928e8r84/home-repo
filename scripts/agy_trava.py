import ctypes
import json
import os
import platform
import struct
import sys
from pathlib import Path

SISTEMA = ("/usr", "/lib", "/lib64", "/bin", "/etc/ssl", "/etc/ca-certificates", "/etc/ld.so.cache", "/etc/hosts", "/etc/nsswitch.conf", "/etc/resolv.conf", "/etc/localtime", "/proc/self", "/proc/sys", "/proc/meminfo", "/proc/cpuinfo", "/proc/stat")
EXECUTAR, ESCREVER, LER, LISTAR, TRUNCAR = 1, 2, 4, 8, 1 << 14
TUDO_EM_ARQUIVOS = (1 << 15) - 1
SO_DE_ARQUIVO = EXECUTAR | ESCREVER | LER | TRUNCAR
ABRIR_PORTA, CONECTAR = 1, 2


class Bpf(ctypes.Structure):
    _fields_ = [("codigo", ctypes.c_uint16), ("sim", ctypes.c_uint8), ("nao", ctypes.c_uint8), ("k", ctypes.c_uint32)]


class Programa(ctypes.Structure):
    _fields_ = [("tamanho", ctypes.c_uint16), ("linhas", ctypes.POINTER(Bpf))]


def _conferir(retorno, o_que):
    if retorno < 0:
        raise OSError(ctypes.get_errno(), f"não consegui travar: {o_que}")
    return retorno


def _regra(libc, conjunto, caminho, direitos):
    try:
        descritor = os.open(caminho, os.O_PATH | os.O_CLOEXEC)
    except FileNotFoundError:
        return
    if not Path(caminho).is_dir():
        direitos &= SO_DE_ARQUIVO
    dados = ctypes.create_string_buffer(struct.pack("=Qi", direitos, descritor))
    _conferir(libc.syscall(445, conjunto, 1, dados, 0), caminho)
    os.close(descritor)


def _travar_arquivos_e_portas(libc, ler, escrever, porta):
    if _conferir(libc.syscall(444, None, 0, 1), "Landlock") < 4:
        raise OSError("este kernel não limita a rede pelo Landlock")
    atributo = ctypes.create_string_buffer(struct.pack("=QQ", TUDO_EM_ARQUIVOS, ABRIR_PORTA | CONECTAR))
    conjunto = _conferir(libc.syscall(444, atributo, 16, 0), "conjunto de regras")
    for caminho in (*SISTEMA, *ler):
        _regra(libc, conjunto, caminho, EXECUTAR | LER | LISTAR)
    for caminho in (*escrever, "/dev/null"):
        _regra(libc, conjunto, caminho, TUDO_EM_ARQUIVOS)
    _regra(libc, conjunto, "/dev/urandom", LER)
    if porta:
        dados = ctypes.create_string_buffer(struct.pack("=QQ", CONECTAR, porta))
        _conferir(libc.syscall(445, conjunto, 2, dados, 0), "porta")
    _conferir(libc.syscall(446, conjunto, 0), "aplicar")


def _filtro():
    carregar, igual, maior_ou_igual, e_bits, devolver = 0x20, 0x15, 0x35, 0x54, 0x06
    liberar, negar, matar = 0x7FFF0000, 0x00050000 | 1, 0x80000000
    linhas = [(carregar, 0, 0, 4), (igual, 1, 0, 0xC000003E), (devolver, 0, 0, matar), (carregar, 0, 0, 0)]
    linhas += [(maior_ou_igual, 0, 1, 0x40000000), (devolver, 0, 0, negar)]
    for proibida in (101, 310, 311, 425, 438):
        linhas += [(igual, 0, 1, proibida), (devolver, 0, 0, negar)]
    linhas += [(igual, 1, 0, 41), (devolver, 0, 0, liberar), (carregar, 0, 0, 16)]
    linhas += [(igual, 1, 0, 2), (igual, 0, 3, 10), (carregar, 0, 0, 24), (e_bits, 0, 0, 0xF), (igual, 1, 0, 1)]
    linhas += [(devolver, 0, 0, negar), (devolver, 0, 0, liberar)]
    return (Bpf * len(linhas))(*(Bpf(*linha) for linha in linhas))


def trancar(ler, escrever, porta):
    if platform.machine() != "x86_64":
        raise OSError("isolamento só feito para x86_64")
    libc = ctypes.CDLL(None, use_errno=True)
    _conferir(libc.prctl(38, 1, 0, 0, 0), "no_new_privs")
    _travar_arquivos_e_portas(libc, ler, escrever, porta)
    linhas = _filtro()
    _conferir(libc.prctl(22, 2, ctypes.byref(Programa(len(linhas), linhas))), "seccomp")


def main(argumentos):
    regras = json.loads(argumentos[0])
    trancar(regras["ler"], regras["escrever"], regras["porta"])
    os.execv(argumentos[1], argumentos[1:])


if __name__ == "__main__":
    main(sys.argv[1:])
