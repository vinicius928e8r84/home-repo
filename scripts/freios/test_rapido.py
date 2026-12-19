import json
import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from scripts.freios import chave, dados, rapido
from scripts.freios.apoio_do_cache import ARQUIVOS, SO_SEM_RASTREADOR, TESTE_SIMPLES, RepositorioComCache

TODOS = {"test_meio.py", "test_dados.py", "test_outro.py"}


def versoes_a():
    return ["pacote==1.0"]


def versoes_b():
    return ["pacote==2.0"]


def sem_a_parte(parte):
    return tuple(p for p in chave.PARTES if p is not parte)


class Base(unittest.TestCase):
    def setUp(self):
        self.projeto = RepositorioComCache()
        self.addCleanup(self.projeto.limpar)


class TesteDaFolhaEDosImportadores(Base):
    def cenario(self):
        primeira = self.projeto.rodar()
        self.projeto.escrever("pkg/folha.py", "def valor():\n    return 20\n")
        return primeira, self.projeto.rodar()

    def test_a_primeira_rodada_roda_tudo_e_grava_so_o_que_passou(self):
        primeira = self.projeto.rodar()
        self.assertEqual(primeira.rodados, TODOS)
        self.assertEqual(primeira.falhas, {})
        self.assertEqual(len(self.projeto.registros()), 3)

    def test_sem_mudar_nada_nenhum_teste_roda(self):
        self.projeto.rodar()
        segunda = self.projeto.rodar()
        self.assertEqual(segunda.rodados, set())
        self.assertEqual(segunda.do_cache, TODOS)

    def test_mudar_uma_folha_roda_o_teste_de_quem_a_importa_e_pega_o_defeito_plantado(self):
        _, segunda = self.cenario()
        self.assertEqual(segunda.rodados, {"test_meio.py"})
        self.assertIn("test_meio.py", segunda.falhas)
        self.assertIn("40 != 2", segunda.falhas["test_meio.py"].saida)
        self.assertEqual(segunda.do_cache, {"test_dados.py", "test_outro.py"})

    def test_teste_que_falhou_nao_vira_aprovacao_e_roda_de_novo(self):
        self.cenario()
        terceira = self.projeto.rodar()
        self.assertEqual(terceira.rodados, {"test_meio.py"})
        self.assertIn("test_meio.py", terceira.falhas)

    def test_desfazer_a_mudanca_volta_ao_conteudo_aprovado_e_vem_do_cache(self):
        self.cenario()
        self.projeto.escrever("pkg/folha.py", ARQUIVOS["pkg/folha.py"])
        quarta = self.projeto.rodar()
        self.assertEqual(quarta.rodados, set())
        self.assertEqual(quarta.falhas, {})

    def test_conserto_diferente_do_original_roda_e_vira_a_nova_aprovacao(self):
        self.cenario()
        self.projeto.escrever("pkg/meio.py", "from pkg import folha\n\n\ndef dobro():\n    return 2 + 0 * folha.valor()\n")
        quarta = self.projeto.rodar()
        self.assertEqual(quarta.rodados, {"test_meio.py"})
        self.assertEqual(quarta.falhas, {})
        self.assertEqual(self.projeto.rodar().rodados, set())

    def test_mutante_chave_sem_o_fechamento_deixa_o_defeito_passar_e_e_morto_por_este_teste(self):
        with mock.patch.object(chave, "PARTES", sem_a_parte(chave.parte_do_fechamento)):
            _, segunda = self.cenario()
        self.assertNotIn("test_meio.py", segunda.rodados)
        self.assertEqual(segunda.falhas, {})


