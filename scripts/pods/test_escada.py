import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import api  # noqa: E402
import base  # noqa: E402
from apoio_de_teste import Caso  # noqa: E402


class Escada(Caso):
    def maquinas(self):
        return {nome: (p["corpo"]["cpu"]["id"], p["nucleos"]) for nome, p in base.vivos(base.ler()).items()}

    def test_sem_estoque_desce_a_escada(self):
        self.api.estoque = {("cpu3c", 16): 1, ("cpu3g", 16): 1}
        self.ligar("--sim-do-dono")
        self.assertEqual(self.maquinas(), {"pod-1": ("cpu3c", 16), "pod-2": ("cpu3g", 16)})

    def test_sem_maquina_de_16_liga_pares_de_8(self):
        self.api.estoque = {("cpu3c", 8): 4}
        self.ligar("--sim-do-dono")
        self.ligar("--sim-do-dono")
        self.assertEqual(set(self.maquinas()), {"pod-1", "pod-1b", "pod-2", "pod-2b"})
        self.assertEqual(self.api.criados, 4)
        self.assertEqual({p["corpo"]["cloud"] for p in base.ler()["pods"].values()}, {"SECURE"})

    def test_sem_nenhum_estoque_nada_fica_na_conta(self):
        self.api.estoque = {}
        with self.assertRaises(SystemExit):
            self.ligar("--sim-do-dono")
        self.assertEqual(base.vivos(base.ler()), {})

    def test_degrau_caro_que_nao_cabe_no_teto_e_pulado(self):
        self.api.estoque = {("cpu3c", 16): 1, ("cpu3g", 16): 1, ("cpu3c", 8): 2}
        precos = {"cpu3c": 0.03, "cpu5c": 0.035, "cpu3g": 0.3, "cpu5g": 0.3}
        with mock.patch.object(api, "preco", lambda sabor, nucleos: precos[sabor] * nucleos):
            self.ligar("--sim-do-dono")
        self.assertEqual(self.maquinas(), {"pod-1": ("cpu3c", 16), "pod-2": ("cpu3c", 8), "pod-2b": ("cpu3c", 8)})

    def test_outra_recusa_nao_desce_a_escada(self):
        with mock.patch.object(api, "criar", side_effect=api.Recusado(403, "não")) as criar, self.assertRaises(api.Recusado):
            self.ligar("--sim-do-dono")
        self.assertEqual(criar.call_count, 1)

    def test_pod_ligado_pelo_codigo_antigo_aceita_companhia(self):
        self.ligar("--sim-do-dono", "--pods", "1")
        with base.mudar() as estado:
            for campo in ("parada", "nucleos"):
                estado["pods"]["pod-1"].pop(campo)
        self.ligar("--sim-do-dono")
        self.assertEqual(set(base.vivos(base.ler())), {"pod-1", "pod-2"})


if __name__ == "__main__":
    unittest.main()
