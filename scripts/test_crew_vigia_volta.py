import json
import os
import subprocess
import sys
import threading
import time
import types
import unittest
from unittest import mock

from scripts.test_crew import CrewCase

UMA_HORA = 3600
DEMORA_DO_SSH = 2
SSH_MUDO = '''import sys, time

with open(sys.argv[1], "a", encoding="utf-8") as f:
    f.write(" ".join(sys.argv[2:]) + "\\n")
time.sleep(%d)
sys.stderr.write("ssh: connect to host vps port 22: Connection timed out\\n")
sys.exit(255)
''' % DEMORA_DO_SSH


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

        with mock.patch.object(subprocess, "run", contando), mock.patch.object(self.crew.module("crew_autopull"), "rodada", lambda *a: None), \
                mock.patch.object(self.crew.module("crew_autoatualiza"), "rodada", lambda *a: None):
            self.watch()
        self.assertEqual(len(buscas), 1)


class VpsFora(CrewCase):
    def setUp(self):
        super().setUp()
        self.ligacoes = os.path.join(self.tmp, "ssh.log")
        mudo = os.path.join(self.tmp, "ssh_mudo.py")
        with open(mudo, "w", encoding="utf-8") as f:
            f.write(SSH_MUDO)
        os.environ["CREW_SSH"] = json.dumps([sys.executable, "-I", mudo, self.ligacoes])
        for n in range(3):
            self.add_worker(name="t-vps%d" % n, pane="@vps:w1:p%d" % (n + 1), host="vps", remote_dir="/home/f/crew-state/t-vps%d" % n)
        remoto, falso = self.crew.module("crew_remote"), self.crew.herdr

        def herdr(step, *args):
            host, sem_host = remoto.pane_on_host(args)
            return remoto.herdr(host, step, *sem_host) if host else falso(step, *args)

        self.crew.herdr = herdr

    def ligacoes_ao_ssh(self):
        with open(self.ligacoes, encoding="utf-8") as f:
            return f.read().splitlines()

    def test_com_o_host_fora_a_volta_tenta_uma_vez_e_termina_logo(self):
        inicio = time.monotonic()
        self.watch()
        self.assertLess(time.monotonic() - inicio, 2 * DEMORA_DO_SSH)
        self.assertEqual(len(self.ligacoes_ao_ssh()), 1)

    def test_o_que_so_o_host_sabe_fica_como_estava(self):
        visto = os.path.join(self.state, "t-vps0", "watch.json")
        with open(visto, "w", encoding="utf-8") as f:
            json.dump(dict(turns=1, merged=True, stalled=True, progress=dict(mark="marca", at="2026-12-10T10:00:00+00:00")), f)
        self.watch()
        with open(visto, encoding="utf-8") as f:
            depois = json.load(f)
        self.assertEqual((depois["merged"], depois["stalled"], depois["progress"]["mark"]), (True, True, "marca"))

    def test_a_volta_seguinte_tenta_o_host_de_novo(self):
        self.watch(rounds=2)
        self.assertEqual(len(self.ligacoes_ao_ssh()), 2)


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
