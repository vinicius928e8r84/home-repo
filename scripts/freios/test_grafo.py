import unittest

from scripts.freios import grafo


def repositorio(arquivos):
    return grafo.Repositorio(list(arquivos), lambda c: arquivos[c].encode() if isinstance(arquivos, dict) else b"")


def fechamento_de(arquivos, alvo):
    return repositorio(arquivos).fechamento(alvo)


class TesteDaAnalise(unittest.TestCase):
    def test_import_simples_e_de_origem(self):
        analise = grafo.analisar("a/b.py", "import x.y\nfrom z import w, v\n")
        self.assertEqual(analise.modulos, {"x.y", "z", "z.w", "z.v"})

    def test_import_relativo_resolve_contra_o_pacote_do_arquivo(self):
        analise = grafo.analisar("p/q/m.py", "from . import irmao\nfrom .. import tio\nfrom .vizinho import coisa\n")
        self.assertIn("p.q.irmao", analise.modulos)
        self.assertIn("p.tio", analise.modulos)
        self.assertIn("p.q.vizinho.coisa", analise.modulos)

    def test_import_relativo_dentro_de_init_usa_o_proprio_pacote(self):
        analise = grafo.analisar("p/q/__init__.py", "from . import irmao\n")
        self.assertIn("p.q.irmao", analise.modulos)

    def test_import_module_com_texto_fixo_conta_como_import(self):
        analise = grafo.analisar("a.py", 'import importlib\nimportlib.import_module("p.q")\n__import__("r.s")\n')
        self.assertEqual(analise.incertezas, ())
        self.assertTrue({"p.q", "r.s"} <= analise.modulos)

    def test_import_module_com_prefixo_fixo_abre_o_pacote_todo(self):
        analise = grafo.analisar("a.py", 'import importlib\nimportlib.import_module(f"p.q.{nome}")\n')
        self.assertEqual(analise.prefixos, {"p.q."})
        self.assertEqual(analise.incertezas, ())

    def test_import_module_sem_nome_fixo_deixa_o_fechamento_incerto(self):
        analise = grafo.analisar("a.py", "import importlib\nimportlib.import_module(nome)\n")
        self.assertEqual(len(analise.incertezas), 1)

    def test_nome_de_irmao_citado_em_texto_entra_no_fechamento(self):
        repo = repositorio({"d/__init__.py": "", "d/a.py": "carrega = lambda n: n\ncarrega('b')\n", "d/b.py": "", "d/c.py": ""})
        self.assertEqual(repo.fechamento("d/a.py").arquivos, {"d/__init__.py", "d/a.py", "d/b.py"})

    def test_import_simples_de_modulo_da_mesma_pasta_entra_no_fechamento(self):
        repo = repositorio({"d/a.py": "def f():\n    import b\n", "d/b.py": ""})
        self.assertEqual(repo.fechamento("d/a.py").arquivos, {"d/a.py", "d/b.py"})

    def test_pasta_citada_traz_os_arquivos_dela_menos_os_testes(self):
        repo = repositorio({"d/a.py": "x = 'dados/'\n", "dados/um.txt": "", "dados/test_x.py": ""})
        self.assertEqual(repo.fechamento("d/a.py").arquivos, {"d/a.py", "dados/um.txt"})

    def test_codigo_que_nao_compila_deixa_o_fechamento_incerto(self):
        self.assertEqual(len(grafo.analisar("a.py", "def (:\n").incertezas), 1)

    def test_texto_com_modulo_e_com_from_import_dentro_de_string(self):
        analise = grafo.analisar("a.py", 'P = "from scripts.video import audio, voz\\nprint(1)"\nQ = "-m scripts.video.votar"\n')
        self.assertTrue({"scripts.video.audio", "scripts.video.voz", "scripts.video.votar"} <= analise.modulos)

    def test_caminhos_variaveis_de_ambiente_e_absolutos(self):
        fonte = 'import os\nA = "dados/x.json"\nB = os.environ.get("MINHA_VARIAVEL")\nC = "/home/alguem/modelo.bin"\nD = "/tmp/x/y"\n'
        analise = grafo.analisar("a.py", fonte)
        self.assertIn("dados/x.json", analise.caminhos)
        self.assertIn("MINHA_VARIAVEL", analise.variaveis)
        self.assertEqual(analise.absolutos, {"/home/alguem/modelo.bin"})

    def test_json_de_ida_e_volta(self):
        analise = grafo.analisar("a.py", 'import os\nX = "d/y.json"\nos.getenv("ABC_DEF")\n')
        self.assertEqual(grafo.Analise.de_json(analise.para_json()), analise)


