import os
import resource
import signal
import subprocess
import sys

MEMORIA = {"gb_do_teto_comum": 2, "gb_que_rodou": {"estilo": 5, "fala": 5, "prosodia": 5, "soltas": 5, "regras": 5}}
ENV = "CONFERIR_FILHO"


def memoria_conhecida():
    return MEMORIA


def grupos_pedidos(argv):
    for i, a in enumerate(argv):
        if a == "--so" and i + 1 < len(argv):
            return [g for g in argv[i + 1].split(",") if g]
        if a.startswith("--so="):
            return [g for g in a[5:].split(",") if g]
    return []


def aviso_de_memoria(argv):
    m = memoria_conhecida()
    pedidos = grupos_pedidos(argv)
    grandes = {g: gb for g, gb in m["gb_que_rodou"].items() if not pedidos or g in pedidos}
    if not grandes:
        return ""
    lista = ", ".join(f"{g} ({gb} GB)" for g, gb in grandes.items())
    return f" Grupos que só rodaram com mais de {m['gb_do_teto_comum']} GB: {lista}. Dê mais memória ao processo ou rode um grupo por vez com --so."


def mensagem_da_morte(codigo, argv):
    numero = -codigo if codigo < 0 else codigo - 128
    nome = signal.Signals(numero).name if numero in {s.value for s in signal.Signals} else f"sinal {numero}"
    if numero == signal.SIGKILL:
        return f"conferir: o processo foi morto pelo {nome} (sinal {numero}), quase sempre por falta de memória; nenhuma conferência terminou.{aviso_de_memoria(argv)}"
    return f"conferir: o processo foi interrompido pelo {nome} (sinal {numero}) antes de terminar; nenhuma conferência terminou."


def foi_morto(codigo):
    return codigo < 0 or 129 <= codigo <= 192


def vigiar(argv, correr=subprocess.run, erro=sys.stderr):
    feito = correr([sys.executable, "-m", "scripts.video", *argv], env={**os.environ, ENV: "1"}, check=False)
    codigo = feito.returncode
    pico = resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss / 1024
    if foi_morto(codigo):
        erro.write(mensagem_da_morte(codigo, argv) + f" Pico de memória visto: {pico:.0f} MB.\n")
        return 128 + (-codigo if codigo < 0 else codigo - 128)
    erro.write(f"conferir: pico de memória {pico:.0f} MB\n")
    return codigo
