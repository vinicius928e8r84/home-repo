import os
import shutil
import stat
import unittest
from unittest import mock

from scripts.test_crew_gc import GcCase

LSOF = '''#!/bin/sh
case "$*" in *8766*) exit 1;; esac
%s
'''


@unittest.skipUnless(os.name == "posix" and shutil.which("ps"), "o script de leitura roda no sh com o ps do sistema")
class LeituraDaTrava(GcCase):
    def setUp(self):
        super().setUp()
        self.bin = os.path.join(self.tmp, "bin-falso")
        os.makedirs(self.bin)
        self.trava = os.path.join(self.tmp, "fm-mac.lock")
        mock.patch.object(self.crew.module("time_recursos"), "TRAVA_DO_MAC_NO_MAC", self.trava).start()
        mock.patch.dict(os.environ, PATH=self.bin + os.pathsep + os.environ["PATH"]).start()

    def falso(self, nome, corpo):
        caminho = os.path.join(self.bin, nome)
        with open(caminho, "w") as f:
            f.write(corpo)
        os.chmod(caminho, os.stat(caminho).st_mode | stat.S_IEXEC)

    def ler_de_verdade(self, maquina):
        return self.gc.entender(self.gc.rodar_aqui(self.gc.script(maquina)))

    def test_lslocks_que_falha_vira_erro_e_nao_ninguem_tem_a_trava(self):
        self.falso("lslocks", "#!/bin/sh\necho 'lslocks: falhou' >&2\nexit 1\n")
        with self.assertRaises(self.crew.Fail) as erro:
            self.ler_de_verdade("vps")
        self.assertIn("lslocks", erro.exception.error)

    def test_lslocks_que_falha_nao_deixa_matar_nada_na_vps_nem_no_mac(self):
        self.falso("lslocks", "#!/bin/sh\nexit 1\n")
        self.gc.ler = lambda maquina: self.gc.rodar_aqui(self.gc.script("vps")) if maquina == "vps" else self.leituras["mac"]
        resultado = self.rodar(horas=0)
        self.assertIn("lslocks", resultado["processos"]["vps"]["erro"])
        self.assertIn("nada foi morto", resultado["processos"]["mac"]["erro"])
        self.assertEqual(self.mortos, [])

    def test_lsof_que_falha_no_mac_vira_erro(self):
        open(self.trava, "w").close()
        for corpo in ("echo 'lsof: sem permissão' >&2; exit 1", "exit 2"):
            self.falso("lsof", LSOF % corpo)
            with self.assertRaises(self.crew.Fail):
                self.ler_de_verdade("mac")

    def test_mac_sem_lsof_vira_erro(self):
        open(self.trava, "w").close()
        sem_lsof = os.path.join(self.tmp, "sem-lsof")
        os.makedirs(sem_lsof)
        for programa in ("sh", "ps", "tr", "grep", "cut", "sleep"):
            os.symlink(shutil.which(programa), os.path.join(sem_lsof, programa))
        with mock.patch.dict(os.environ, PATH=sem_lsof), self.assertRaises(self.crew.Fail):
            self.ler_de_verdade("mac")

    def test_lsof_sem_ninguem_na_trava_do_mac_le_nenhuma_trava(self):
        open(self.trava, "w").close()
        self.falso("lsof", LSOF % "exit 1")
        self.assertEqual(self.ler_de_verdade("mac")["travas"], [])

    def test_lsof_com_quem_tem_a_trava_do_mac_le_a_trava(self):
        open(self.trava, "w").close()
        self.falso("lsof", LSOF % ("echo %d" % os.getpid()))
        self.assertEqual([t["pid"] for t in self.ler_de_verdade("mac")["travas"]], [os.getpid()])

    def test_sem_o_arquivo_da_trava_do_mac_ninguem_a_tem(self):
        self.falso("lsof", LSOF % "exit 2")
        self.assertEqual(self.ler_de_verdade("mac")["travas"], [])


if __name__ == "__main__":
    unittest.main()
