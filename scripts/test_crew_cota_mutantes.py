import os
import stat
import unittest
from unittest import mock

from scripts import crew, crew_pasta


class Caso(unittest.TestCase):
    def setUp(self):
        crew_pasta.ambiente_isolado(self)
        self.pasta = crew_pasta.pasta_temporaria(self, "crew-cota-")
        self.trocar(crew, "STATE", self.pasta)
        self.cota = crew.module("crew_cota")

    def trocar(self, onde, nome, valor):
        troca = mock.patch.object(onde, nome, valor)
        troca.start()
        self.addCleanup(troca.stop)


class QuotaAxiDeVerdade(Caso):
    def falso(self, corpo):
        caminho = os.path.join(self.pasta, "quota-axi")
        with open(caminho, "w") as f:
            f.write("#!/bin/sh\n" + corpo)
        os.chmod(caminho, os.stat(caminho).st_mode | stat.S_IEXEC)
        os.environ["PATH"] = self.pasta + os.pathsep + os.environ["PATH"]

    def motivo(self):
        with self.assertRaises(crew.Fail) as erro:
            self.cota.ler()
        return erro.exception.error

    def test_sem_o_quota_axi_diz_que_nao_esta_instalado(self):
        os.environ["PATH"] = self.pasta
        self.assertIn("não está instalado", self.motivo())

    @unittest.skipUnless(os.name == "posix", "o quota-axi falso é um script de sh")
    def test_le_o_objeto_que_o_quota_axi_imprime(self):
        self.falso("echo '{\"providers\": []}'\n")
        self.assertEqual(self.cota.ler(), dict(providers=[]))

    @unittest.skipUnless(os.name == "posix", "o quota-axi falso é um script de sh")
    def test_saida_que_nao_e_json_vira_falha(self):
        self.falso("echo nada\n")
        self.assertIn("o quota-axi não respondeu", self.motivo())


class Limites(Caso):
    def test_extra_gasto_por_inteiro_e_recusado(self):
        self.assertEqual(self.cota.extra_de(dict(percentUsed=100))["status"], "rejected")
        self.assertEqual(self.cota.extra_de(dict(percentUsed=99))["status"], "allowed")

    def test_depois_de_uma_falha_tenta_de_novo_so_ao_completar_um_minuto(self):
        agora, tentativas = [1000.0], []
        self.trocar(crew, "time", mock.Mock(time=lambda: agora[0]))

        def ler():
            tentativas.append(agora[0])
            raise crew.Fail("cota", "fora")

        self.trocar(self.cota, "ler", ler)
        for passou in (0, 59, 1):
            agora[0] += passou
            self.cota.refresh()
        self.assertEqual(tentativas, [1000.0, 1060.0])


if __name__ == "__main__":
    unittest.main()
