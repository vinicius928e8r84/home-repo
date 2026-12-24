import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path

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


class Entregue(unittest.TestCase):
    def test_envio_cortado_reprova(self):
        with self.assertRaisesRegex(ErroDeRoteiro, "cortado"):
            entregue.pacote_do_texto(envio(pacote(total=2, notas=[nota(1, "x")])))

    def test_guarda_ao_lado_do_roteiro_e_recusa_o_de_outro(self):
        with tempfile.TemporaryDirectory() as pasta:
            alvo = entregue.guardar(Path(pasta) / "chaleira.md", "Instrução ao agente.\n\n" + envio(pacote(total=1, notas=[nota(1, "x")])))
            self.assertEqual(json.loads(alvo.read_text())["total"], 1)
            self.assertEqual(alvo.with_suffix(".md").read_text(), "# Notas do dono\n")
            with self.assertRaisesRegex(ErroDeRoteiro, "chaleira"):
                entregue.guardar(Path(pasta) / "outro.md", envio(pacote()))


class Comando(unittest.TestCase):
    def rodar(self, *argumentos):
        saida, erro = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(saida), contextlib.redirect_stderr(erro):
            codigo = uso.main([str(a) for a in argumentos])
        return codigo, saida.getvalue(), erro.getvalue()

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


if __name__ == "__main__":
    unittest.main()
