import tempfile
import unittest
from argparse import Namespace
from pathlib import Path
from types import SimpleNamespace

from scripts.video.montar.exige_numpy import NO_CI, TEM_NUMPY, exige_numpy

if TEM_NUMPY or NO_CI:
    from scripts.video.conferir import compressao

LINHA = "cabac=1 ref=5 deblock=1:-1:-1 subme=8 psy_rd=1.00:0.15 trellis=2 rc_lookahead=50 crf=14.0 qcomp=0.60"
IMAGEM = {"codec_type": "video", "codec_name": "h264", "profile": "High", "width": 1920, "height": 1080, "r_frame_rate": "30/1"}
SOM = {"codec_type": "audio", "codec_name": "aac", "channels": 2, "sample_rate": "48000", "bit_rate": "271000"}


@exige_numpy
class Lidos(unittest.TestCase):
    def test_acha_a_linha_do_x264_no_arquivo(self):
        with tempfile.TemporaryDirectory() as pasta:
            arq = Path(pasta) / "v.mp4"
            arq.write_bytes(b"\x00" * 5000 + b"x264 - core 164 r3095 - H.264 options: " + LINHA.encode() + b"\x00" + b"\x01" * 99)
            self.assertEqual(compressao.linha_do_x264(arq), LINHA)
            self.assertEqual(compressao.opcoes_do_x264(LINHA)["crf"], "14.0")
            self.assertEqual(compressao.problemas_do_x264(arq), [])

    def test_crf_errado_e_arquivo_sem_x264_reprovam(self):
        with tempfile.TemporaryDirectory() as pasta:
            arq = Path(pasta) / "v.mp4"
            arq.write_bytes(b"x264 - core 164 - options: " + LINHA.replace("crf=14.0", "crf=18.0").encode() + b"\x00")
            self.assertIn("x264 crf=18.0, pedido crf=14.0", compressao.problemas_do_x264(arq))
            outro = Path(pasta) / "w.mp4"
            outro.write_bytes(b"nada")
            self.assertIn("não achei", compressao.problemas_do_x264(outro)[0])

    def test_imagem_e_som_do_padrao_passam(self):
        sonda = {"streams": [IMAGEM, SOM]}
        self.assertEqual(compressao.problemas_da_imagem(sonda), [])
        self.assertEqual(compressao.problemas_do_som(sonda, "x"), [])

    def test_perfil_main_720p_mono_e_taxa_baixa_reprovam(self):
        sonda = {"streams": [{**IMAGEM, "profile": "Main", "width": 1280, "height": 720, "r_frame_rate": "25/1"}, {**SOM, "channels": 1, "bit_rate": "195000"}]}
        achados = compressao.problemas_da_imagem(sonda) + compressao.problemas_do_som(sonda, "x")
        self.assertEqual(len(achados), 5)

    def test_comando_do_montar_precisa_dos_320k_e_do_crf(self):
        bom = Namespace(comando_montar="-c:v libx264 -preset slow -crf 14 -tune film -profile:v high -c:a aac -b:a 320k -ar 48000")
        self.assertEqual(compressao.problemas_do_comando(bom), [])
        ruim = Namespace(comando_montar="-preset fast -crf 14 -b:a 192k")
        self.assertEqual(len(compressao.problemas_do_comando(ruim)), 5)

    def test_comando_do_padrao_do_montar_traz_tudo(self):
        self.assertEqual(compressao.problemas_do_comando(Namespace(comando_montar=None)), [])


@exige_numpy
class Trava(unittest.TestCase):
    def conferir(self, linha=LINHA, imagem=IMAGEM, som=SOM, comando=None):
        from scripts.video.conferir.base import Relatorio

        with tempfile.TemporaryDirectory() as pasta:
            arq = Path(pasta) / "v.mp4"
            arq.write_bytes(b"x264 - core 164 - options: " + linha.encode() + b"\x00")
            c = SimpleNamespace(rel=Relatorio(), video=arq, op=Namespace(comando_montar=comando), sonda=lambda: {"streams": [imagem, som]})
            compressao.conferir_compressao(c)
        return [i["estado"] for i in c.rel.itens]

    def test_arquivo_no_padrao_passa_as_tres(self):
        self.assertEqual(self.conferir(), ["ok", "ok", "ok"])

    def test_crf_18_reprova_a_imagem_e_so_ela(self):
        self.assertEqual(self.conferir(linha=LINHA.replace("crf=14.0", "crf=18.0")), ["falha", "ok", "ok"])

    def test_som_a_128k_reprova_o_som_e_so_ele(self):
        self.assertEqual(self.conferir(som={**SOM, "bit_rate": "130000"}), ["ok", "falha", "ok"])

    def test_comando_com_192k_reprova_o_comando(self):
        self.assertEqual(self.conferir(comando="-preset slow -crf 14 -tune film -b:a 192k"), ["ok", "ok", "falha"])

    def test_nunca_vira_aviso(self):
        estados = self.conferir(linha="cabac=1", imagem={**IMAGEM, "width": 1280}, som={**SOM, "channels": 1}, comando="-preset fast")
        self.assertEqual(estados, ["falha", "falha", "falha"])

    def test_cada_valor_do_x264_que_o_dono_pediu_e_conferido(self):
        from scripts.video.conferir.base import LIMITES

        pedidos = LIMITES["compressao"]["x264"]
        self.assertEqual(set(pedidos), {"crf", "subme", "ref", "trellis", "rc_lookahead", "deblock", "psy_rd"})
        for chave, valor in pedidos.items():
            self.assertEqual(self.conferir(linha=LINHA.replace(f"{chave}={valor}", f"{chave}=0")), ["falha", "ok", "ok"], chave)
