import unittest

from scripts.freios import tamanho
from scripts.freios.apoio_de_teste import contexto_de_memoria

MIL_E_UMA = "x\n" * 1001


class TesteDasBordasDoTamanho(unittest.TestCase):
    def verificar(self, arquivos):
        return tamanho.verificar(contexto_de_memoria(arquivos))

    def test_extensao_em_maiuscula_tambem_tem_teto_de_linhas(self):
        achados = self.verificar({"GRANDE.PY": MIL_E_UMA, "Tela.Ts": MIL_E_UMA})
        self.assertEqual([a.arquivo for a in achados], ["GRANDE.PY", "Tela.Ts"])

    def test_cada_extensao_de_codigo_tem_teto_de_linhas(self):
        for extensao in (".py", ".ts", ".mts", ".js", ".mjs", ".cjs", ".sh", ".ps1"):
            with self.subTest(extensao=extensao):
                self.assertEqual(len(self.verificar({"grande" + extensao: MIL_E_UMA})), 1)

    def test_a_medida_de_cada_achado_e_a_que_estourou(self):
        gordo_e_comprido = "y" * 20000 + "\n" + "x\n" * 1000
        achados = self.verificar({"grande.py": gordo_e_comprido})
        self.assertEqual([a.medida for a in achados], [22001, 1001])

    def test_bytes_e_linhas_de_cada_arquivo_ficam_em_grupos_separados(self):
        gordo_e_comprido = "y" * 20000 + "\n" + "x\n" * 1000
        achados = self.verificar({"a.py": gordo_e_comprido, "b.py": gordo_e_comprido})
        chaves = [a.grupo or a.arquivo for a in achados]
        self.assertEqual(chaves, ["a.py", "a.py#linhas", "b.py", "b.py#linhas"])

    def test_binario_nao_esconde_os_arquivos_seguintes(self):
        achados = self.verificar({"a.png": b"\x89PNG\0\xff", "b.py": MIL_E_UMA})
        self.assertEqual([a.arquivo for a in achados], ["b.py"])


if __name__ == "__main__":
    unittest.main()
