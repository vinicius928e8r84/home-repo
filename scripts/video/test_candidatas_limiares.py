import json
import os
import tempfile
import unittest

from scripts.video import (
    candidatas,
    candidatas_divisao,
    candidatas_limiares,
    candidatas_texto,
    folhas,
)

FRASES = [
    {"id": 1, "cena": 1, "titulo": "Abertura", "frase": "Everybody talks about software factories."},
    {"id": 2, "cena": 1, "titulo": "Prompt", "frase": "The prompt is not the factory, the repo is."},
    {"id": 3, "cena": 2, "titulo": "Freios", "frase": "Brakes keep the garbage out of the repository."},
]
ABERTURA = "everybody talks about software factories"
PROMPT = "the prompt is not the factory the repo is"
FREIOS = "brakes keep the garbage out of the repository"


def fala(texto, inicio, passo=0.3):
    return [
        {"inicio": inicio + i * passo, "fim": inicio + i * passo + 0.25, "palavra": palavra, "certeza": 0.9}
        for i, palavra in enumerate(texto.split())
    ]


def vocabulario():
    return candidatas_texto.Vocabulario([f["frase"] for f in FRASES])


def tentativas(palavras):
    cenas = candidatas.encontrar(FRASES, palavras, None)["cenas"]
    return {c["id"]: c["tentativas"] for c in cenas}


class Numero(unittest.TestCase):
    def test_inteiros_com_zero_no_fim_nao_perdem_digito(self):
        self.assertEqual(folhas.numero(0, 0), "0")
        self.assertEqual(folhas.numero(10, 0), "10")
        self.assertEqual(folhas.numero(110, 0), "110")
        self.assertEqual(folhas.numero(130, 0), "130")
        self.assertEqual(folhas.numero(200, 0), "200")
        self.assertEqual(folhas.numero(7, 0), "7")

    def test_decimais_perdem_so_o_zero_depois_da_virgula(self):
        self.assertEqual(folhas.numero(8.2), "8.2")
        self.assertEqual(folhas.numero(0.0), "0")
        self.assertEqual(folhas.numero(100.0), "100")
        self.assertEqual(folhas.numero(16.25, 2), "16.25")
        self.assertEqual(folhas.numero(None), "sem medida")

    def test_rotulo_escreve_os_numeros_inteiros_inteiros(self):
        medidas = {"palavras": 130, "ppm": 110, "recomecos": 0.0, "pausas_05": 0, "clareza_pct": 10.0, "gramatica": 0.0, "trocas": {"por_mil": 0.0}}
        tentativa = {"letra": "A", "inicio": 1.0, "fim": 5.0, "cobertura_pct": 100, "completa": True, "medidas": medidas}
        rotulo = folhas.rotulo_da_tentativa(tentativa)
        self.assertIn("130 palavras  |  110 ppm", rotulo)
        self.assertIn("recomeços 0 por min", rotulo)
        self.assertIn("pausas 0,5 s 0  |", rotulo)
        self.assertIn("clareza 10 pct", rotulo)


