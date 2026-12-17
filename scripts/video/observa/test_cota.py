import datetime
import os
import tempfile
import unittest

from scripts.video.observa import cota, exemplo


def sessao(usd, modelo="claude-bridge/claude-opus-5-5", fim="2026-12-20T10:00:00Z"):
    return {"custo": {"usd": usd}, "modelo": modelo, "fim": fim}


JANELA = {"usado": 20, "inicio": datetime.datetime(2026, 12, 17, 6, tzinfo=datetime.timezone.utc), "reset": datetime.datetime(2026, 12, 24, 6, tzinfo=datetime.timezone.utc)}


class Janela(unittest.TestCase):
    def ler(self, dados):
        with tempfile.TemporaryDirectory() as pasta:
            return cota.janela_semanal(exemplo.estado(pasta, [], cota=dados) + "/_cota.json")

    def test_comeca_sete_dias_antes_do_reset(self):
        achada = self.ler(exemplo.cota(usado=22))
        self.assertEqual((achada["usado"], achada["inicio"].day, achada["reset"].day), (22, 17, 24))

    def test_sem_leitura_sem_janela(self):
        with tempfile.TemporaryDirectory() as pasta:
            self.assertIsNone(cota.janela_semanal(os.path.join(pasta, "_cota.json")))
        for dados in ({}, {"janelas": {"7d": None}}, exemplo.cota(usado=None), exemplo.cota(usado=True), exemplo.cota(reset="ontem")):
            self.assertIsNone(self.ler(dados), dados)


class Repartir(unittest.TestCase):
    def test_a_fatia_e_proporcional_ao_custo_e_a_soma_fecha_na_cota_usada(self):
        a, b, c = sessao(30.0), sessao(10.0), sessao(60.0)
        fatias = cota.repartir([a, b], [a, b, c], JANELA)
        self.assertEqual((fatias[id(a)], fatias[id(b)]), (6.0, 2.0))
        self.assertNotIn(id(c), fatias)

    def test_sessao_antes_da_janela_ou_de_outro_provedor_fica_de_fora(self):
        velha, outra, boa = sessao(50.0, fim="2026-12-10T10:00:00Z"), sessao(50.0, "openrouter/gpt-6.3-astra"), sessao(10.0)
        fatias = cota.repartir([velha, outra, boa], [velha, outra, boa], JANELA)
        self.assertEqual(fatias, {id(boa): 20.0})

    def test_sem_janela_ou_sem_custo_nao_reparte(self):
        a = sessao(10.0)
        self.assertEqual(cota.repartir([a], [a], None), {})
        zero = sessao(None)
        self.assertEqual(cota.repartir([zero], [zero], JANELA), {})


if __name__ == "__main__":
    unittest.main()
