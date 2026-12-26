import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import crew
import crew_vigia_no_logon as boot


class Ligar(unittest.TestCase):
    def setUp(self):
        self.doctor = crew.module("crew_doctor")
        self.frota = crew.module("crew_frota")
        self.patch(os.environ, "HERDR_ENV", "0", dicionario=True)
        self.iniciar = self.patch(self.frota, "iniciar_vigia", return_value="w1:p2")
        self.popen = self.patch(boot.subprocess, "Popen")
        self.vivo = self.patch(crew, "watcher_holds_lock", side_effect=[False, True])
        self.no_ar = self.patch(boot, "servidor_no_ar", return_value=True)
        self.restore = self.patch(self.doctor, "restore_ligado", return_value=False)
        self.patch(crew, "file_text", return_value="")

    def patch(self, alvo, nome, valor=None, dicionario=False, **kwargs):
        p = mock.patch.dict(alvo, {nome: valor}) if dicionario else mock.patch.object(alvo, nome, **kwargs)
        feito = p.start()
        self.addCleanup(p.stop)
        return feito

    def test_vigia_vivo_nao_abre_outro(self):
        self.vivo.side_effect = [True]
        self.assertIn("já estava vivo", boot.ligar())
        self.iniciar.assert_not_called()
        self.popen.assert_not_called()

    def test_servidor_no_ar_so_liga_o_vigia(self):
        self.assertIn("w1:p2", boot.ligar())
        self.popen.assert_not_called()
        self.iniciar.assert_called_once_with()

    def test_servidor_fora_sobe_sem_janela_antes_do_vigia(self):
        self.no_ar.side_effect = [False, True]
        self.assertIn("Vigia ligado", boot.ligar())
        self.assertEqual(self.popen.call_args.args[0], ["herdr", "server"])
        self.assertTrue(self.popen.call_args.kwargs["creationflags"] & boot.SEM_JANELA)

    def test_com_restore_ligado_nao_sobe_o_servidor(self):
        self.no_ar.return_value = False
        self.restore.return_value = True
        self.assertIn("restore de agentes está ligado", boot.ligar())
        self.popen.assert_not_called()
        self.iniciar.assert_not_called()


class Comandos(unittest.TestCase):
    def test_instalar_cria_a_tarefa_de_logon_do_proprio_dono(self):
        with mock.patch.dict(os.environ, USERDOMAIN="PC", USERNAME="dono"), mock.patch.object(crew, "run") as run:
            boot.instalar()
        comando = run.call_args.args[1]
        self.assertEqual(comando[:6], ["schtasks", "/create", "/f", "/tn", boot.TAREFA, "/sc"])
        self.assertIn("PC\\dono", comando)
        self.assertIn("pythonw.exe", comando[-1])

    def test_desfazer_apaga_so_essa_tarefa(self):
        with mock.patch.object(crew, "run") as run:
            boot.desfazer()
        self.assertEqual(run.call_args.args[1], ["schtasks", "/delete", "/f", "/tn", boot.TAREFA])


if __name__ == "__main__":
    unittest.main()
