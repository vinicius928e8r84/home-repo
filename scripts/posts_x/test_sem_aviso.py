import contextlib
import io
import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

from scripts.posts_x import __main__ as linha_de_comando
from scripts.posts_x import mao


class TesteNaoAvisaNinguem(unittest.TestCase):
    def test_com_teste_carregado_nenhum_aviso_sai(self):
        with mock.patch.object(mao.subprocess, "run") as rodar, contextlib.redirect_stdout(io.StringIO()):
            respostas = (mao.avisar("um"), mao.avisar("dois", "home-x-posts"), linha_de_comando.avisar("três"))
        self.assertEqual((respostas, rodar.call_count), ((False, False, False), 0))

    def test_fora_de_teste_o_aviso_vai_pelo_crew(self):
        with mock.patch.object(mao, "em_teste", lambda: False), mock.patch.object(mao.subprocess, "run") as rodar:
            rodar.return_value.returncode = 0
            self.assertTrue(mao.avisar("um", "home-x-posts"))
        self.assertEqual(rodar.call_args.args[0][1:], [str(mao.CREW), "tell", "home-x-posts", "um"])

    def test_no_app_carregado_fora_de_teste_o_bloqueio_nao_vale(self):
        codigo = "from scripts.posts_x import __main__, app, mao, robo_pc; print(mao.em_teste())"
        raiz = Path(__file__).parents[2]
        feito = subprocess.run([sys.executable, "-c", codigo], cwd=raiz, capture_output=True, text=True, timeout=120, check=False)
        self.assertEqual((feito.returncode, feito.stdout.strip()), (0, "False"), feito.stderr)
