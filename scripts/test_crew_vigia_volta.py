import os
import subprocess
import threading
import time
import types
import unittest
from unittest import mock

from scripts.test_crew import CrewCase

UMA_HORA = 3600


class VoltaLonga(CrewCase):
    def setUp(self):
        super().setUp()
        for n in range(3):
            self.add_worker(name="t-job%d" % n, pane="w4:p%d" % (n + 1), turns=1)
        self.snapshot_real = self.crew.snapshot

    def idade_do_coracao(self):
        return time.time() - os.path.getmtime(self.crew.HEARTBEAT)

    def test_o_coracao_bate_entre_os_trabalhadores_da_volta(self):
        idades = []

        def lento(meta, *args):
            os.utime(self.crew.HEARTBEAT, (time.time() - UMA_HORA,) * 2)
            return self.snapshot_real(meta, *args)

        emit_real = self.crew.emit
        self.crew.snapshot = lento
        self.crew.emit = lambda *a, **k: (idades.append(self.idade_do_coracao()), emit_real(*a, **k))[1]
        self.watch()
        self.assertEqual(len(idades), 3)
        self.assertLess(max(idades), 30)

    def test_os_snapshots_andam_juntos_e_na_ordem_dos_trabalhadores(self):
        juntos = threading.Barrier(3, timeout=10)

        def esperando_os_outros(meta, *args):
            juntos.wait()
            return self.snapshot_real(meta, *args)

        self.crew.snapshot = esperando_os_outros
        self.watch()
        self.assertEqual([e["worker"] for e in self.events() if e["kind"] == "turn_ended"], ["t-job0", "t-job1", "t-job2"])

    def test_o_fetch_da_volta_e_um_por_repositorio(self):
        real = subprocess.run
        buscas = []

        def contando(cmd, *a, **k):
            buscas.extend(c for c in [cmd] if "fetch" in c)
            return real(cmd, *a, **k)

        with mock.patch.object(subprocess, "run", contando):
            self.watch()
        self.assertEqual(len(buscas), 1)


class GuardaComVigiaOcupado(CrewCase):
    def setUp(self):
        super().setUp()
        self.add_worker()
        self.crew.watcher_alive = lambda: False
        self.religados = []
        self.crew.start_watcher = lambda chief: self.religados.append(chief) or 0
        self.args = types.SimpleNamespace(wait=15)

    def test_vigia_vivo_numa_volta_longa_nao_reprova_nem_e_religado(self):
        with open(os.path.join(self.state, "watch.lock"), "a+b") as do_vigia:
            self.assertTrue(self.crew.module("crew_fila").tentar_travar(do_vigia))
            resposta = self.crew.cmd_guard(self.args)
        self.assertTrue(resposta["ok"])
        self.assertFalse(resposta["revived"])
        self.assertEqual(self.religados, [])

    def test_sem_vigia_na_trava_o_guard_religa_e_reprova_sem_batida(self):
        with self.assertRaises(self.crew.Fail) as caiu:
            self.crew.cmd_guard(self.args)
        self.assertEqual(self.religados, ["w3:p3"])
        self.assertIn("wrote no heartbeat", caiu.exception.error)
        with open(os.path.join(self.state, "watch.lock"), "a+b") as depois:
            self.assertTrue(self.crew.module("crew_fila").tentar_travar(depois))


if __name__ == "__main__":
    unittest.main()
