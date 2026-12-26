import contextlib
import io
import os
import shutil
import stat
import sys
import types
import unittest
from unittest import mock

from scripts.test_crew import CHIEF, CrewCase
from scripts.test_crew_drill import HERDR_DE_MENTIRA, SEM_HERDR_DE_MENTIRA


def pedido():
    return types.SimpleNamespace(vezes=1, limite=1, sem_systemd=True, guardar=None)


class LerAUnidade(CrewCase):
    def test_o_laco_do_drill_le_da_unidade_o_mesmo_que_o_instalador_escreveu(self):
        ambiente = dict(CREW_HERDR_SESSION="drill-1", PATH='/a b:/c%d:/e"f', HERDR_PANE_ID=CHIEF)
        lida = self.crew.module("crew_drill_servico").ler_unidade(self.crew.module("crew_servico").unidade(ambiente))
        self.assertEqual(lida["argv"], [sys.executable, os.path.join(self.crew.ROOT, "scripts", "crew.py"), "watch", "--servico"])
        self.assertEqual(lida["ambiente"], dict(CREW_HERDR_SESSION="drill-1", PATH=ambiente["PATH"]))
        self.assertEqual((lida["pasta"], lida["religar"]), (self.crew.ROOT, 5))


@SEM_HERDR_DE_MENTIRA
@unittest.skipUnless(sys.platform == "linux", "o drill lê /proc")
class DrillDoServico(CrewCase):
    def setUp(self):
        super().setUp()
        pasta = os.path.join(self.tmp, "bin")
        os.makedirs(pasta)
        herdr = os.path.join(pasta, "herdr")
        with open(herdr, "w", encoding="utf-8") as f:
            f.write(HERDR_DE_MENTIRA)
        os.chmod(herdr, os.stat(herdr).st_mode | stat.S_IEXEC)
        self.log = os.path.join(self.tmp, "herdr.log")
        os.environ.update(PATH=pasta + os.pathsep + os.environ["PATH"], DRILL_LOG=self.log, DRILL_RODANDO=os.path.join(self.tmp, "rodando"))

    def test_para_no_passo_que_falhou_sem_tocar_no_estado_real_nem_deixar_rastro(self):
        with contextlib.redirect_stdout(io.StringIO()):
            relatorio = self.crew.module("crew_drill_servico").drill(pedido())
        self.assertFalse(relatorio["ok"])
        self.assertEqual([p["ok"] for p in relatorio["passos"]], [False])
        with open(self.log + ".env", encoding="utf-8") as f:
            estados = {linha.split("|")[0] for linha in f}
        self.assertNotIn(self.state, estados)
        self.assertEqual([estado for estado in estados if os.path.exists(estado)], [])

    def test_o_vigia_do_drill_nao_alcanca_a_mesa_o_github_nem_outra_maquina(self):
        prova = self.crew.module("crew_drill_servico").Prova(pedido())
        self.addCleanup(shutil.rmtree, prova.base.pasta)
        prova.base.preparar = mock.Mock(side_effect=self.crew.Fail("drill", "basta até aqui"))
        with self.assertRaises(self.crew.Fail):
            prova.preparar()
        for programa in ("pi", "lavish-axi", "gh", "ssh"):
            self.assertEqual(shutil.which(programa, path=prova.base.env["PATH"]), os.path.join(prova.base.pasta, "bin", programa))

    def test_fora_do_linux_recusa_antes_de_abrir_qualquer_coisa(self):
        with mock.patch.object(sys, "platform", "win32"), self.assertRaises(self.crew.Fail):
            self.crew.module("crew_drill_servico").comando(pedido())
        self.assertFalse(os.path.exists(self.log))


if __name__ == "__main__":
    unittest.main()
