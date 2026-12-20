import os
import tempfile
import unittest
from unittest import mock

from scripts import reserva_nucleos as r


def processo(raiz, pid, *argumentos):
    os.makedirs(os.path.join(raiz, str(pid)))
    with open(os.path.join(raiz, str(pid), "cmdline"), "wb") as f:
        f.write("\0".join(argumentos).encode())


class ReservaTest(unittest.TestCase):
    def test_render_fica_com_tres_quartos(self):
        self.assertEqual(r.nucleos_do_render(8), {0, 1, 2, 3, 4, 5})
        self.assertEqual(r.nucleos_do_render(4), {0, 1, 2})
        self.assertEqual(r.nucleos_do_render(2), set())

    def test_fixar_so_nas_etapas_de_render(self):
        with mock.patch("os.sched_setaffinity") as fixa:
            self.assertTrue(r.fixar_render("final", 8))
            fixa.assert_called_once_with(0, {0, 1, 2, 3, 4, 5})
            self.assertFalse(r.fixar_render("plano", 8))
            self.assertFalse(r.fixar_render("final", 2))
            self.assertEqual(fixa.call_count, 1)

    def test_e_render(self):
        self.assertTrue(r.e_render(["python", "-m", "scripts.video", "montar", "p.json", "tudo"]))
        self.assertFalse(r.e_render(["python", "-m", "scripts.video", "montar", "p.json", "plano"]))
        self.assertFalse(r.e_render(["python", "-m", "scripts.video", "conferir", "final"]))
        self.assertFalse(r.e_render(["python", "montar", "final"]))
        for etapa in ("video", "final", "tudo", "amostra"):
            self.assertTrue(r.e_render(["scripts.video", "montar", "p.json", etapa]))
        self.assertEqual(len(r.ETAPAS_DE_RENDER), 4)

    def test_render_ativo_olha_os_processos(self):
        with tempfile.TemporaryDirectory() as raiz:
            processo(raiz, 1, "bash")
            self.assertFalse(r.render_ativo(raiz))
            processo(raiz, 2, "python", "-m", "scripts.video", "montar", "p.json", "final")
            self.assertTrue(r.render_ativo(raiz))
            processo(raiz, os.getpid(), "python", "-m", "scripts.video", "montar", "p.json", "final")
            os.remove(os.path.join(raiz, "2", "cmdline"))
            self.assertFalse(r.render_ativo(raiz))
        self.assertFalse(r.render_ativo("/nao/existe"))

    def test_prefixo_so_com_render_ativo(self):
        with mock.patch.object(r, "render_ativo", return_value=True):
            self.assertEqual(r.prefixo_dos_outros(8), "taskset -c 6-7 ")
            self.assertEqual(r.prefixo_dos_outros(2), "")
        with mock.patch.object(r, "render_ativo", return_value=False):
            self.assertEqual(r.prefixo_dos_outros(8), "")

    def test_comando_montar_fixa_antes_de_montar(self):
        from scripts.video import cli
        ordem = []
        args = mock.Mock(parte="p.json", etapa="final", extras=[], raiz=".", seguir=False, padrao=None)
        with mock.patch.object(r, "fixar_render", side_effect=lambda e: ordem.append(("fixar", e))), \
                mock.patch("scripts.video.montar.comando.montar", side_effect=lambda *a: ordem.append("montar") or 0):
            self.assertEqual(cli.comando_montar(args), 0)
        self.assertEqual(ordem, [("fixar", "final"), "montar"])


if __name__ == "__main__":
    unittest.main()
