import unittest
from unittest import mock

from scripts.video.montar import paralelo


class QuantosClipes(unittest.TestCase):
    def test_segue_os_nucleos_quando_sobra_memoria(self):
        self.assertEqual(paralelo.quantos_clipes(2, 2048, nucleos=8, livre_mb=20000), 4)
        self.assertEqual(paralelo.quantos_clipes(2, 2048, nucleos=16, livre_mb=40000), 8)

    def test_segue_a_memoria_livre_quando_ela_e_o_gargalo(self):
        self.assertEqual(paralelo.quantos_clipes(2, 2048, nucleos=16, livre_mb=5000), 2)

    def test_mutante_nunca_cai_abaixo_de_um(self):
        self.assertEqual(paralelo.quantos_clipes(2, 2048, nucleos=1, livre_mb=100), 1)
        self.assertEqual(paralelo.quantos_clipes(4, 2048, nucleos=2, livre_mb=0), 1)

    def test_le_a_memoria_e_os_nucleos_da_maquina_quando_nao_vem_o_numero(self):
        with mock.patch.object(paralelo, "memoria_livre_mb", return_value=6200), mock.patch.object(paralelo.os, "cpu_count", return_value=12):
            self.assertEqual(paralelo.quantos_clipes(2, 2048), 3)
        with mock.patch.object(paralelo, "memoria_livre_mb", return_value=60000), mock.patch.object(paralelo.os, "cpu_count", return_value=12):
            self.assertEqual(paralelo.quantos_clipes(2, 2048), 6)


class TetoDeMemoria(unittest.TestCase):
    def test_o_comando_do_clipe_sai_sob_memory_max(self):
        with mock.patch.object(paralelo.shutil, "which", return_value="/usr/bin/systemd-run"):
            cmd = paralelo.sob_teto_de_memoria(["ffmpeg", "-i", "a"], 2048)
        self.assertEqual(cmd[:5], ["systemd-run", "--user", "--scope", "-q", "-p"])
        self.assertIn("MemoryMax=2048M", cmd)
        self.assertEqual(cmd[-3:], ["ffmpeg", "-i", "a"])

    def test_sem_systemd_o_comando_fica_como_veio(self):
        with mock.patch.object(paralelo.shutil, "which", return_value=None):
            self.assertEqual(paralelo.sob_teto_de_memoria(["ffmpeg"], 2048), ["ffmpeg"])


if __name__ == "__main__":
    unittest.main()