class TesteDoFechamento(unittest.TestCase):
    def test_segue_imports_transitivos_e_inicializadores_dos_pacotes(self):
        arquivos = {
            "pkg/__init__.py": "", "pkg/t.py": "from pkg import meio\n", "pkg/meio.py": "from pkg.sub import folha\n",
            "pkg/sub/__init__.py": "", "pkg/sub/folha.py": "X = 1\n", "pkg/solto.py": "",
        }
        achados = fechamento_de(arquivos, "pkg/t.py").arquivos
        self.assertEqual(achados, {"pkg/t.py", "pkg/__init__.py", "pkg/meio.py", "pkg/sub/__init__.py", "pkg/sub/folha.py"})

    def test_ciclo_de_imports_termina(self):
        arquivos = {"p/__init__.py": "", "p/a.py": "from p import b\n", "p/b.py": "from p import a\n"}
        self.assertEqual(fechamento_de(arquivos, "p/a.py").arquivos, {"p/__init__.py", "p/a.py", "p/b.py"})

    def test_arquivo_de_dados_citado_por_caminho_entra_no_fechamento(self):
        arquivos = {"p/__init__.py": "", "p/t.py": 'N = "dados.json"\n', "p/dados.json": "{}"}
        self.assertIn("p/dados.json", fechamento_de(arquivos, "p/t.py").arquivos)

    def test_pasta_citada_traz_os_arquivos_dela(self):
        arquivos = {"p/__init__.py": "", "p/t.py": 'N = "exemplos/"\n', "p/exemplos/a.txt": "1", "p/exemplos/b/c.txt": "2"}
        achados = fechamento_de(arquivos, "p/t.py").arquivos
        self.assertTrue({"p/exemplos/a.txt", "p/exemplos/b/c.txt"} <= achados)

    def test_script_citado_por_caminho_entra_com_os_imports_dele(self):
        arquivos = {
            "s/__init__.py": "", "s/t.py": 'CMD = ["python", "s/ferramenta.py"]\n', "s/ferramenta.py": "from s import lib\n",
            "s/lib.py": "",
        }
        self.assertTrue({"s/ferramenta.py", "s/lib.py"} <= fechamento_de(arquivos, "s/t.py").arquivos)

    def test_prefixo_dinamico_traz_o_pacote(self):
        arquivos = {
            "s/__init__.py": "", "s/t.py": 'import importlib\nimportlib.import_module(f"s.cmds.{n}")\n',
            "s/cmds/__init__.py": "", "s/cmds/um.py": "", "s/cmds/dois.py": "",
        }
        self.assertTrue({"s/cmds/um.py", "s/cmds/dois.py"} <= fechamento_de(arquivos, "s/t.py").arquivos)

    def test_incerteza_de_um_modulo_do_fechamento_chega_ao_teste(self):
        arquivos = {"s/__init__.py": "", "s/t.py": "from s import m\n", "s/m.py": "import importlib\nimportlib.import_module(x)\n"}
        incertezas = fechamento_de(arquivos, "s/t.py").incertezas
        self.assertEqual(len(incertezas), 1)
        self.assertIn("s/m.py", incertezas[0])

    def test_variaveis_e_absolutos_sobem_pelo_fechamento(self):
        arquivos = {"s/__init__.py": "", "s/t.py": "from s import m\n", "s/m.py": 'import os\nos.environ.get("UMA_VARIAVEL")\nP = "/mnt/x.bin"\n'}
        achado = fechamento_de(arquivos, "s/t.py")
        self.assertIn("UMA_VARIAVEL", achado.variaveis)
        self.assertEqual(achado.absolutos, {"/mnt/x.bin"})

    def test_candidatos_de_existencia_vem_dos_caminhos_citados(self):
        arquivos = {"s/__init__.py": "", "s/t.py": 'P = "talvez/existe.json"\n'}
        achado = fechamento_de(arquivos, "s/t.py")
        self.assertTrue({"s/talvez/existe.json", "talvez/existe.json"} <= achado.candidatos)


class MemoriaFalsa:
    def __init__(self):
        self.itens = {}
        self.consultas = 0

    def obter(self, sha):
        self.consultas += 1
        return self.itens.get(sha)

    def guardar(self, sha, analise):
        self.itens[sha] = analise


class TesteDaMemoria(unittest.TestCase):
    def test_a_analise_guardada_e_reaproveitada_para_o_mesmo_conteudo(self):
        memoria = MemoriaFalsa()
        arquivos = {"a/__init__.py": "", "a/m.py": "import os\n"}
        grafo.Repositorio(arquivos, lambda c: arquivos[c].encode(), memoria).analise("a/m.py")
        self.assertEqual(len(memoria.itens), 1)
        chamadas = []
        segundo = grafo.Repositorio(arquivos, lambda c: chamadas.append(c) or arquivos[c].encode(), memoria)
        self.assertEqual(segundo.analise("a/m.py").modulos, {"os"})
        self.assertEqual(len(memoria.itens), 1)

    def test_conteudo_novo_nao_usa_a_analise_velha(self):
        memoria = MemoriaFalsa()
        grafo.Repositorio({"m.py": ""}, lambda c: b"import os\n", memoria).analise("m.py")
        achado = grafo.Repositorio({"m.py": ""}, lambda c: b"import sys\n", memoria).analise("m.py")
        self.assertEqual(achado.modulos, {"sys"})


if __name__ == "__main__":
    unittest.main()
