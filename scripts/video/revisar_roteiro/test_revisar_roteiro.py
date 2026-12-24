import contextlib
import http.client
import io
import json
import os
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

from scripts.video.revisar_roteiro import comparar, entregue, gerar, guarda, ler, uso
from scripts.video.revisar_roteiro.exemplo import V1, V2
from scripts.video.revisar_roteiro.ler import ErroDeRoteiro


def pacote(**campos):
    base = {"roteiro": "chaleira.md", "total": 0, "aprovadas": [], "notas": []}
    return {**base, **campos}


def nota(n, texto, cena="the-kettle"):
    return {"n": n, "tipo": "ia", "cena": cena, "titulo": "The kettle", "trecho": texto, "texto": "", "pedacos": [{"texto": texto}]}


def envio(dados):
    return "# Notas do dono\n\n```json\n" + json.dumps(dados) + "\n```\n"


class Ler(unittest.TestCase):
    def test_separa_blocos_cenas_partes_e_traducao(self):
        lido = ler.ler_texto(V1)
        self.assertEqual([b["cenas"] for b in lido["blocos"]], [["the-kettle", "the-timer"], ["the-hose"]])
        self.assertEqual([p["tipo"] for p in lido["cenas"][1]["partes"]], ["fala", "fazer", "ponte"])
        self.assertEqual(lido["cenas"][0]["partes"][1]["itens"][0], {"en": "Look at this kettle.", "pt": "Olha essa chaleira.", "id": "the-kettle/2"})
        self.assertEqual(lido["cenas"][0]["origem"], "caderno, página 3.")

    def test_a_duracao_conta_a_fala_e_a_ponte_e_nao_a_tela(self):
        self.assertEqual(ler.ler_texto(V1)["cenas"][0]["segundos"], round(17 * 60 / ler.PALAVRAS_POR_MINUTO))

    def test_acha_os_campos_em_branco(self):
        self.assertEqual(ler.brancos(ler.ler_texto(V1)["cenas"][1]), ["[minutes]", "[minutes]"])

    def test_o_que_nao_entende_reprova_com_a_linha_em_vez_de_sumir(self):
        for ruim in (V1.replace("**Fazer**", "**Fazendo**"), V1.replace("- Look at", "Look at"), V1.replace("- It whistles", "  *It whistles")):
            with self.assertRaisesRegex(ErroDeRoteiro, r"linha \d+"):
                ler.ler_texto(ruim)


class Comparar(unittest.TestCase):
    def setUp(self):
        self.velho, self.novo = ler.ler_texto(V1), ler.ler_texto(V2)

    def test_so_a_cena_que_mudou_traz_o_antes(self):
        comparar.comparar(self.novo, self.velho)
        self.assertEqual([c["estado"] for c in self.novo["cenas"]], ["mudou", "igual", "igual"])
        mudada = self.novo["cenas"][0]["partes"][1]["itens"][1]
        self.assertEqual(mudada["antes"][0]["en"], "It whistles when the water is ready.")
        self.assertFalse(self.novo["cenas"][0]["reescrita"])

    def test_cena_com_titulo_trocado_continua_sendo_a_mesma(self):
        novo = ler.ler_texto(V1.replace("### The kettle", "### My kettle"))
        self.assertEqual(comparar.comparar(novo, self.velho), [])
        self.assertEqual(novo["cenas"][0]["estado"], "igual")

    def test_cena_que_saiu_e_cena_nova_aparecem(self):
        novo = ler.ler_texto(V1.replace("### The hose", "### The rake").replace("The hose leaks at night.", "Rakes are cheap, buy two."))
        self.assertEqual([c["en"] for c in comparar.comparar(novo, self.velho)], ["The hose"])
        self.assertEqual(novo["cenas"][2]["estado"], "nova")

    def test_cada_nota_volta_com_a_resposta_e_a_ignorada_e_dita(self):
        comparar.comparar(self.novo, self.velho)
        notas = [nota(1, "It whistles"), nota(2, "Look at this")]
        pedidos, aprovadas = comparar.rodada_anterior(self.novo, self.velho, pacote(notas=notas, aprovadas=["the-kettle", "the-timer"]), {"1": "troquei"})
        self.assertEqual([(p["feito"], p["igual"]) for p in pedidos], [("troquei", False), (None, True)])
        self.assertEqual(aprovadas, ["the-timer"])

    def test_resposta_a_nota_que_nao_existe_reprova(self):
        with self.assertRaisesRegex(ErroDeRoteiro, "9"):
            comparar.rodada_anterior(self.novo, self.velho, pacote(), {"9": "x"})

    def test_trecho_escolhido_mudado_reprova(self):
        comparar.escolhidos(self.velho, [{"nome": "chaleira", "frases": ["Look at this kettle.", "It whistles when the water is ready."]}])
        self.assertTrue(self.velho["cenas"][0]["partes"][1]["itens"][1]["escolhido"])
        with self.assertRaisesRegex(ErroDeRoteiro, "chaleira"):
            comparar.escolhidos(self.novo, [{"nome": "chaleira", "frases": ["It whistles when the water is ready."]}])


