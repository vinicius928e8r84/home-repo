import contextlib
import http.client
import io
import json
import tempfile
import threading
import types
import unittest
from pathlib import Path
from unittest import mock

from scripts.video.revisar_roteiro import mudou
from scripts.video.revisar_roteiro import mudou_servidor as servidor
from scripts.video.revisar_roteiro.exemplo import V1, V2
from scripts.video.revisar_roteiro.ler import ErroDeRoteiro

MUDOU = """# O que mudou

## Perguntas que só você responde

1. **Trocar o bule?** Recomendo que sim.

## Notas por cena

| cena | nota | como ficou |
|---|---|---|
| 1 | Cortar o apito (1 e 2) | Saiu |
| 2 | Falar do relógio (3) | Ficou igual |

## O que foi além das notas

- Uma linha.
  - Outra dentro.
"""
PERGUNTA = {"id": "bule", "pergunta": "Trocar o bule?", "motivo": "Vaza.", "mostra": [], "opcoes": [{"nome": "Sim", "recomendada": True}, {"nome": "Não"}]}
ONDE = {"1": {"itens": ["the-kettle/3"]}, "3": {"itens": ["the-timer/1"], "resposta": "Porque sim."}}


def guardada(tipo, texto="", **mais):
    return {"tipo": tipo, "texto": texto, "pedacos": [{"texto": "a kettle"}], **mais}


class Montar(unittest.TestCase):
    def setUp(self):
        self.pasta = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.notas = {"a": guardada("cortar"), "x": guardada("nota", "apagada", apagada=True), "b": guardada("nota", "corta"), "c": guardada("diria", "relógio")}

    def montar(self, texto=MUDOU, **ajuste):
        conteudo = {"roteiro": V2, "antes": V1, "mudou": texto, "notas": json.dumps({"notas": self.notas}), "ajuste": json.dumps({"perguntas": [PERGUNTA], "onde": ONDE, **ajuste})}
        for nome, dado in conteudo.items():
            (self.pasta / nome).write_text(dado, encoding="utf-8")
        return mudou.montar({nome: self.pasta / nome for nome in conteudo}, "http://antes")

    def test_cada_nota_fica_ao_lado_do_trecho_novo_e_a_apagada_nao_conta(self):
        um, dois = self.montar()["cartoes"]
        self.assertEqual([(n["n"], n["texto"]) for n in um["notas"]], [(1, ""), (2, "corta")])
        self.assertEqual((um["pedido"], um["mudou"], um["cena"], um["itens"]), ("Cortar o apito", "Saiu", "the-kettle", ["the-kettle/3"]))
        self.assertEqual((dois["notas"][0]["n"], dois["cena"], dois["resposta"]), (3, "the-timer", "Porque sim."))

    def test_diz_o_que_mudou_sem_nota_e_o_que_foi_alem(self):
        self.assertEqual(self.montar()["sem_nota"], [])
        self.assertEqual(self.montar()["alem"], [{"nivel": 1, "texto": "Uma linha."}, {"nivel": 2, "texto": "Outra dentro."}])
        so_o_relogio = {"1": {"itens": ["the-timer/1"]}, "3": {"itens": ["the-timer/1"]}}
        self.assertEqual(self.montar(onde=so_o_relogio)["sem_nota"], ["the-kettle"])

    def test_faixa_de_numeros(self):
        self.assertEqual(mudou.numeros("Cortar (1 a 3, 5 e 7)"), ([1, 2, 3, 5, 7], "Cortar"))

    def test_recusa_nota_esquecida_repetida_ou_sem_trecho(self):
        for texto, onde in ((MUDOU.replace("(1 e 2)", "(1)"), ONDE), (MUDOU.replace("(3)", "(2 e 3)"), ONDE), (MUDOU.replace("(1 e 2)", ""), ONDE),
                            (MUDOU, {"1": ONDE["1"]}), (MUDOU, {**ONDE, "3": {"itens": ["the-timer/99"]}})):
            with self.subTest(texto=texto[150:260], onde=onde), self.assertRaises(ErroDeRoteiro):
                self.montar(texto, onde=onde)

    def test_recusa_a_mesma_nota_em_duas_linhas(self):
        with self.assertRaisesRegex(ErroDeRoteiro, "repetida"):
            self.montar(MUDOU.replace("(3)", "(3 e 2)"))

    def test_recusa_pergunta_esquecida_ou_sem_uma_recomendacao(self):
        sem = {**PERGUNTA, "opcoes": [{"nome": "Sim"}, {"nome": "Não"}]}
        for perguntas in ([], [sem], [{**PERGUNTA, "opcoes": [{"nome": "A", "recomendada": True}] * 2}], *([{k: v for k, v in PERGUNTA.items() if k != falta}] for falta in ("id", "motivo", "mostra"))):
            with self.subTest(perguntas=perguntas), self.assertRaises(ErroDeRoteiro):
                self.montar(perguntas=perguntas)

    def test_o_comando_grava_os_dados(self):
        self.montar()
        argumentos = [p for n in ("roteiro", "antes", "mudou", "notas", "ajuste") for p in ("--" + n, str(self.pasta / n))]
        fim = ["--pasta", str(self.pasta / "saida"), "--anterior", "http://antes"]
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(mudou.main([*argumentos, *fim]), 0)
        self.assertEqual(json.loads((self.pasta / "saida" / "dados.json").read_text(encoding="utf-8"))["anterior"], "http://antes")
        (self.pasta / "ajuste").write_text(json.dumps({"perguntas": [], "onde": ONDE}), encoding="utf-8")
        with contextlib.redirect_stderr(io.StringIO()) as erro:
            self.assertEqual(mudou.main([*argumentos, *fim]), 1)
        self.assertIn("1 perguntas", erro.getvalue())


