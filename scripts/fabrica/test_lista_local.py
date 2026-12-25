import io
import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from scripts.fabrica import ligar, lista_local
from scripts.freios.instalar import RAIZ, Falha

PRIVADO = "dono/projeto-secreto"


class ListaLocal(unittest.TestCase):
    def setUp(self):
        pasta = tempfile.TemporaryDirectory()
        self.addCleanup(pasta.cleanup)
        self.arquivo = Path(pasta.name) / "lista-local.json"
        ambiente = mock.patch.dict(os.environ, {lista_local.VARIAVEL: str(self.arquivo)})
        ambiente.start()
        self.addCleanup(ambiente.stop)

    def guardar(self, ligado=True):
        self.arquivo.write_text(json.dumps({"repos": {PRIVADO: {"ligado": ligado, "excecoes": {}}}}), encoding="utf-8")

    def ligar_simulando(self, slug=PRIVADO, preparar=None):
        saida = io.StringIO()
        with mock.patch.object(ligar, "preparar_pasta", preparar or (lambda *_: "main")):
            ligar.ligar(slug, "v0", simular=True, saida=saida)
        return saida.getvalue()

    def test_sem_a_lista_local_nada_muda(self):
        self.assertEqual(lista_local.ler(), {"repos": {}})

    def test_repo_so_da_lista_local_liga_e_o_nome_nao_aparece_na_saida(self):
        self.guardar()
        texto = self.ligar_simulando()
        self.assertIn("faria: uma PR em", texto)
        self.assertNotIn("projeto-secreto", texto)
        self.assertIn(lista_local.ROTULO, texto)

    def test_erro_do_comando_nao_vaza_o_nome(self):
        self.guardar()

        def quebra(slug, *_):
            raise Falha(f"gh repo clone {slug} /tmp/x falhou: repositório {slug} não achado")

        with self.assertRaises(Falha) as erro:
            self.ligar_simulando(preparar=quebra)
        self.assertNotIn("projeto-secreto", str(erro.exception))
        self.assertIsNone(erro.exception.__cause__)

    def test_desligado_na_lista_local_recusa_sem_o_nome(self):
        self.guardar(ligado=False)
        with self.assertRaises(Falha) as erro:
            self.ligar_simulando()
        self.assertNotIn("projeto-secreto", str(erro.exception))

    def test_repo_fora_das_duas_listas_continua_recusado(self):
        self.guardar()
        with self.assertRaises(Falha):
            self.ligar_simulando("dono/outro")

    def test_repo_da_lista_publica_continua_com_o_nome(self):
        publico = "vinicius928e8r84/fabrica-teste"
        self.assertIn(publico, self.ligar_simulando(publico))

    def test_a_lista_local_fica_fora_do_git(self):
        feito = subprocess.run(["git", "check-ignore", "-q", str(lista_local.CAMINHO.relative_to(RAIZ))], cwd=RAIZ, check=False)
        self.assertEqual(feito.returncode, 0)


if __name__ == "__main__":
    unittest.main()