class Guarda(unittest.TestCase):
    def test_duas_abas_nao_apagam_a_nota_uma_da_outra(self):
        with tempfile.TemporaryDirectory() as pasta:
            guarda.guardar(pasta, "x", {"notas": {"a": {"em": 1, "texto": "velha"}}, "cenas": {}, "enviado": 0})
            guarda.guardar(pasta, "x", {"notas": {"a": {"em": 3, "texto": "nova"}, "b": {"em": 2}}, "cenas": {}, "enviado": 2})
            guarda.guardar(pasta, "x", {"notas": {"a": {"em": 1, "texto": "velha"}}, "cenas": {}, "enviado": 0})
            estado = guarda.ler(pasta, "x")
        self.assertEqual((estado["notas"]["a"]["texto"], sorted(estado["notas"]), estado["enviado"]), ("nova", ["a", "b"], 2))
        self.assertEqual([n["texto"] for n in guarda.pendentes(estado)], ["nova"])

    def pedir(self, corpo, **cabecalhos):
        with tempfile.TemporaryDirectory() as pasta:
            servidor = guarda.servidor("127.0.0.1", 0, pasta)
            threading.Thread(target=servidor.serve_forever, daemon=True).start()
            ligacao = http.client.HTTPConnection("127.0.0.1", servidor.server_port, timeout=3)
            try:
                ligacao.request("POST", "/x", body=corpo, headers=cabecalhos)
                return ligacao.getresponse().status
            finally:
                ligacao.close()
                servidor.shutdown()
                servidor.server_close()

    def test_tamanho_que_nao_e_numero_ou_e_negativo_e_recusado(self):
        for tamanho in ("-1", "abc"):
            with self.subTest(tamanho=tamanho):
                self.assertEqual(self.pedir("{}", **{"Content-Length": tamanho}), 400)

    def test_nota_incompleta_ou_com_hora_absurda_e_recusada(self):
        agora = time.time() * 1000
        boa = {"id": "a", "tipo": "nota", "texto": "", "cena": "x", "titulo": "X", "em": agora, "pedacos": [{"u": "x/1.en", "de": 0, "ate": 1, "texto": "a"}]}
        self.assertEqual(self.pedir(json.dumps({"notas": {"a": boa}, "cenas": {"x": {"ok": True, "sha": "s", "em": agora}}, "enviado": agora})), 200)
        ruins = [{"notas": {"a": {"em": 1}}}, {"notas": {"a": {**boa, "pedacos": [{}]}}}, {"notas": {"a": {**boa, "em": 9e15}}}, {"cenas": {"x": {"em": 1}}}, {"enviado": 9e15}]
        for ruim in ruins:
            with self.subTest(ruim=ruim):
                self.assertEqual(self.pedir(json.dumps(ruim)), 400)

    def test_arquivo_estragado_fica_de_lado_e_a_pagina_volta_a_salvar(self):
        with tempfile.TemporaryDirectory() as pasta:
            (Path(pasta) / "x.json").write_text("{cortado", encoding="utf-8")
            guarda.guardar(pasta, "x", {"notas": {"a": {"em": 1}}})
            self.assertEqual(list(guarda.ler(pasta, "x")["notas"]), ["a"])
            self.assertEqual([p.read_text() for p in Path(pasta).glob("x.estragado-*")], ["{cortado"])


