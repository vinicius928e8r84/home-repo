import os
import stat
import subprocess
import tempfile
import types
import unittest
from unittest import mock

from scripts import crew_pasta
from scripts.crew_pasta import pasta_temporaria
from scripts.test_crew import CrewCase


class Apagar(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="crew-pasta-")
        self.addCleanup(crew_pasta.apagar, self.tmp, True)

    def test_apaga_arquivo_so_de_leitura_e_um_repo_git(self):
        os.makedirs(os.path.join(self.tmp, "a", "b"))
        arquivo = os.path.join(self.tmp, "a", "b", "travado.txt")
        with open(arquivo, "w") as f:
            f.write("x")
        os.chmod(arquivo, stat.S_IREAD)
        subprocess.run(["git", "init", "-q", "--bare", os.path.join(self.tmp, "origem.git")], check=True)
        subprocess.run(["git", "-C", os.path.join(self.tmp, "origem.git"), "hash-object", "-w", "--stdin"], input="conteudo", text=True,
                       check=True, capture_output=True)
        crew_pasta.apagar(self.tmp)
        self.assertFalse(os.path.exists(self.tmp))

    def test_caminho_que_nao_existe_nao_e_erro(self):
        crew_pasta.apagar(os.path.join(self.tmp, "nada"))

    def test_sem_tolerancia_o_erro_aparece(self):
        original = crew_pasta.shutil
        crew_pasta.shutil = types.SimpleNamespace(rmtree=self.falhar)
        self.addCleanup(setattr, crew_pasta, "shutil", original)
        with self.assertRaises(OSError):
            crew_pasta.apagar(self.tmp)
        crew_pasta.apagar(self.tmp, tolerante=True)
        self.assertTrue(os.path.exists(self.tmp))

    def falhar(self, *argumentos, **opcoes):
        raise PermissionError("em uso")


class NadaSobra(unittest.TestCase):
    def test_um_teste_do_crew_nao_deixa_a_pasta_no_temp(self):
        class Caso(CrewCase):
            def test_nada(self):
                self.commit(self.repo, "outro")

        caso = Caso("test_nada")
        resultado = caso.run()
        self.assertTrue(resultado.wasSuccessful(), resultado.errors + resultado.failures)
        self.assertFalse(os.path.exists(caso.tmp))

    def test_a_pasta_temporaria_some_no_fim_do_teste(self):
        class Caso(unittest.TestCase):
            def test_nada(self):
                self.pasta = pasta_temporaria(self, "crew-pasta-")
                os.makedirs(os.path.join(self.pasta, "x"))

        caso = Caso("test_nada")
        self.assertTrue(caso.run().wasSuccessful())
        self.assertFalse(os.path.exists(caso.pasta))


class AmbienteDaMaquina(unittest.TestCase):
    def test_o_crew_da_maquina_nao_vaza_para_o_teste_e_volta_no_fim(self):
        class Caso(CrewCase):
            def test_nada(self):
                self.visto = {nome: os.environ.get(nome) for nome in ("CREW_CHIEF_EM", "CREW_CHIEF_AQUI", "CREW_STATE_FILE")}
                self.destino = self.crew.module("crew_empurrar").destino()

        with mock.patch.dict(os.environ, CREW_CHIEF_EM="vps", CREW_CHIEF_AQUI="1", CREW_STATE_FILE="x"):
            caso = Caso("test_nada")
            resultado = caso.run()
            self.assertEqual(os.environ["CREW_CHIEF_EM"], "vps")
        self.assertTrue(resultado.wasSuccessful(), resultado.errors + resultado.failures)
        self.assertEqual(caso.visto, dict(CREW_CHIEF_EM=None, CREW_CHIEF_AQUI=None, CREW_STATE_FILE=None))
        self.assertIsNone(caso.destino)