class FrasesColadas(unittest.TestCase):
    def test_duas_frases_sem_pausa_viram_uma_tentativa_de_cada(self):
        palavras = fala(ABERTURA + " " + FREIOS, 10.0)
        achadas = tentativas(palavras)
        self.assertEqual([len(achadas[i]) for i in (1, 2, 3)], [1, 0, 1])
        primeira, segunda = achadas[1][0], achadas[3][0]
        self.assertTrue(primeira["completa"] and segunda["completa"])
        self.assertAlmostEqual(primeira["inicio"], 10.0)
        self.assertAlmostEqual(primeira["fim"], palavras[4]["fim"])
        self.assertAlmostEqual(segunda["inicio"], palavras[5]["inicio"])
        self.assertAlmostEqual(segunda["fim"], palavras[-1]["fim"])
        self.assertNotIn("brakes", primeira["texto_transcrito"])

    def test_frase_vizinha_antes_da_principal_tambem_se_separa(self):
        achadas = tentativas(fala(FREIOS + " " + ABERTURA, 3.0))
        self.assertEqual([len(achadas[i]) for i in (1, 2, 3)], [1, 0, 1])
        self.assertLess(achadas[3][0]["fim"], achadas[1][0]["inicio"])

    def test_tres_frases_coladas_viram_tres_tentativas(self):
        achadas = tentativas(fala(ABERTURA + " " + PROMPT + " " + FREIOS, 3.0))
        self.assertEqual([len(achadas[i]) for i in (1, 2, 3)], [1, 1, 1])
        self.assertLess(achadas[1][0]["fim"], achadas[2][0]["inicio"])
        self.assertLess(achadas[2][0]["fim"], achadas[3][0]["inicio"])

    def test_vizinha_que_nao_fechou_fica_na_tentativa_da_principal(self):
        achadas = tentativas(fala(ABERTURA + " brakes keep the", 3.0))
        self.assertEqual([len(achadas[i]) for i in (1, 2, 3)], [1, 0, 0])
        self.assertIn("brakes keep the", achadas[1][0]["texto_transcrito"])

    def test_vizinha_com_cobertura_boa_mas_sem_o_fim_dito_nao_se_separa(self):
        palavras = fala(ABERTURA + " brakes keep garbage", 3.0)
        achadas = tentativas(palavras)
        self.assertEqual([len(achadas[i]) for i in (1, 2, 3)], [1, 0, 0])
        self.assertIn("brakes keep garbage", achadas[1][0]["texto_transcrito"])
        vocab = vocabulario()
        ditas = vocab.formas_ditas(fala("brakes keep garbage", 0.0))
        self.assertGreater(candidatas_texto.cobertura(vocab, vocab.frases[2], ditas), 0.4)
        self.assertFalse(candidatas_texto.fecha_a_frase(vocab.frases[2], ditas))

    def test_a_mesma_frase_dita_de_novo_sem_pausa_continua_uma_tentativa(self):
        achadas = tentativas(fala(ABERTURA + " " + ABERTURA, 3.0))
        self.assertEqual([len(achadas[i]) for i in (1, 2, 3)], [1, 0, 0])

    def test_o_corte_cai_no_fim_da_ultima_palavra_e_no_comeco_da_primeira_da_seguinte(self):
        palavras = fala(ABERTURA + " " + FREIOS, 0.0)
        pedacos = candidatas_divisao.dividir(vocabulario(), palavras)
        self.assertEqual([(f, len(p)) for f, p in pedacos], [(0, 5), (2, 8)])
        self.assertEqual(pedacos[0][1][-1]["palavra"], "factories")
        self.assertEqual(pedacos[1][1][0]["palavra"], "brakes")


class LimiaresDocumentados(unittest.TestCase):
    def test_todo_numero_tem_descricao_e_esta_na_saida(self):
        todos = candidatas_limiares.todos()
        self.assertEqual(set(todos), set(candidatas_limiares.DESCRICAO))
        self.assertTrue(all(len(texto) > 20 for texto in candidatas_limiares.DESCRICAO.values()))
        saida = candidatas.encontrar(FRASES, [], None)
        self.assertEqual(saida["limiares"], todos)
        with tempfile.TemporaryDirectory() as pasta:
            destino = os.path.join(pasta, "c.json")
            candidatas.escrever(saida, destino)
            with open(destino, encoding="utf-8") as arquivo:
                self.assertEqual(json.load(arquivo)["limiares"]["PAUSA_S"], todos["PAUSA_S"])


class PausaS(unittest.TestCase):
    def test_pausa_menor_que_0_7_mantem_o_trecho_e_maior_separa(self):
        juntas = fala("one two", 0.0) + [{"inicio": 0.95, "fim": 1.2, "palavra": "three", "certeza": 0.9}]
        separadas = fala("one two", 0.0) + [{"inicio": 1.45, "fim": 1.7, "palavra": "three", "certeza": 0.9}]
        self.assertEqual([len(t) for t in candidatas.trechos_de_fala(juntas)], [3])
        self.assertEqual([len(t) for t in candidatas.trechos_de_fala(separadas)], [2, 1])