class Entregue(unittest.TestCase):
    def test_nota_que_traz_uma_cerca_de_json_nao_engole_as_outras(self):
        cercada = "veja\n```json\n{}"
        dados = pacote(total=1, notas=[{**nota(1, "x"), "texto": cercada}])
        texto = "# Notas do dono\n\n1. " + cercada + "\n\n" + envio(dados)
        self.assertEqual(entregue.pacote_do_texto(texto), dados)

    def test_envio_cortado_reprova(self):
        with self.assertRaisesRegex(ErroDeRoteiro, "cortado"):
            entregue.pacote_do_texto(envio(pacote(total=2, notas=[nota(1, "x")])))

    def test_guarda_ao_lado_do_roteiro_e_recusa_o_de_outro(self):
        with tempfile.TemporaryDirectory() as pasta:
            for nome in ("chaleira.md", "outro.md"):
                (Path(pasta) / nome).write_text(V1, encoding="utf-8")
            alvo, _ = entregue.guardar(Path(pasta) / "chaleira.md", ["Instrução ao agente.\n\n" + envio(pacote(total=1, notas=[{**nota(1, "x"), "pedacos": []}]))], {})
            self.assertEqual(json.loads(alvo.read_text())["total"], 1)
            self.assertTrue(alvo.with_suffix(".md").read_text().startswith("# Notas do dono"))
            with self.assertRaisesRegex(ErroDeRoteiro, "chaleira"):
                entregue.guardar(Path(pasta) / "outro.md", [envio(pacote())], {})


class ComandoDeTeste(unittest.TestCase):
    def rodar(self, *argumentos):
        saida, erro = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(saida), contextlib.redirect_stderr(erro):
            codigo = uso.main([str(a) for a in argumentos])
        return codigo, saida.getvalue(), erro.getvalue()


class Comando(ComandoDeTeste):
    def test_gera_a_pagina_e_reprova_notas_sem_antes(self):
        with tempfile.TemporaryDirectory() as pasta:
            roteiro = Path(pasta) / "chaleira.md"
            roteiro.write_text(V1.replace("Look at this", "</script> Look at this"), encoding="utf-8")
            codigo, saida, _ = self.rodar(roteiro, "--pasta", pasta, "--sem-abrir")
            html = (Path(pasta) / "index.html").read_text(encoding="utf-8")
            self.assertEqual(codigo, 0)
            self.assertIn("3 cenas em 2 blocos", saida)
            self.assertEqual(html.count("</script>"), 2)
            self.assertEqual(self.rodar(roteiro, "--notas", roteiro, "--pasta", pasta, "--sem-abrir")[0], 2)

    def test_a_chave_e_do_arquivo_e_nao_do_texto(self):
        self.assertEqual(gerar.chave("a/chaleira.md"), gerar.chave("a/../a/chaleira.md"))
        self.assertNotEqual(gerar.chave("a/chaleira.md"), gerar.chave("b/chaleira.md"))


