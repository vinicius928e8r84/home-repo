import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from unittest import mock

from scripts.video import cli
from scripts.video.observa import gravacao


def tentativa(completa=True, sujeira=()):
    return {"completa": completa, "sujeira": [{"tipo": t} for t in sujeira]}


def resultado(arquivo, *frases):
    return {"arquivo": arquivo, "cenas": [{"cena": c, "id": i, "frase": f, "tentativas": list(t)} for i, (c, f, t) in enumerate(frases, 1)]}


DUAS_GRAVACOES = [
    resultado("a.mp4", (9, "Okay, so I'm back.", [tentativa(), tentativa(False)]), (9, "Here on the left.", [])),
    resultado("b.mp4", (9, "Okay, so I'm back.", [tentativa(sujeira=("recomeco",))]), (9, "Here on the left.", [tentativa(), tentativa(sujeira=("gaguejo", "repeticao"))])),
]


def sonda(duracoes):
    return lambda arquivo: {"duracao_s": duracoes.get(arquivo), "erro": None if arquivo in duracoes else "não achei"}


class Medidas(unittest.TestCase):
    def setUp(self):
        self.medida = gravacao.medir(DUAS_GRAVACOES, 600, 120)

    def test_frase_gravada_em_duas_sessoes_soma_as_tentativas(self):
        self.assertEqual((self.medida["frases_do_roteiro"], self.medida["frases_gravadas"], self.medida["tentativas"]), (2, 2, 5))
        self.assertEqual(self.medida["tomadas_por_frase"], 2.5)

    def test_usavel_e_completa_e_sem_tropeco(self):
        self.assertEqual(self.medida["usaveis"], 2)
        self.assertEqual(self.medida["tomadas_usaveis_pct"], 40)

    def test_tropecos_e_minutos(self):
        self.assertEqual(self.medida["tropecos"], 3)
        self.assertEqual(self.medida["tropecos_por_minuto"], 0.3)
        self.assertEqual(self.medida["gravacao_por_minuto_final"], 5.0)

    def test_sem_video_final_nao_inventa_a_razao(self):
        self.assertIsNone(gravacao.medir(DUAS_GRAVACOES, 600)["gravacao_por_minuto_final"])

    def test_sem_tentativa_nenhuma_nao_divide_por_zero(self):
        medida = gravacao.medir([resultado("a.mp4", (1, "x", []))], 0)
        self.assertEqual((medida["tomadas_por_frase"], medida["tomadas_usaveis_pct"], medida["tropecos_por_minuto"]), (None, None, None))
        self.assertEqual(medida["frases_nao_gravadas"], ["cena 1: x"])

    def test_alvo_de_cada_numero_sai_na_linha(self):
        texto = "\n".join(gravacao.linhas(self.medida))
        self.assertIn("tomadas por frase gravada: 2.5 (alvo <= 1.5; fora do alvo)", texto)
        self.assertIn("tropeços por minuto gravado: 0.3 (alvo <= 1; no alvo)", texto)

    def test_mutante_tentativa_completa_com_tropeco_conta_como_usavel(self):
        self.assertFalse(gravacao.usavel(tentativa(sujeira=("recomeco",))))
        self.assertTrue(gravacao.usavel(tentativa()))

    def test_mutante_frase_so_com_tomadas_sujas_fica_sem_tomada_usavel(self):
        medida = gravacao.medir([resultado("a.mp4", (9, "Okay.", [tentativa(sujeira=("gaguejo",)), tentativa(False)]), (9, "Bom.", [tentativa()]))], 60)
        self.assertEqual(medida["frases_sem_tomada_usavel"], ["cena 9: Okay."])

    def test_mutante_frase_nao_gravada_entra_na_media_de_tomadas(self):
        medida = gravacao.medir([resultado("a.mp4", (1, "a", [tentativa()]), (1, "b", []))], 60)
        self.assertEqual(medida["tomadas_por_frase"], 1.0)

    def test_mutante_mesma_frase_em_cenas_diferentes_nao_se_junta(self):
        medida = gravacao.medir([resultado("a.mp4", (1, "So.", [tentativa()]), (2, "So.", [tentativa()]))], 60)
        self.assertEqual(medida["frases_gravadas"], 2)

    def test_mutante_alvo_de_minimo_le_o_sinal(self):
        self.assertTrue(gravacao.no_alvo("tomadas_usaveis_pct", 80))
        self.assertFalse(gravacao.no_alvo("tomadas_usaveis_pct", 60))
        self.assertTrue(gravacao.no_alvo("tomadas_por_frase", 1.2))


class Entradas(unittest.TestCase):
    def test_saida_sem_arquivo_pede_o_arquivo(self):
        with self.assertRaises(gravacao.ErroDaGravacao) as erro:
            gravacao.segundos_da_gravacao({"cenas": []}, sonda({}))
        self.assertIn("--arquivo", str(erro.exception))

    def test_duracao_vem_da_sonda(self):
        self.assertEqual(gravacao.segundos_da_gravacao({"arquivo": "a.mp4"}, sonda({"a.mp4": 84.0})), 84.0)
        with self.assertRaises(gravacao.ErroDaGravacao):
            gravacao.segundos_da_gravacao({"arquivo": "b.mp4"}, sonda({}))

    def test_json_que_nao_e_do_candidatas_e_recusado(self):
        with tempfile.TemporaryDirectory() as pasta:
            caminho = os.path.join(pasta, "x.json")
            with open(caminho, "w", encoding="utf-8") as arquivo:
                json.dump([1, 2], arquivo)
            with self.assertRaises(gravacao.ErroDaGravacao) as erro:
                gravacao.ler(caminho)
        self.assertIn("candidatas", str(erro.exception))


class Comando(unittest.TestCase):
    def rodar(self, *argumentos):
        saida, erro = io.StringIO(), io.StringIO()
        with redirect_stdout(saida), redirect_stderr(erro), mock.patch("scripts.video.inventario.sondar", sonda({"a.mp4": 300.0, "b.mp4": 300.0, "f.mp4": 120.0})):
            codigo = cli.main(list(argumentos))
        return codigo, saida.getvalue(), erro.getvalue()

    def test_o_comando_mede_e_grava(self):
        with tempfile.TemporaryDirectory() as pasta:
            nomes = []
            for i, r in enumerate(DUAS_GRAVACOES):
                nomes.append(os.path.join(pasta, f"c{i}.json"))
                with open(nomes[-1], "w", encoding="utf-8") as arquivo:
                    json.dump(r, arquivo)
            saida_json = os.path.join(pasta, "k.json")
            codigo, saida, erro = self.rodar("observar", "gravacao", *nomes, "--final", "f.mp4", "--saida", saida_json)
            self.assertEqual((codigo, erro), (0, ""))
            self.assertIn("minutos gravados por minuto do vídeo final: 5.0", saida)
            with open(saida_json, encoding="utf-8") as arquivo:
                self.assertEqual(json.load(arquivo)["tentativas"], 5)

    def test_arquivo_ruim_sai_com_codigo_2(self):
        codigo, _, erro = self.rodar("observar", "gravacao", "/nao/existe.json")
        self.assertEqual(codigo, 2)
        self.assertIn("observar gravacao", erro)


if __name__ == "__main__":
    unittest.main()