class Aceitacao(unittest.TestCase):
    def frase_de(self, formas):
        return candidatas_divisao.melhor_frase(vocabulario(), formas)

    def test_trecho_com_pouco_texto_igual_nao_e_da_frase(self):
        self.assertIsNone(self.frase_de(["garbage", "zebra", "yellow", "purple", "tomorrow"]))
        self.assertIsNone(self.frase_de(["garbage", "repository", "zebra", "yellow", "purple"]))

    def test_trecho_com_metade_de_texto_igual_e_da_frase(self):
        self.assertEqual(self.frase_de(["garbage", "repository", "zebra", "yellow"]), 2)


class CoberturaMinima(unittest.TestCase):
    def test_tentativa_que_disse_menos_de_40_pct_da_frase_nao_entra(self):
        self.assertEqual(len(tentativas(fala("brakes keep", 3.0))[3]), 0)

    def test_tentativa_com_mais_da_metade_entra(self):
        achadas = tentativas(fala("brakes keep garbage", 3.0))[3]
        self.assertEqual(len(achadas), 1)
        self.assertEqual(achadas[0]["cobertura_pct"], 56)
        self.assertEqual(len(tentativas(fala("garbage out of the repository", 3.0))[3]), 1)


class CompletaPct(unittest.TestCase):
    def test_fim_dito_com_60_pct_das_palavras_nao_e_completa(self):
        achada = tentativas(fala("garbage out of the repository", 3.0))[3][0]
        self.assertEqual(achada["cobertura_pct"], 60)
        self.assertFalse(achada["completa"])

    def test_fim_dito_com_80_pct_das_palavras_e_completa(self):
        achada = tentativas(fala("keep the garbage out of the repository", 3.0))[3][0]
        self.assertEqual(achada["cobertura_pct"], 81)
        self.assertTrue(achada["completa"])

    def test_o_folhas_usa_a_mesma_regra(self):
        vocab = vocabulario()
        pct, completa = folhas.completude(vocab, vocab.frases[2], fala("garbage out of the repository", 0.0))
        self.assertEqual((pct, completa), (60, False))
        pct, completa = folhas.completude(vocab, vocab.frases[2], fala("keep the garbage out of the repository", 0.0))
        self.assertEqual((pct, completa), (81, True))


class SilencioS(unittest.TestCase):
    def test_metades_da_mesma_frase_ate_10_s_de_distancia_sao_uma_tentativa(self):
        palavras = fala("brakes keep the garbage", 0.0) + fala("out of the repository", 6.0)
        achadas = tentativas(palavras)[3]
        self.assertEqual(len(achadas), 1)
        self.assertTrue(achadas[0]["completa"])

    def test_metades_a_mais_de_10_s_de_distancia_sao_tentativas_diferentes(self):
        palavras = fala("brakes keep the garbage", 0.0) + fala("out of the repository", 25.0)
        self.assertEqual(len(tentativas(palavras)[3]), 2)


class FolgaS(unittest.TestCase):
    def test_folha_pega_palavras_do_intervalo_com_folga_curta(self):
        palavras = [
            {"inicio": 0.97, "fim": 1.3, "palavra": "a", "certeza": 1},
            {"inicio": 2.0, "fim": 2.5, "palavra": "b", "certeza": 1},
            {"inicio": 3.0, "fim": 3.2, "palavra": "c", "certeza": 1},
            {"inicio": 3.5, "fim": 4.0, "palavra": "d", "certeza": 1},
        ]
        escolhidas = folhas.palavras_do_trecho(palavras, 1.0, 3.2)
        self.assertEqual([p["palavra"] for p in escolhidas], ["a", "b", "c"])
        self.assertEqual([p["palavra"] for p in folhas.palavras_do_trecho(palavras, 1.2, 3.2)], ["b", "c"])


if __name__ == "__main__":
    unittest.main()