class Uniao(ComandoDeTeste):
    def setUp(self):
        pasta = tempfile.TemporaryDirectory()
        self.addCleanup(pasta.cleanup)
        self.pasta = Path(pasta.name)
        self.roteiro = self.pasta / "chaleira.md"
        self.roteiro.write_text(V1, encoding="utf-8")
        troca = mock.patch.dict(os.environ, {"LAVISH_AXI_STATE_DIR": pasta.name, "ROTEIRO_GUARDA_PASTA": str(self.pasta / "guarda")})
        troca.start()
        self.addCleanup(troca.stop)

    def nota(self, texto, frase=2, **campos):
        dita = {2: "Look at this kettle.", 3: "It whistles when the water is ready."}[frase]
        return {"tipo": "nota", "cena": "the-kettle", "titulo": "The kettle", "texto": texto, "pedacos": [{"u": f"the-kettle/{frase}.en", "de": 0, "ate": len(dita), "texto": dita}], **campos}

    def no_lavish(self, *envios):
        prompts = [{"tag": "script-review", "prompt": envio(pacote(total=len(notas), notas=[{"n": i, **n} for i, n in enumerate(notas, 1)], aprovadas=aprovadas))} for notas, aprovadas in envios]
        estado = {"sessions": {"s": {"file": str(self.pasta / "index.html"), "prompts": prompts}}}
        (self.pasta / "state.json").write_text(json.dumps(estado), encoding="utf-8")

    def no_disco(self, notas, cenas=None):
        guarda.guardar(self.pasta / "guarda", gerar.chave(self.roteiro), {"notas": {n["id"]: n for n in notas}, "cenas": cenas or {}, "enviado": 0})

    def guardar(self):
        codigo, saida, erro = self.rodar(self.roteiro, "--pasta", self.pasta, "--guardar")
        self.assertEqual((codigo, erro), (0, ""))
        return json.loads((self.pasta / "notas-chaleira.json").read_text(encoding="utf-8")), saida

    def test_junta_todos_os_envios_e_o_disco(self):
        self.no_lavish(([self.nota("primeiro")], ["the-timer"]), ([self.nota("segundo", 3)], []))
        self.no_disco([self.nota("só no disco", id="a", em=1, tipo="ia"), self.nota("segundo", 3, id="b", em=2)])
        dados, saida = self.guardar()
        self.assertEqual([(n["n"], n["texto"]) for n in dados["notas"]], [(1, "só no disco"), (2, "primeiro"), (3, "segundo")])
        self.assertEqual((dados["total"], dados["aprovadas"]), (3, ["the-timer"]))
        self.assertIn("2 envios (1 + 1 notas); guarda-notas: 2 notas e 0 apagadas; juntas: 3", saida)
        escrito = (self.pasta / "notas-chaleira.md").read_text(encoding="utf-8")
        self.assertTrue(all(t in escrito for t in ("primeiro", "só no disco", "segundo")))

    def test_o_disco_manda_no_texto_novo_e_no_que_foi_apagado(self):
        self.no_lavish(([self.nota("velho"), self.nota("apagada", 3)], ["the-hose"]))
        self.no_disco([self.nota("novo", id="a", em=5), self.nota("apagada", 3, id="b", em=6, apagada=True)], {"the-hose": {"ok": False, "sha": "x", "em": 7}})
        dados, saida = self.guardar()
        self.assertEqual(([n["texto"] for n in dados["notas"]], dados["aprovadas"]), (["novo"], []))
        self.assertIn('"velho"', saida)

    def test_com_id_vale_a_versao_mais_nova_de_qualquer_lado(self):
        self.no_lavish(([self.nota("editada no envio", id="a", em=9)], []))
        self.no_disco([self.nota("antiga", id="a", em=5)])
        self.assertEqual([n["texto"] for n in self.guardar()[0]["notas"]], ["editada no envio"])

    def test_o_envio_ja_guardado_continua_na_uniao_depois_do_poll(self):
        self.no_lavish(([self.nota("primeiro")], []))
        self.guardar()
        self.no_lavish(([self.nota("segundo", 3)], []))
        self.assertEqual([n["texto"] for n in self.guardar()[0]["notas"]], ["primeiro", "segundo"])

    def test_nota_do_disco_com_trecho_que_mudou_vai_marcada(self):
        self.no_lavish(([], []))
        self.no_disco([self.nota("x", 3, id="a", em=1), self.nota("y", 2, id="b", em=2)])
        self.roteiro.write_text(V2, encoding="utf-8")
        self.assertEqual([(n["texto"], n["trecho_mudou"]) for n in self.guardar()[0]["notas"]], [("x", True), ("y", False)])

    def test_nota_do_disco_nao_gruda_em_outra_frase_com_a_mesma_palavra(self):
        self.no_lavish(([], []))
        kettle = {"u": "the-kettle/2.en", "de": 13, "ate": 19, "texto": "kettle", "frase": "Look at this kettle."}
        self.no_disco([self.nota("x", id="a", em=1, pedacos=[kettle]), self.nota("y", id="b", em=2, pedacos=[{k: v for k, v in kettle.items() if k != "frase"}])])
        self.roteiro.write_text(V1.replace("Look at this kettle.", "Look at this.").replace("I never burn my tea anymore.", "Hug my other kettle."), encoding="utf-8")
        self.assertEqual([(n["trecho_mudou"], n["frases"]) for n in self.guardar()[0]["notas"]], [(True, ["Look at this kettle."]), (True, [])])


if __name__ == "__main__":
    unittest.main()
