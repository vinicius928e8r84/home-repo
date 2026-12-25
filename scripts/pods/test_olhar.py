import json
import os
import tempfile
import unittest
from unittest import mock

import olhar


class Folga(unittest.TestCase):
    def setUp(self):
        pasta = tempfile.TemporaryDirectory()
        self.addCleanup(pasta.cleanup)
        self.fila = os.path.join(pasta.name, "home-repo/state/crew/_pesado")
        os.makedirs(self.fila)
        for troca in (mock.patch.object(olhar, "CASA", pasta.name), mock.patch.object(olhar, "com_folga", lambda: self.folga)):
            troca.start()
            self.addCleanup(troca.stop)
        self.folga = True

    def por(self, estados):
        for n, estado in enumerate(estados):
            with open(os.path.join(self.fila, "%d.json" % n), "w", encoding="utf-8") as f:
                json.dump(dict(worker="w", pid=os.getpid(), filho=1, em=n, estado=estado), f)

    def estados(self):
        return [olhar.pesadas()[f]["estado"] for f in sorted(olhar.pesadas())]

    def test_abre_uma_vaga_por_olhada_quando_ha_espera_e_folga(self):
        self.por(["roda"] * 4 + ["espera"])
        self.assertEqual(olhar.dar_folga(), 1)
        self.assertEqual(self.estados(), ["roda além do limite"] + ["roda"] * 3 + ["espera"])
        self.assertEqual(olhar.dar_folga(), 0)

    def test_nao_abre_sem_folga_sem_espera_ou_no_teto(self):
        self.por(["roda"] * 4)
        self.assertEqual(olhar.dar_folga(), 0)
        self.por(["roda além do limite"] * 4 + ["roda"] * 4 + ["espera"])
        self.assertEqual(olhar.dar_folga(), 0)
        self.folga = False
        self.por(["roda"] * 4 + ["espera"] * 5)
        self.assertEqual(olhar.dar_folga(), 0)

    def test_quem_espera_a_vez_na_fila_nao_esta_parado(self):
        self.por(["espera"])
        todos = {os.getpid(): dict(pai=1, grupo=os.getpid(), nome="pi", cpu=1.0, dono="")}
        os.makedirs(os.path.join(olhar.CASA, "crew-state/w"))
        with open(os.path.join(olhar.CASA, "crew-state/w/state.json"), "w", encoding="utf-8") as f:
            json.dump(dict(pid=os.getpid(), state="working"), f)
        self.assertTrue(olhar.olhar("w", "/x", todos)["na_fila"])


if __name__ == "__main__":
    unittest.main()
