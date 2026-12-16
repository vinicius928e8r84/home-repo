import json
import os
import tempfile
import unittest
from unittest import mock

from scripts.video import inventario

DURACOES = {"a.mp4": 100.0, "a-iso.mkv": 99.9, "b.mp4": 20.25}


def duracao_falsa(caminho):
    nome = os.path.basename(caminho)
    return (DURACOES[nome], None) if nome in DURACOES else (None, "Invalid data found")


class InventarioDeUmaPasta(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.pasta = os.path.join(self.tmp.name, "gravacao")
        self.escrever("s1/a.mp4", b"aaa")
        self.escrever("s1/a-iso.mkv", b"bbbb")
        self.escrever("s2/b.mp4", b"cc")
        self.escrever("s2/notas.txt", b"nao e video")
        patch = mock.patch.object(inventario, "duracao_s", duracao_falsa)
        patch.start()
        self.addCleanup(patch.stop)

    def escrever(self, relativo, conteudo, raiz=None):
        caminho = os.path.join(raiz or self.pasta, relativo)
        os.makedirs(os.path.dirname(caminho), exist_ok=True)
        with open(caminho, "wb") as arquivo:
            arquivo.write(conteudo)

    def test_lista_so_midia_agrupada_por_sessao(self):
        resultado = inventario.inventariar(self.pasta)
        self.assertEqual([s["sessao"] for s in resultado["sessoes"]], ["s1", "s2"])
        self.assertEqual(resultado["totais"]["arquivos"], 3)

    def test_sessao_dura_o_mais_longo_dos_seus_arquivos(self):
        resultado = inventario.inventariar(self.pasta)
        self.assertEqual([s["duracao_s"] for s in resultado["sessoes"]], [100.0, 20.25])
        self.assertEqual(resultado["totais"]["duracao_s"], 120.25)
        self.assertEqual(resultado["totais"]["duracao_min"], 2.0)

    def test_sha256_e_bytes_de_cada_arquivo(self):
        resultado = inventario.inventariar(self.pasta)
        a = resultado["sessoes"][0]["arquivos"][1]
        self.assertEqual(a["arquivo"], os.path.join("s1", "a.mp4"))
        self.assertEqual(a["sha256"], "9834876dcfb05cb167a5c24953eba58c4ac89b1adf57f28f2f9d09af107ee8f0")
        self.assertEqual(a["bytes"], 3)
        self.assertEqual(a["onde"], os.path.join(os.path.abspath(self.pasta), "s1", "a.mp4"))

    def test_arquivo_sem_duracao_sai_com_o_motivo_e_aparece_nos_totais(self):
        self.escrever("s3/quebrado.mp4", b"x")
        resultado = inventario.inventariar(self.pasta)
        quebrado = resultado["sessoes"][2]["arquivos"][0]
        self.assertIsNone(quebrado["duracao_s"])
        self.assertEqual(quebrado["erro"], "Invalid data found")
        self.assertEqual(resultado["totais"]["sem_duracao"], [os.path.join("s3", "quebrado.mp4")])

    def test_sem_copia_o_campo_fica_nulo(self):
        resultado = inventario.inventariar(self.pasta)
        self.assertIsNone(resultado["sessoes"][0]["arquivos"][0]["copia"])
        self.assertEqual(resultado["totais"]["copias_conferidas"], 0)

    def test_copia_confirma_so_com_tamanho_e_sha256_iguais(self):
        copia = os.path.join(self.tmp.name, "copia")
        self.escrever("s1/a.mp4", b"aaa", copia)
        self.escrever("s1/a-iso.mkv", b"bbbX", copia)
        resultado = inventario.inventariar(self.pasta, copia)
        copias = {a["arquivo"]: a["copia"] for s in resultado["sessoes"] for a in s["arquivos"]}
        self.assertTrue(copias[os.path.join("s1", "a.mp4")]["confirmada"])
        self.assertEqual(copias[os.path.join("s1", "a-iso.mkv")]["motivo"], "o sha256 da cópia é outro")
        self.assertEqual(copias[os.path.join("s2", "b.mp4")]["motivo"], "o arquivo não existe na cópia")
        self.assertEqual((resultado["totais"]["copias_confirmadas"], resultado["totais"]["copias_conferidas"]), (1, 3))

    def test_copia_de_outro_tamanho_nao_confirma(self):
        copia = os.path.join(self.tmp.name, "copia")
        self.escrever("s2/b.mp4", b"ccc", copia)
        copias = inventario.confirmar_copia(os.path.join("s2", "b.mp4"), copia, "x", 2)
        self.assertEqual(copias["motivo"], "o tamanho da cópia é outro")

    def test_escrever_grava_json_legivel(self):
        saida = os.path.join(self.tmp.name, "parte", "originais.json")
        inventario.escrever(inventario.inventariar(self.pasta), saida)
        with open(saida, encoding="utf-8") as arquivo:
            self.assertEqual(json.load(arquivo)["totais"]["sessoes"], 2)

    def test_resumo_diz_sessoes_e_minutos_com_virgula(self):
        resumo = inventario.resumo(inventario.inventariar(self.pasta))
        self.assertEqual(resumo, "2 sessões, 3 arquivos, 2,0 min (2 min 0 s)")

    def test_minutos_cortam_no_decimo_em_vez_de_arredondar(self):
        totais = inventario.totais([{"sessao": "x", "duracao_s": 2781.0, "arquivos": []}])
        self.assertEqual(totais["duracao_min"], 46.3)


if __name__ == "__main__":
    unittest.main()
