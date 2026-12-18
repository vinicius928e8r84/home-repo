import os
import shutil
import tempfile
import unittest

from scripts.video.montar.exige_numpy import exige_numpy

COM_FFMPEG = unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "sem ffmpeg")


def estados(achados):
    return {a.nome: a.estado for a in achados}


@exige_numpy
@COM_FFMPEG
class TesteDeDezSegundos(unittest.TestCase):
    def setUp(self):
        from scripts.video.gravar import midia_de_teste as m, som

        self.m, self.som = m, som
        self.pasta = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.pasta)

    def rodar(self, **voz):
        arquivo = self.m.com_som(self.pasta, "t", [self.m.silencio(), self.m.voz(**voz)])
        return {a.nome: a for a in self.som.teste_de_10s(arquivo, 1)}

    def test_voz_limpa_passa_em_tudo(self):
        self.assertEqual({a.estado for a in self.rodar().values()}, {"ok"})

    def test_ruido_alto_reprova(self):
        self.assertEqual(self.rodar(ruido_db=-35)["ruido"].estado, "falhou")

    def test_voz_fraca_reprova(self):
        self.assertIn("fraca", self.rodar(pico_db=-30)["nivel"].detalhe)

    def test_estouro_reprova(self):
        self.assertEqual(self.rodar(pico_db=6)["estouro"].estado, "falhou")

    def test_filtro_que_corta_reprova(self):
        self.assertEqual(self.rodar(buracos=True)["buracos"].estado, "falhou")

    def test_faixa_que_nao_existe_diz_qual(self):
        arquivo = self.m.com_som(self.pasta, "u", [self.m.voz()])
        from scripts.video.gravar.base import ErroDaGravacao

        with self.assertRaisesRegex(ErroDaGravacao, "faixa de áudio 1"):
            self.som.teste_de_10s(arquivo, 1)


@exige_numpy
@COM_FFMPEG
class SoAVoz(unittest.TestCase):
    def setUp(self):
        from scripts.video.gravar import midia_de_teste as m, som

        self.m, self.som = m, som
        self.pasta = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.pasta)

    def test_computador_calado_passa(self):
        arquivo = self.m.com_som(self.pasta, "a", [self.m.silencio(), self.m.voz()])
        self.assertEqual(self.som.so_a_voz(arquivo, 1, 0).estado, "ok")

    def test_voz_modelo_vazando_para_o_microfone_reprova(self):
        arquivo = self.m.com_som(self.pasta, "b", [self.m.voz() * 0.3, self.m.voz()])
        self.assertIn("vazou", self.som.so_a_voz(arquivo, 1, 0).detalhe)

    def test_som_do_computador_sem_vazamento_reprova_do_mesmo_jeito(self):
        arquivo = self.m.com_som(self.pasta, "c", [self.m.voz(pico_db=-20)[::-1], self.m.voz()])
        self.assertEqual(self.som.so_a_voz(arquivo, 1, 0).estado, "falhou")

    def test_arquivo_sem_a_faixa_do_computador_reprova(self):
        arquivo = self.m.com_som(self.pasta, "d", [self.m.voz()])
        self.assertEqual(self.som.so_a_voz(arquivo, 1, 0).estado, "falhou")


@exige_numpy
@COM_FFMPEG
class ImagemDaTomada(unittest.TestCase):
    def setUp(self):
        from scripts.video.gravar import midia_de_teste as m, quadros

        self.m, self.q = m, quadros
        self.pasta = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.pasta)

    def varrer(self, arquivo):
        sonda = self.q.sondar(arquivo)
        return sonda, self.q.varrer(arquivo, sonda["duracao"])

    def test_imagem_viva_passa(self):
        arquivo = self.m.video_de(self.pasta, "v", "testsrc2", 8, faixas=[self.m.voz(8)])
        _, varredura = self.varrer(arquivo)
        self.assertEqual(self.q.sem_preto_nem_parado(varredura).estado, "ok")
        self.assertEqual(len(varredura["amostras"]), 4)

    def test_quadro_preto_reprova_e_diz_quando(self):
        partes = [self.m.video_de(self.pasta, f"p{i}", f, 4) for i, f in enumerate(("testsrc2", "color=c=black", "testsrc2"))]
        achado = self.q.sem_preto_nem_parado(self.varrer(self.m.emendar(self.pasta, "preto", partes))[1])
        self.assertEqual(achado.nome, "preto")
        self.assertIn("4.0 s", achado.detalhe)

    def test_imagem_congelada_reprova(self):
        partes = [self.m.video_de(self.pasta, f"q{i}", f, 4) for i, f in enumerate(("testsrc2", "color=c=gray", "testsrc2"))]
        achado = self.q.sem_preto_nem_parado(self.varrer(self.m.emendar(self.pasta, "parado", partes))[1])
        self.assertEqual((achado.nome, achado.estado), ("parado", "falhou"))

    def test_sincronia_certa_passa(self):
        arquivo = self.m.video_de(self.pasta, "s", "testsrc2", 5, faixas=[self.m.silencio(5), self.m.voz(5)])
        self.assertEqual(self.q.sincronia(self.q.sondar(arquivo), 1).estado, "ok")

    def test_voz_atrasada_reprova(self):
        arquivo = self.m.video_de(self.pasta, "d", "testsrc2", 5, faixas=[self.m.voz(5)], atraso_do_som=0.5)
        self.assertEqual(self.q.sincronia(self.q.sondar(arquivo), 0).estado, "falhou")

    def test_sem_a_faixa_da_voz_reprova(self):
        arquivo = self.m.video_de(self.pasta, "n", "testsrc2", 3, faixas=[self.m.voz(3)])
        self.assertEqual(self.q.sincronia(self.q.sondar(arquivo), 1).estado, "falhou")

    def test_tela_esperada_aparece_nos_quadros(self):
        from PIL import Image

        arquivo = self.m.video_de(self.pasta, "t", "testsrc2", 8)
        referencia = os.path.join(self.pasta, "ref.png")
        quadro = os.path.join(self.pasta, "q.png")
        self.m.rodar(["-i", arquivo, "-frames:v", "1", quadro])
        Image.open(quadro).save(referencia)
        amostras = self.varrer(arquivo)[1]["amostras"]
        self.assertEqual(self.q.tela_esperada(amostras, referencia).estado, "ok")

    def test_outra_cena_no_lugar_da_esperada_reprova(self):
        from PIL import Image

        arquivo = self.m.video_de(self.pasta, "o", "rgbtestsrc", 8)
        referencia = os.path.join(self.pasta, "ref.png")
        esperado = self.m.video_de(self.pasta, "e", "testsrc2", 2)
        quadro = os.path.join(self.pasta, "e.png")
        self.m.rodar(["-i", esperado, "-frames:v", "1", quadro])
        Image.open(quadro).save(referencia)
        amostras = self.varrer(arquivo)[1]["amostras"]
        self.assertEqual(self.q.tela_esperada(amostras, referencia).estado, "falhou")

    def test_referencia_inexistente_reprova_sem_quebrar(self):
        import numpy

        amostras = numpy.zeros((2, 36, 64), dtype=numpy.uint8)
        self.assertEqual(self.q.tela_esperada(amostras, "/nao/existe.png").estado, "falhou")

    def test_arquivo_que_nao_e_video_diz_o_motivo(self):
        from scripts.video.gravar.base import ErroDaGravacao

        lixo = os.path.join(self.pasta, "x.mp4")
        with open(lixo, "w") as f:
            f.write("nada")
        with self.assertRaises(ErroDaGravacao):
            self.q.sondar(lixo)


if __name__ == "__main__":
    unittest.main()