class TesteDoArquivoDeDados(Base):
    def cenario(self):
        self.projeto.rodar()
        self.projeto.escrever("pkg/dados.txt", "quebrado\n")
        return self.projeto.rodar()

    def test_mudar_o_arquivo_que_o_teste_le_roda_so_esse_teste(self):
        segunda = self.cenario()
        self.assertEqual(segunda.rodados, {"test_dados.py"})
        self.assertIn("test_dados.py", segunda.falhas)

    def test_a_leitura_foi_gravada_como_dado_do_teste(self):
        self.projeto.rodar()
        gravados = [dados.Dados.de_json(json.loads(r.read_text())["dados"]) for r in self.projeto.registros()]
        self.assertIn("pkg/dados.txt", [a for g in gravados for a in g.arquivos])

    def test_mutante_chave_sem_os_dados_nao_ve_a_mudanca_e_e_morto_por_este_teste(self):
        with mock.patch.object(chave, "PARTES", sem_a_parte(chave.parte_dos_dados)):
            segunda = self.cenario()
        self.assertNotIn("test_dados.py", segunda.rodados)
        self.assertEqual(segunda.falhas, {})

    def test_criar_um_arquivo_na_pasta_que_o_teste_lista_roda_o_teste(self):
        listagem = (
            "import os\nimport unittest\n\n\nclass T(unittest.TestCase):\n    def test_lista(self):\n"
            "        self.assertLess(len(os.listdir(os.path.dirname(__file__))), 50)\n"
        )
        self.projeto.escrever("pkg/test_lista.py", listagem)
        self.projeto.repo.git("add", "pkg/test_lista.py")
        self.projeto.rodar()
        self.projeto.escrever("pkg/novo.txt", "x")
        self.assertIn("test_lista.py", self.projeto.rodar().rodados)


class TesteDasVersoes(Base):
    def cenario(self):
        self.projeto.rodar(versoes=versoes_a)
        return self.projeto.rodar(versoes=versoes_b)

    def test_mudar_a_versao_de_um_pacote_roda_tudo_de_novo(self):
        self.projeto.rodar(versoes=versoes_a)
        self.assertEqual(self.projeto.rodar(versoes=versoes_a).rodados, set())
        self.assertEqual(self.projeto.rodar(versoes=versoes_b).rodados, TODOS)

    def test_mutante_chave_sem_as_versoes_nao_percebe_o_pacote_novo_e_e_morto_por_este_teste(self):
        with mock.patch.object(rapido.ambiente, "impressao", lambda *args, **kwargs: "fixa"):
            segunda = self.cenario()
        self.assertEqual(segunda.rodados, set())


