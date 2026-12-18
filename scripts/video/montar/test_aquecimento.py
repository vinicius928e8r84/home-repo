import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from scripts.video.montar import aquecimento


def parte():
    return SimpleNamespace(arq=Path("/r/partes/p.json"), raiz=Path("/r"))


class Aquecimento(unittest.TestCase):
    def test_comando_aquece_a_parte_com_duas_threads(self):
        cmd = aquecimento.comando(parte())
        self.assertIn("--aquecer", cmd)
        self.assertEqual(cmd[cmd.index("--parte") + 1], "/r/partes/p.json")
        self.assertEqual(cmd[cmd.index("--threads") + 1], "2")
        self.assertIn("19", cmd)

    def test_sem_systemd_usa_so_o_nice(self):
        with mock.patch.object(aquecimento.shutil, "which", return_value=None):
            self.assertEqual(aquecimento.comando(parte())[:3], ["nice", "-n", "19"])

    def test_falha_ao_iniciar_nao_derruba_o_montar(self):
        with mock.patch.object(aquecimento.subprocess, "Popen", side_effect=OSError("x")):
            self.assertIsNone(aquecimento.iniciar(parte()))
        aquecimento.esperar(None)
        aquecimento.parar(None)

    def test_parar_mata_o_que_ainda_roda(self):
        p = mock.Mock()
        p.poll.return_value = None
        aquecimento.parar(p)
        p.terminate.assert_called_once()

    def test_espera_o_fim_e_aceita_falha(self):
        p = mock.Mock(returncode=1)
        p.communicate.return_value = (b"erro", None)
        aquecimento.esperar(p)
        p.communicate.assert_called_once()


class NoTudo(unittest.TestCase):
    def test_o_aquecimento_comeca_depois_do_som_e_antes_do_final(self):
        from scripts.video.montar import comando

        ordem = []

        def modulo(nome):
            m = mock.Mock()
            m.regras.return_value = 0
            for f in ("plano", "geo", "video", "legendas", "som", "final", "lista", "folha", "esperar", "parar"):
                getattr(m, f).side_effect = lambda *a, _n=nome, _f=f, **k: ordem.append(f"{_n}.{_f}")
            m.iniciar.side_effect = lambda *a: ordem.append("aquecimento.iniciar")
            return m

        with mock.patch.object(comando, "_modulo", side_effect=modulo):
            comando._tudo(mock.Mock(), True)
        self.assertLess(ordem.index("som.som"), ordem.index("aquecimento.iniciar"))
        self.assertLess(ordem.index("aquecimento.iniciar"), ordem.index("final.final"))
        self.assertLess(ordem.index("final.final"), ordem.index("aquecimento.esperar"))


if __name__ == "__main__":
    unittest.main()
