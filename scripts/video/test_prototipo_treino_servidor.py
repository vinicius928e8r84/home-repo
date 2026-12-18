import http.client
import json
import os
import tempfile
import threading
import unittest
from unittest import mock

from scripts.video.prototipo_treino import config, servidor

SOM = bytes(range(256)) * 40


def do_modelo(texto, inicio, tom_st):
    return {"t": texto, "inicio": inicio, "fim": inicio + 0.2, "tom_st": tom_st, "saiu_forte": False, "proeminencia": {"altura": 0.0}}


FRASE = {"id": "c9-p1-f1", "palavras": [do_modelo("the", 0.0, 0.0), do_modelo("Chrome", 0.3, 0.0), do_modelo("extension.", 0.6, 0.0)]}
OUTRA = {"id": "c9-p1-f2", "palavras": [do_modelo("Here", 0.0, 0.0), do_modelo("on", 0.3, 0.0)]}
PONTO = {"id": "c9-p1", "frases": [FRASE, OUTRA]}
DADOS = {"cenas": [{"pontos": [PONTO]}]}
SUAS = [
    {"estado": "clara", "inicio": 0.0, "fim": 0.2, "tom_st": 0.0, "forte": False, "proeminencia": {"altura": 0.0}},
    {"estado": "clara", "inicio": 0.3, "fim": 0.5, "tom_st": 9.0, "forte": False, "proeminencia": {"altura": 0.0}},
    {"estado": "clara", "inicio": 0.6, "fim": 0.8, "tom_st": 0.0, "forte": False, "proeminencia": {"altura": 0.0}},
]
MEDIDA = {"id": "t1", "frase": "c9-p1-f1", "de": 0, "ate": 3, "palavras": SUAS}


class FilaFalsa:
    def __init__(self):
        self.pedidos = []

    def pedir(self, pedido):
        self.pedidos.append(pedido)

    def estado(self, identidade):
        if identidade == "t1":
            return {"estado": "pronto", "resultado": json.loads(json.dumps(MEDIDA))}
        return {"estado": "na fila"} if any(p["id"] == identidade for p in self.pedidos) else None