def nota(em, texto="oi", **mais):
    return {"em": em, "texto": texto, "alvo": "the-kettle/2", "trecho": "Look", **mais}


class Guardar(unittest.TestCase):
    def setUp(self):
        self.caderno = servidor.Caderno(self.enterContext(tempfile.TemporaryDirectory()))
        self.hora = 1_000_000_000_000
        self.enterContext(mock.patch.object(servidor, "agora", lambda: self.hora))
        self.saiu = []

    def avisar(self):
        self.saiu.clear()
        servidor.avisar(self.caderno, self.saiu.append)
        return self.saiu

    def test_vale_a_mais_nova_e_nada_do_outro_aparelho_some(self):
        self.caderno.guardar({"notas": {"a": nota(5, "nova"), "b": nota(1, "só aqui")}})
        junto = self.caderno.guardar({"notas": {"a": nota(4, "velha"), "c": nota(2)}})
        self.assertEqual({k: n["texto"] for k, n in junto["notas"].items()}, {"a": "nova", "b": "só aqui", "c": "oi"})
        self.assertEqual(servidor.Caderno(self.caderno.pasta).ler(), junto)

    def test_no_empate_de_hora_fica_a_que_ja_estava(self):
        self.caderno.guardar({"notas": {"a": nota(5, "primeira")}})
        self.assertEqual(self.caderno.guardar({"notas": {"a": nota(5, "segunda")}})["notas"]["a"]["texto"], "primeira")

    def test_o_arquivo_legivel_diz_que_falta_imagem(self):
        for falta in (True, False):
            self.caderno.guardar({"notas": {"a": nota(1 + (not falta), "", faltaImagem=falta)}})
            self.assertEqual("ainda não chegou" in (self.caderno.pasta / "notas-do-dono-v3.md").read_text(encoding="utf-8"), falta)

    def test_o_arquivo_legivel_traz_resposta_e_nota_viva(self):
        self.caderno.guardar({"notas": {"a": nota(1, "gostei\npouco", imagens=["f1"]), "b": nota(1, "some", apagada=True)}, "respostas": {"q": {"em": 1, "pergunta": "Trocar?", "opcao": "Sim", "texto": "logo"}}})
        texto = (self.caderno.pasta / "notas-do-dono-v3.md").read_text(encoding="utf-8")
        self.assertIn("**Trocar?** Sim / logo", texto)
        self.assertIn("gostei pouco\n  imagem: f1", texto)
        self.assertNotIn("some", texto)

    def test_encerrar_avisa_na_hora_e_uma_vez_so(self):
        self.caderno.guardar({"notas": {"a": nota(1)}}, encerrado=self.hora)
        self.assertIn("encerrou a revisão do roteiro v3: 1 notas", self.avisar()[0])
        self.hora += servidor.QUIETO_MS * 3
        self.assertEqual(self.avisar(), [])
        self.caderno.guardar({}, encerrado=self.hora)
        self.assertEqual(len(self.avisar()), 1)

    def test_quem_para_sem_encerrar_e_avisado_depois_do_silencio(self):
        self.caderno.guardar({"notas": {"a": nota(1)}})
        self.hora += servidor.QUIETO_MS
        self.assertEqual(self.avisar(), [])
        self.hora += 1
        self.assertIn("sem encerrar", self.avisar()[0])

    def test_aviso_que_falhou_fica_para_a_proxima_volta(self):
        self.caderno.guardar({"notas": {"a": nota(1)}}, encerrado=self.hora)
        with self.assertRaises(RuntimeError):
            servidor.avisar(self.caderno, mock.Mock(side_effect=RuntimeError))
        self.assertEqual(len(self.avisar()), 1)

    def test_nota_que_chega_durante_o_aviso_ganha_outro(self):
        self.caderno.guardar({"notas": {"a": nota(1)}}, encerrado=self.hora)

        def chega_outra(_):
            self.hora += 1
            self.caderno.guardar({"notas": {"b": nota(1)}})

        servidor.avisar(self.caderno, chega_outra)
        self.hora += servidor.QUIETO_MS + 1
        self.assertIn("2 notas", self.avisar()[0])

    def test_avisar_nao_conta_como_mexer(self):
        self.caderno.guardar({"notas": {"a": nota(1)}}, encerrado=self.hora)
        mexido = self.caderno.ler()["mexido"]
        self.hora += 5
        self.avisar()
        self.assertEqual(self.caderno.ler()["mexido"], mexido)

    def test_recusa_estado_estranho(self):
        for ruim in ([], {"notas": []}, {"notas": {"a": "x"}}, {"notas": {"a": nota(0)}}, {"notas": {"a": nota(True)}}, {"notas": {"a": nota(self.hora * 2)}},
                     {"notas": {"a": nota(1, "x" * 5001)}}, {"notas": {"a": nota(1, imagens="x")}}, {"respostas": {"k" * 201: nota(1)}}):
            with self.subTest(ruim=str(ruim)[:60]):
                self.assertFalse(servidor.valido(ruim))
        self.assertTrue(servidor.valido({"notas": {"a": nota(self.hora)}, "respostas": {}}))


