import json
import os
import tempfile
import unittest
from unittest import mock

from scripts.video.gravar.base import ErroDaGravacao
from scripts.video.montar.exige_numpy import exige_numpy

ROTEIRO = {"cenas": {"1": {"nome": "a", "tela": "Camera.", "falas": [{"titulo": "t", "texto": "The cache stores the latest build."}, {"titulo": "t", "texto": "Deploy it to the staging cluster."}]}}}


def palavras(frase, inicio=0.0):
    return [{"palavra": p, "inicio": inicio + i * 0.4, "fim": inicio + i * 0.4 + 0.3, "certeza": 0.9} for i, p in enumerate(frase.split())]


@exige_numpy
class Bloco(unittest.TestCase):
    def setUp(self):
        from scripts.video.gravar import bloco
        self.bloco = bloco
        self.pasta = tempfile.mkdtemp()
        self.roteiro = os.path.join(self.pasta, "roteiro.json")
        with open(self.roteiro, "w", encoding="utf-8") as arquivo:
            json.dump(ROTEIRO, arquivo)

    def frases(self):
        return self.bloco.frases_do_bloco(self.roteiro, [1], os.path.join(self.pasta, "sem-kit"))

    def test_so_a_frase_dita_inteira_fica_pronta_e_a_outra_vai_para_o_regravar(self):
        frases = self.frases()
        dito = palavras("The cache stores the latest build.") + palavras("Deploy it to the", 10.0)
        prontas = self.bloco.prontas_por_frase(frases, {"a.mp4": dito})
        self.assertEqual([f["frase"] for f in frases if f["id"] in prontas], ["The cache stores the latest build."])
        texto = self.bloco.texto_do_regravar(frases, prontas, [1])
        self.assertIn("Deploy it to the staging cluster.", texto)
        self.assertNotIn("The cache stores", texto)
        self.assertFalse(self.bloco.cobertura_do_bloco(frases, prontas).estado == "ok")

    def test_com_todas_as_frases_nao_ha_regravar(self):
        frases = self.frases()
        dito = palavras("The cache stores the latest build.") + palavras("Deploy it to the staging cluster.", 10.0)
        prontas = self.bloco.prontas_por_frase(frases, {"a.mp4": dito})
        self.assertIn("Nenhuma frase faltando", self.bloco.texto_do_regravar(frases, prontas, [1]))

    def test_cena_que_o_roteiro_nao_tem_recusa_mesmo_com_outra_que_tem(self):
        with self.assertRaisesRegex(ErroDaGravacao, "cena.*7"):
            self.bloco.frases_do_bloco(self.roteiro, [1, 7], None)

    def test_kit_so_vale_quando_a_pasta_e_passada(self):
        with open(os.path.join(self.pasta, "cena_1.json"), "w") as kit:
            kit.write("{}")
        with mock.patch.object(self.bloco.cobertura, "kit_da_cena", return_value=([{"id": "k1", "frase": "do kit"}], None)):
            self.assertEqual(self.bloco.frases_do_bloco(self.roteiro, [1], self.pasta)[0]["id"], "k1")
        self.assertEqual(len(self.bloco.frases_do_bloco(self.roteiro, [1], None)), 2)

    def test_faixa_diferente_nao_reaproveita_a_transcricao(self):
        video = os.path.join(self.pasta, "a.mp4")
        open(video, "wb").close()
        with mock.patch.object(self.bloco, "transcrever", return_value=palavras("hello")) as t:
            self.bloco.palavras_do_arquivo(video, self.pasta, 1, lambda: None)
            self.bloco.palavras_do_arquivo(video, self.pasta, 2, lambda: None)
        self.assertEqual(t.call_count, 2)

    def test_transcricao_vai_para_o_cache_com_nome_sem_espaco_e_nao_roda_duas_vezes(self):
        video = os.path.join(self.pasta, "sf-v3 2026-12-25 10-00-00.mp4")
        open(video, "wb").close()
        with mock.patch.object(self.bloco, "transcrever", return_value=palavras("hello world")) as t:
            self.bloco.palavras_do_arquivo(video, self.pasta, 1, lambda: None)
            lidas = self.bloco.palavras_do_arquivo(video, self.pasta, 1, lambda: None)
        self.assertEqual(t.call_count, 1)
        self.assertEqual([p["palavra"] for p in lidas], ["hello", "world"])
        self.assertTrue(os.listdir(os.path.join(self.pasta, self.bloco.CACHE))[0].startswith("sf-v3_2026-12-25_10-00-00-faixa1-"))

    def args_do_bloco(self, *mais):
        from scripts.video.gravar import uso
        video = os.path.join(self.pasta, "a.mp4")
        open(video, "wb").close()
        return uso, uso.construir_parser().parse_args(["checar-bloco", video, "--roteiro", self.roteiro, "--cenas", "1", "--saida", os.path.join(self.pasta, "s"), *mais])

    def test_sem_kit_na_linha_de_comando_o_padrao_e_nenhum(self):
        self.assertIsNone(self.args_do_bloco()[1].kit)

    def test_audio_quebrado_sai_com_2_e_nao_com_erro_de_python(self):
        from scripts.video.audio import ErroDeAudio
        uso, args = self.args_do_bloco()
        with mock.patch.object(self.bloco, "checar", side_effect=ErroDeAudio("quebrado")), mock.patch.object(uso, "escrever"):
            self.assertEqual(uso.comando_bloco(args), 2)


if __name__ == "__main__":
    unittest.main()