class Servidor(unittest.TestCase):
    def setUp(self):
        pasta = tempfile.TemporaryDirectory()
        self.addCleanup(pasta.cleanup)
        self.pasta = pasta.name
        remendo = mock.patch.object(config, "PASTA", self.pasta)
        remendo.start()
        self.addCleanup(remendo.stop)
        os.makedirs(os.path.join(self.pasta, "voz"))
        with open(os.path.join(self.pasta, "voz", "c9-p1-f1.mp3"), "wb") as arquivo:
            arquivo.write(SOM)
        with open(os.path.join(self.pasta, "dados.json"), "w", encoding="utf-8") as arquivo:
            json.dump(DADOS, arquivo)
        self.fila = FilaFalsa()
        self.servidor = servidor.criar(0, self.fila)
        threading.Thread(target=self.servidor.serve_forever, daemon=True).start()
        self.addCleanup(self.servidor.server_close)
        self.addCleanup(self.servidor.shutdown)

    def pedir(self, metodo, rota, corpo=None, cabecalhos=None):
        conexao = http.client.HTTPConnection("127.0.0.1", self.servidor.server_address[1], timeout=10)
        self.addCleanup(conexao.close)
        conexao.request(metodo, rota, body=corpo, headers=cabecalhos or {})
        resposta = conexao.getresponse()
        return resposta, resposta.read()

    def json(self, metodo, rota, corpo=None):
        resposta, lido = self.pedir(metodo, rota, corpo)
        return resposta.status, json.loads(lido)

    def test_audio_inteiro_avisa_que_aceita_pedaco(self):
        resposta, corpo = self.pedir("GET", "/voz/c9-p1-f1.mp3")
        self.assertEqual((resposta.status, resposta.getheader("Accept-Ranges"), corpo), (200, "bytes", SOM))

    def test_pedaco_do_audio_volta_206_com_a_faixa(self):
        resposta, corpo = self.pedir("GET", "/voz/c9-p1-f1.mp3", cabecalhos={"Range": "bytes=100-199"})
        self.assertEqual((resposta.status, resposta.getheader("Content-Range")), (206, f"bytes 100-199/{len(SOM)}"))
        self.assertEqual(corpo, SOM[100:200])

    def test_pedaco_aberto_e_pedaco_do_fim(self):
        aberto, corpo_aberto = self.pedir("GET", "/voz/c9-p1-f1.mp3", cabecalhos={"Range": "bytes=10000-"})
        fim, corpo_fim = self.pedir("GET", "/voz/c9-p1-f1.mp3", cabecalhos={"Range": "bytes=-50"})
        self.assertEqual((aberto.status, corpo_aberto), (206, SOM[10000:]))
        self.assertEqual((fim.status, corpo_fim), (206, SOM[-50:]))

    def test_faixa_ilegivel_devolve_o_arquivo_inteiro(self):
        for faixa in ("bytes=abc", "bytes=-", "bytes=300-200", "linhas=1-2"):
            resposta, corpo = self.pedir("GET", "/voz/c9-p1-f1.mp3", cabecalhos={"Range": faixa})
            self.assertEqual((resposta.status, len(corpo)), (200, len(SOM)), faixa)

    def test_head_responde_sem_corpo(self):
        resposta, corpo = self.pedir("HEAD", "/voz/c9-p1-f1.mp3")
        self.assertEqual((resposta.status, resposta.getheader("Content-Length"), corpo), (200, str(len(SOM)), b""))

    def test_paginas_e_modulos_saem_sem_cache(self):
        for rota in ("/", "/web/app.mjs", "/web/a.css", "/web/escuta.mjs", "/dados.json"):
            resposta, corpo = self.pedir("GET", rota)
            self.assertEqual((resposta.status, resposta.getheader("Cache-Control")), (200, "no-store"), rota)
            self.assertTrue(corpo)

    def test_rota_fora_das_pastas_servidas_nao_existe(self):
        for rota in ("/voz/../dados.json", "/web/../config.py", "/tentativas.jsonl", "/voz/outra.mp3", "/gravacoes/x.webm"):
            self.assertEqual(self.json("GET", rota), (404, {"erro": "não existe"}), rota)

    def test_as_variantes_que_sairam_e_o_voto_nao_sao_mais_servidos(self):
        for rota in ("/voto", "/web/b.mjs", "/web/c.mjs", "/web/voto.mjs", "/api/votos", "/capturas/a.png"):
            self.assertEqual(self.json("GET", rota), (404, {"erro": "não existe"}), rota)
        self.assertEqual(self.json("POST", "/api/voto", b'{"variante": "a"}'), (404, {"erro": "não existe"}))

    def test_gravacao_e_guardada_e_entra_na_fila_com_o_trecho(self):
        status, resposta = self.json("POST", "/api/tentativa?frase=c9-p1-f1&de=1&ate=3", b"w" * 4000)
        self.assertEqual(status, 202)
        pedido = self.fila.pedidos[0]
        self.assertEqual((pedido["id"], pedido["faixa"], pedido["frase"]["id"]), (resposta["id"], (1, 3), "c9-p1-f1"))
        self.assertTrue(pedido["id"].endswith("-c9-p1-f1-1-3"))
        with open(pedido["gravacao"], "rb") as arquivo:
            self.assertEqual(arquivo.read(), b"w" * 4000)
        self.assertEqual(self.json("GET", f"/api/tentativa?id={resposta['id']}"), (200, {"estado": "na fila"}))

    def test_sem_trecho_a_gravacao_vale_para_a_frase_inteira(self):
        self.json("POST", "/api/tentativa?frase=c9-p1-f1", b"w" * 4000)
        self.assertEqual(self.fila.pedidos[0]["faixa"], (0, 3))

    def test_gravacao_recusada_diz_por_que(self):
        casos = {
            "/api/tentativa?frase=c1-p1-f1": "ponto ou frase desconhecida", "/api/tentativa?ponto=c1-p1": "ponto ou frase desconhecida",
            "/api/tentativa?frase=c9-p1-f1&de=2&ate=9": "trecho fora da frase", "/api/tentativa?frase=c9-p1-f1&de=x": "trecho fora da frase",
            "/api/tentativa?frase=c9-p1-f1&de=0&ate=1": "gravação vazia", "/api/tentativa?ponto=c9-p1": "gravação vazia",
        }
        for rota, erro in casos.items():
            corpo = b"w" * (10 if erro == "gravação vazia" else 4000)
            self.assertEqual(self.json("POST", rota, corpo), (400, {"erro": erro}), rota)
        self.assertEqual(self.fila.pedidos, [])

    def test_tentativa_desconhecida(self):
        self.assertEqual(self.json("GET", "/api/tentativa?id=nada"), (404, {"erro": "tentativa desconhecida"}))

    def test_gravacao_do_ponto_inteiro_entra_na_fila_com_as_frases_do_ponto(self):
        status, resposta = self.json("POST", "/api/tentativa?ponto=c9-p1", b"w" * 4000)
        pedido = self.fila.pedidos[0]
        self.assertEqual((status, pedido["id"], pedido["ponto"]["id"]), (202, resposta["id"], "c9-p1"))
        self.assertEqual([f["id"] for f in pedido["ponto"]["frases"]], ["c9-p1-f1", "c9-p1-f2"])
        self.assertTrue(pedido["id"].endswith("-c9-p1"))
        self.assertTrue(os.path.exists(pedido["gravacao"]))

    def test_tentativa_pronta_sai_com_a_divergencia_marcada_em_cada_palavra(self):
        status, estado = self.json("GET", "/api/tentativa?id=t1")
        marcas = [p["diverge"] for p in estado["resultado"]["palavras"]]
        self.assertEqual((status, [sorted(m) for m in marcas]), (200, [["tom"], ["tom"], ["tom"]]))
        self.assertEqual((marcas[1]["tom"]["d"], marcas[1]["tom"]["grau"]), (6.0, 2))

    def test_tentativas_guardadas_saem_com_a_divergencia_sem_mudar_o_que_esta_guardado(self):
        with open(os.path.join(self.pasta, "tentativas.jsonl"), "w", encoding="utf-8") as arquivo:
            arquivo.write(json.dumps(MEDIDA) + "\n")
        _, tentativas = self.json("GET", "/api/tentativas")
        self.assertEqual([p["diverge"]["tom"]["grau"] for p in tentativas[0]["palavras"]], [1, 2, 1])
        with open(os.path.join(self.pasta, "tentativas.jsonl"), encoding="utf-8") as arquivo:
            self.assertEqual(json.loads(arquivo.readline()), MEDIDA)


if __name__ == "__main__":
    unittest.main()