class TesteDoAmbienteEDosFilhos(Base):
    LE_O_CI = (
        "import os\nimport unittest\n\n\nclass T(unittest.TestCase):\n    def test_a(self):\n"
        "        os.environ.get(''.join(['C', 'I']))\n"
    )
    FILHO_QUE_LE_JSON = (
        "import subprocess\nimport sys\nimport unittest\n\n\nclass T(unittest.TestCase):\n    def test_a(self):\n"
        "        programa = 'import json; json.load(open(\"pkg/\" + \"dados\" + \".json\"))'\n"
        "        subprocess.run([sys.executable, '-c', programa], check=True)\n"
    )

    CHAMA_FFMPEG = (
        "import subprocess\nimport unittest\n\n\nclass T(unittest.TestCase):\n    def test_a(self):\n"
        "        subprocess.run(['ffmpeg'], capture_output=True)\n"
    )
    FILHO_QUE_CRIA = (
        "import subprocess\nimport sys\nimport unittest\n\n\nclass T(unittest.TestCase):\n    def test_a(self):\n"
        "        subprocess.run([sys.executable, '-c', 'open(\\'pkg/saida.txt\\', \\'w\\').write(\\'x\\')'], check=True)\n"
    )

    def test_variavel_de_ambiente_lida_com_nome_montado_em_execucao_roda_de_novo(self):
        self.projeto.escrever("pkg/test_ci.py", self.LE_O_CI)
        self.projeto.repo.git("add", "pkg/test_ci.py")
        self.projeto.rodar()
        self.assertEqual(self.projeto.rodar().rodados, set())
        with mock.patch.dict("os.environ", {"CI": "1"}):
            self.assertIn("test_ci.py", self.projeto.rodar().rodados)

    def test_mutante_chave_so_com_nomes_literais_deixa_o_ci_passar_e_e_morto_por_este_teste(self):
        self.projeto.escrever("pkg/test_ci.py", self.LE_O_CI)
        self.projeto.repo.git("add", "pkg/test_ci.py")
        with mock.patch.object(rapido.chave, "PARTES", sem_a_parte(chave.parte_das_variaveis)):
            self.projeto.rodar()
        with mock.patch.object(rapido.chave, "PARTES", sem_a_parte(chave.parte_das_variaveis)), mock.patch.dict("os.environ", {"CI": "1"}):
            self.assertNotIn("test_ci.py", self.projeto.rodar().rodados)

    def adicionar(self, nome, conteudo):
        self.projeto.escrever(f"pkg/{nome}", conteudo)
        self.projeto.repo.git("add", f"pkg/{nome}")

    @SO_SEM_RASTREADOR
    def test_json_lido_so_pelo_filho_python_com_caminho_montado_roda_de_novo(self):
        self.adicionar("dados.json", "{}")
        self.adicionar("test_filho.py", self.FILHO_QUE_LE_JSON)
        self.projeto.rodar()
        self.assertNotIn("test_filho.py", self.projeto.rodar().rodados)
        self.projeto.escrever("pkg/dados.json", "{")
        rodada = self.projeto.rodar()
        self.assertIn("test_filho.py", rodada.rodados)
        self.assertIn("test_filho.py", rodada.falhas)

    def test_sem_strace_o_filho_roda_sempre_e_nao_volta_do_cache(self):
        self.adicionar("dados.json", "{}")
        self.adicionar("test_filho.py", self.FILHO_QUE_LE_JSON)
        with mock.patch.object(rapido.executor, "strace_disponivel", return_value=False):
            self.projeto.rodar()
            self.assertIn("test_filho.py", self.projeto.rodar().rodados)

    @SO_SEM_RASTREADOR
    def test_mutante_ignorar_o_rastro_deixa_o_json_do_filho_passar_e_e_morto_por_este_teste(self):
        self.adicionar("dados.json", "{}")
        self.adicionar("test_filho.py", self.FILHO_QUE_LE_JSON)
        with mock.patch.object(rapido.rastro, "ler", return_value=[("exec", "/usr/bin/python3", True)]):
            self.projeto.rodar()
            self.projeto.escrever("pkg/dados.json", "{")
            self.assertNotIn("test_filho.py", self.projeto.rodar().rodados)

    @SO_SEM_RASTREADOR
    def test_binario_trocado_no_path_roda_de_novo(self):
        with tempfile.TemporaryDirectory() as pasta:
            falso = Path(pasta, "ffmpeg")
            falso.write_text("#!/bin/sh\necho 1\n")
            falso.chmod(0o755)
            self.adicionar("test_bin.py", self.CHAMA_FFMPEG)
            with mock.patch.dict("os.environ", {"PATH": pasta + os.pathsep + os.environ["PATH"]}):
                self.projeto.rodar()
                self.assertNotIn("test_bin.py", self.projeto.rodar().rodados)
                falso.write_text("#!/bin/sh\necho 2\n")
                self.assertIn("test_bin.py", self.projeto.rodar().rodados)

    @SO_SEM_RASTREADOR
    def test_binario_novo_antes_no_path_roda_de_novo(self):
        with tempfile.TemporaryDirectory() as pasta:
            self.adicionar("test_bin.py", self.CHAMA_FFMPEG)
            with mock.patch.dict("os.environ", {"PATH": pasta + os.pathsep + os.environ["PATH"]}):
                self.projeto.rodar()
                self.assertNotIn("test_bin.py", self.projeto.rodar().rodados)
                falso = Path(pasta, "ffmpeg")
                falso.write_text("#!/bin/sh\necho 1\n")
                falso.chmod(0o755)
                self.assertIn("test_bin.py", self.projeto.rodar().rodados)

    @SO_SEM_RASTREADOR
    def test_filho_que_cria_arquivo_no_repositorio_roda_sempre(self):
        self.adicionar("test_cria.py", self.FILHO_QUE_CRIA)
        self.projeto.rodar()
        self.assertIn("test_cria.py", self.projeto.rodar().rodados)

    def test_node_ou_ffmpeg_diferente_roda_tudo_de_novo(self):
        with mock.patch.object(rapido.ambiente, "ferramentas", lambda *a: ["node:1", "ffmpeg:1", "t"]):
            self.projeto.rodar()
            self.assertEqual(self.projeto.rodar().rodados, set())
        with mock.patch.object(rapido.ambiente, "ferramentas", lambda *a: ["node:2", "ffmpeg:1", "t"]):
            self.assertEqual(self.projeto.rodar().rodados, TODOS)


