import json
import os
import subprocess
import types
import unittest
from unittest import mock

from scripts.test_crew import CHIEF
from scripts.test_crew_recursos import mac, pc, vps
from scripts.test_crew_vigia import VigiaCase

VOLTA = 20
DUAS_HORAS = 2 * 60 * 60
CEIFADOR_PARADO = 30 * 60
CEIFADOR_CRON = 5 * 60
TETO_DE_SESSOES = 50


class VigiaDoPcNaVps(VigiaCase):
    def setUp(self):
        super().setUp()
        self.sessoes, self.maior = [], 0
        self.run_real = subprocess.run
        os.environ["CREW_CHIEF_EM"] = "vps"
        self.addCleanup(os.environ.pop, "CREW_CHIEF_EM", None)
        recursos = self.crew.module("crew_recursos")
        mock.patch.object(recursos, "aqui", lambda: "pc").start()
        mock.patch.object(recursos, "disparar", self.ler_os_recursos_ja).start()
        mock.patch("subprocess.run", self.processo).start()
        self.addCleanup(mock.patch.stopall)
        self.add_worker("pc-job")

    def ler_os_recursos_ja(self):
        self.crew.module("crew_recursos").comando(types.SimpleNamespace())
        return types.SimpleNamespace(poll=lambda: 0)

    def processo(self, argv, *args, **kwargs):
        programa = os.path.basename(str(argv[0])).lower()
        if programa.startswith("powershell"):
            return subprocess.CompletedProcess(argv, 0, pc(), "")
        if "ssh" not in programa:
            return self.run_real(argv, *args, **kwargs)
        self.sessoes.append(self.clock.now)
        comando = argv[-1]
        if "receber" in comando:
            saida = json.dumps(dict(ok=True, cursor=0))
        else:
            saida = mac() if "fm-mac" in comando else vps()
        return subprocess.CompletedProcess(argv, 0, saida if kwargs.get("text") else saida.encode(), "" if kwargs.get("text") else b"")

    def ceifar(self):
        self.sessoes = [aberta for aberta in self.sessoes if self.clock.now - aberta < CEIFADOR_PARADO]

    def ligar_o_vigia(self, segundos):
        vigia = self.crew.module("crew_vigia")
        fim = self.clock.now + segundos
        while self.clock.now < fim:
            vigia.rodada(CHIEF)
            self.maior = max(self.maior, len(self.sessoes))
            self.clock.now += VOLTA
            if int(self.clock.now) % CEIFADOR_CRON < VOLTA:
                self.ceifar()

    def test_depois_de_2_h_de_vigia_a_vps_tem_menos_de_50_sessoes_penduradas(self):
        self.ligar_o_vigia(DUAS_HORAS)
        self.assertLess(self.maior, TETO_DE_SESSOES)


if __name__ == "__main__":
    unittest.main()
