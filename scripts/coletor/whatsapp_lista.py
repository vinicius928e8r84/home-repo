import unicodedata
from bisect import bisect_left
from collections import defaultdict
from datetime import timedelta

from scripts.coletor import whatsapp
from scripts.coletor.filtro import dobrar
from scripts.coletor.guarda import momento

ABERTA, INTIMA, PARADA = range(3)
MARCAS = {"intima": INTIMA, "intimo": INTIMA}
PERTO = timedelta(minutes=10)


def _numeradas(caminho):
    texto = caminho.read_text(encoding="utf-8-sig") if caminho.exists() else ""
    return [(numero, linha.strip()) for numero, linha in enumerate(texto.splitlines(), 1) if linha.strip()]


def linhas(caminho):
    return [linha for _, linha in _numeradas(caminho)]


def nome_de_arquivo(texto):
    return unicodedata.normalize("NFC", texto.strip())


def _ler(linha):
    arquivo, _, resto = linha.partition("=")
    conversa, barra, marca = (dobrar(parte).strip() for parte in resto.partition("|"))
    estado = MARCAS.get(marca, PARADA) if barra else ABERTA
    if not arquivo.strip() or not conversa or "intim" in conversa:
        estado = PARADA
    return nome_de_arquivo(arquivo), conversa, estado


class Lista:
    def __init__(self, caminho):
        self.arquivos, self.estados, self.linhas_ruins = {}, {}, []
        try:
            numeradas, self.legivel = _numeradas(caminho), True
        except UnicodeDecodeError:
            numeradas, self.legivel = [], False
        for numero, linha in numeradas:
            arquivo, conversa, estado = _ler(linha)
            if self.arquivos.get(arquivo, conversa) != conversa:
                self._marcar(self.arquivos[arquivo], PARADA)
                estado = PARADA
            self.arquivos[arquivo] = conversa
            self._marcar(conversa, estado)
            if estado == PARADA:
                self.linhas_ruins.append(numero)

    def certa(self):
        return self.legivel and not self.linhas_ruins

    def _marcar(self, conversa, estado):
        codigo = whatsapp.codigo(conversa)
        self.estados[codigo] = max(estado, self.estados.get(codigo, ABERTA))

    def conversa_do(self, arquivo):
        return self.arquivos.get(nome_de_arquivo(arquivo))

    def pode_ler(self, arquivo):
        conversa = self.conversa_do(arquivo)
        return conversa is not None and self.estados[whatsapp.codigo(conversa)] != PARADA

    def avisos(self, registros):
        if not self.legivel:
            yield "conversas.txt não está em UTF-8: nenhuma conversa entra no dia até salvar de novo em UTF-8"
            return
        if self.linhas_ruins:
            quais = ", ".join(map(str, self.linhas_ruins))
            yield f"conversa parada, fora do dia até corrigir conversas.txt (linha {quais}): use “arquivo = conversa” ou “arquivo = conversa | intima”"
        guardadas = {registro["conversa"] for registro in registros if registro["fonte"] == "whatsapp"}
        if saiu := len(guardadas - self.estados.keys()):
            yield f"{saiu} conversas guardadas não estão mais em conversas.txt: ficam só no bruto"

    def decidir(self, registros):
        for registro in registros:
            if registro["fonte"] != "whatsapp":
                yield registro
                continue
            estado = self.estados.get(registro["conversa"], PARADA)
            if estado != PARADA:
                yield {**registro, "intima": estado == INTIMA}


def com_os_vizinhos(registros):
    registros = list(registros)
    intimos = defaultdict(list)
    for registro in registros:
        if registro["fonte"] == "whatsapp" and registro.get("intimo"):
            intimos[registro["conversa"]].append(momento(registro["data"]))
    for registro in registros:
        if registro["fonte"] == "whatsapp" and not registro.get("intimo"):
            quando, horas = momento(registro["data"]), intimos[registro["conversa"]]
            posicao = bisect_left(horas, quando - PERTO)
            if posicao < len(horas) and horas[posicao] <= quando + PERTO:
                registro = {**registro, "intimo": ["perto de assunto íntimo"]}
        yield registro
