import math
import os
import struct
import wave

TAXA = 16000
PALAVRAS = "one two three four five six seven eight nine ten".split()


def tom(frequencia, duracao, volume):
    return [int(volume * math.sin(2 * math.pi * frequencia * i / TAXA)) for i in range(int(duracao * TAXA))]


def silencio(duracao):
    return [0] * int(duracao * TAXA)


def gravar_wav(caminho, amostras):
    with wave.open(caminho, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(TAXA)
        w.writeframes(b"".join(struct.pack("<h", a) for a in amostras))


def falar(palavras, destino, vale=0.1, volume=9000):
    amostras, marcas, t = silencio(0.2), [], 0.2
    for palavra in palavras:
        duracao = 0.3
        amostras += tom(180, duracao, volume)
        marcas.append((palavra, t, t + duracao))
        t += duracao
        amostras += silencio(vale)
        t += vale
    amostras += silencio(0.2)
    os.makedirs(os.path.dirname(destino), exist_ok=True)
    gravar_wav(destino, amostras)
    return marcas


def sintetizar_falso(texto, jeito, destino):
    return falar(texto.replace(".", "").replace(",", "").split(), destino, volume={"neutra": 6000, "enfatica": 12000, "emotiva": 9000}[jeito])


def mapa_de_fala():
    return [{"cena": 1, "pontos": [{"titulo": "p", "ideia": "uma ideia", "modelo": ["One two three four.", "Five six seven eight."], "ponte": "", "precisa": True}]}]


def prosodia_do_mapa():
    return [
        {"frase": "One two three four.", "forte": ["three"], "blocos": ["One two", "three four."], "entonacao": "sobe", "intencao": "x"},
        {"frase": "Five six seven eight.", "forte": ["eight"], "blocos": ["Five six", "seven eight."], "entonacao": "desce", "intencao": "x"},
    ]