class Recusa(Exception):
    def __init__(self, texto, codigo=409):
        super().__init__(texto)
        self.codigo = codigo


def da_casa(h, origens):
    if h.command == "POST" and h.headers.get("Origin") not in origens:
        raise Recusa("origem", 403)


def so_o_dono(h):
    if h.headers.get("Dono") != "sim":
        raise Recusa("não é o dono", 403)


class Servir(unittest.TestCase):
    def setUp(self):
        self.pasta = Path(self.enterContext(tempfile.TemporaryDirectory()))
        (self.pasta / "dados.json").write_text("{}", encoding="utf-8")
        conversa = types.SimpleNamespace(Recusa=Recusa, da_casa=da_casa, dono=so_o_dono, atender=lambda h, o: False, corpo_json=lambda h, t: json.loads(h.rfile.read(int(h.headers["Content-Length"]))),
                                         anexo=types.SimpleNamespace(caminho=lambda i: None))
        self.servidor = servidor.montar(0, self.pasta, ["https://casa"], conversa)
        threading.Thread(target=self.servidor.serve_forever, daemon=True).start()
        self.addCleanup(self.servidor.server_close)
        self.addCleanup(self.servidor.shutdown)

    def pedir(self, metodo, caminho, corpo=None, **cabecalhos):
        c = http.client.HTTPConnection("127.0.0.1", self.servidor.server_port, timeout=5)
        self.addCleanup(c.close)
        c.request(metodo, caminho, None if corpo is None else json.dumps(corpo), {"Origin": "https://casa", "Dono": "sim", **cabecalhos})
        r = c.getresponse()
        return r.status, r.read()

    def test_a_pagina_abre_e_o_resto_da_pasta_nao(self):
        for caminho in ("/", "/pagina.mjs", "/estilo.css", "/dados.json", "/letra.ttf"):
            self.assertEqual(self.pedir("GET", caminho)[0], 200, caminho)
        for caminho in ("/estado.json", "/notas-do-dono-v3.md", "/../mudou.py", "/nada"):
            self.assertEqual(self.pedir("GET", caminho)[0], 404, caminho)

    def test_so_o_dono_le_e_grava_e_so_da_propria_pagina(self):
        envio = {"notas": {"a": nota(1)}}
        self.assertEqual(self.pedir("GET", "/api/estado", Dono="não")[0], 403)
        self.assertEqual(self.pedir("POST", "/api/estado", envio, Dono="não")[0], 403)
        self.assertEqual(self.pedir("POST", "/api/estado", envio, Origin="https://fora")[0], 403)
        self.assertFalse((self.pasta / "estado.json").exists())
        self.assertEqual(self.pedir("POST", "/api/estado", envio)[0], 200)
        self.assertEqual(json.loads(self.pedir("GET", "/api/estado")[1])["notas"]["a"]["texto"], "oi")

    def test_encerrar_marca_e_acorda_o_aviso(self):
        self.pedir("POST", "/api/estado", {})
        self.assertNotIn("encerrado", self.servidor.caderno.ler())
        self.assertFalse((self.pasta / "encerrado.txt").exists())
        self.servidor.acordar.clear()
        self.assertEqual(self.pedir("POST", "/api/encerrar", {})[0], 200)
        self.assertGreater(self.servidor.caderno.ler()["encerrado"], 0)
        self.assertTrue(self.servidor.acordar.is_set())
        self.assertTrue((self.pasta / "encerrado.txt").exists())

    def test_nao_diz_que_guardou_quando_nao_guardou(self):
        with mock.patch.object(servidor.Caderno, "escrever", side_effect=OSError):
            codigo, corpo = self.pedir("POST", "/api/encerrar", {"notas": {"a": nota(1)}})
        self.assertEqual((codigo, json.loads(corpo)["ok"]), (500, False))
        self.assertEqual(self.pedir("POST", "/api/estado", {"notas": 3})[0], 400)
        self.assertEqual(self.pedir("POST", "/api/outra", {})[0], 404)


if __name__ == "__main__":
    unittest.main()