class TesteDoTesteDesconhecido(Base):
    DINAMICO = (
        "import importlib\nimport unittest\n\n\nclass T(unittest.TestCase):\n    def test_a(self):\n"
        "        nome = 'js' + 'on'\n        self.assertTrue(importlib.import_module(nome))\n"
    )
    OCULTO = (
        "import importlib.util\nimport os\nimport sys\nimport unittest\n\n\nclass T(unittest.TestCase):\n"
        "    def test_a(self):\n        aqui = os.path.dirname(__file__)\n        nome = ''.join(['o', 'cul', 'to'])\n"
        "        spec = importlib.util.spec_from_file_location(nome, os.path.join(aqui, nome + '.py'))\n"
        "        modulo = importlib.util.module_from_spec(spec)\n        sys.modules[nome] = modulo\n"
        "        spec.loader.exec_module(modulo)\n        self.assertEqual(modulo.X, 1)\n"
    )
    COM_GIT = (
        "import subprocess\nimport unittest\n\n\nclass T(unittest.TestCase):\n    def test_a(self):\n"
        "        subprocess.run(['git', 'rev-parse', 'HEAD'], check=False, capture_output=True)\n"
    )

    def instalar(self, nome, conteudo, extra=None):
        self.projeto.escrever(f"pkg/{nome}", conteudo)
        self.projeto.repo.git("add", f"pkg/{nome}")
        for caminho, texto in (extra or {}).items():
            self.projeto.repo.adicionar(caminho, texto)

    def rodar_duas_vezes(self):
        self.projeto.rodar()
        return self.projeto.rodar()

    def test_importacao_dinamica_sem_nome_fixo_roda_sempre(self):
        self.instalar("test_dinamico.py", self.DINAMICO)
        segunda = self.rodar_duas_vezes()
        self.assertEqual(segunda.rodados, {"test_dinamico.py"})
        motivo = [d.motivo for d in segunda.decisoes if d.modulo.endswith("test_dinamico.py")][0]
        self.assertIn("incerto", motivo)

    def test_modulo_carregado_que_o_grafo_nao_viu_roda_sempre(self):
        self.instalar("test_oculto.py", self.OCULTO, {"pkg/oculto.py": "X = 1\n"})
        segunda = self.rodar_duas_vezes()
        self.assertEqual(segunda.rodados, {"test_oculto.py"})
        self.assertEqual(segunda.falhas, {})
        self.assertIn("fora do grafo estático", dict(segunda.relatorio.nao_gravados)["pkg/test_oculto.py"])

    def test_teste_que_consulta_o_git_do_repositorio_roda_sempre(self):
        self.instalar("test_git.py", self.COM_GIT)
        self.assertEqual(self.rodar_duas_vezes().rodados, {"test_git.py"})

    def test_mutante_que_abre_o_cache_para_o_desconhecido_e_morto_por_este_teste(self):
        self.instalar("test_dinamico.py", self.DINAMICO)
        with mock.patch.object(rapido, "motivo_de_incerteza", lambda fechamento, anteriores: None):
            segunda = self.rodar_duas_vezes()
        self.assertNotIn("test_dinamico.py", segunda.rodados)


class TesteDoTesteTravado(Base):
    TRAVADO = (
        "import time\nimport unittest\n\n\nclass T(unittest.TestCase):\n    def test_a(self):\n        time.sleep(300)\n"
    )

    def test_teste_que_trava_falha_no_limite_sem_segurar_os_outros(self):
        self.projeto.escrever("pkg/test_trava.py", self.TRAVADO)
        self.projeto.repo.git("add", "pkg/test_trava.py")
        inicio = time.monotonic()
        rodada = self.projeto.rodar(limite=4)
        self.assertLess(time.monotonic() - inicio, 60)
        self.assertEqual(set(rodada.falhas), {"test_trava.py"})
        self.assertIn("limite de 4 s", rodada.falhas["test_trava.py"].motivo)
        self.assertEqual(len(self.projeto.registros()), 3)

    def test_o_que_travou_nao_vira_aprovacao(self):
        self.projeto.escrever("pkg/test_trava.py", self.TRAVADO)
        self.projeto.repo.git("add", "pkg/test_trava.py")
        self.projeto.rodar(limite=4)
        self.assertEqual(self.projeto.rodar(limite=4).rodados, {"test_trava.py"})


class TesteDaSelecao(Base):
    def test_so_entra_modulo_de_teste_dentro_de_pacote(self):
        self.projeto.escrever("solto/test_x.py", TESTE_SIMPLES)
        self.assertEqual(self.projeto.rodar().rodados, TODOS)

    def test_so_restringe_aos_modulos_pedidos(self):
        rodada = self.projeto.rodar(so=["pkg/test_outro.py"])
        self.assertEqual(rodada.rodados, {"test_outro.py"})


if __name__ == "__main__":
    unittest.main()
