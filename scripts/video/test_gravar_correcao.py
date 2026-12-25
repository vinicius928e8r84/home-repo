import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

from scripts.video import medir, transcricao
from scripts.video.gravar import base, modelo, tomada, uso
from scripts.video.montar.exige_numpy import exige_numpy
from scripts.video.test_gravar_arquivo import COM_FFMPEG

GRAVACOES = os.path.expanduser("~/gravacoes")
COM_FALA = os.path.join(GRAVACOES, "2026-12-13-14", "2026-12-13_19-57", "sf-v3 2026-12-13 19-57-49.mp4")
CALADA = os.path.join(GRAVACOES, "2026-12-13-14", "2026-12-13_21-23", "sf-v3 2026-12-13 21-23-22.mp4")
LONGA = os.path.join(GRAVACOES, "parte-1-originais", "sf-v3 2026-12-09 15-34-58.mp4")


class ModeloQuantizado(unittest.TestCase):
    def test_carrega_o_whisper_em_int8_com_a_revisao_fixada_e_so_do_cache(self):
        motor = mock.Mock()
        pacote = mock.Mock(WhisperModel=motor)
        with mock.patch.dict(sys.modules, {"faster_whisper": pacote}):
            modelo.carregar(2)
        motor.assert_called_once_with(
            transcricao.MODELO, device="cpu", compute_type="int8", cpu_threads=2, revision=transcricao.REVISAO, local_files_only=True,
        )

    def test_modelo_fora_do_cache_vira_erro_da_transcricao(self):
        pacote = mock.Mock(WhisperModel=mock.Mock(side_effect=OSError("sem cache")))
        with mock.patch.dict(sys.modules, {"faster_whisper": pacote}), self.assertRaises(transcricao.ErroDeTranscricao):
            modelo.carregar(2)

    def test_a_tomada_usa_o_modelo_quantizado_e_nao_o_float32_da_medicao(self):
        pedido = {"arquivo": "a.mp4", "frases": [{"frase": "x y"}], "termos": [], "mapa": [], "faixa_da_voz": 1, "threads": 2}
        entrada = {"palavras": []}
        with mock.patch.object(modelo, "carregar", return_value="motor") as carrega, \
                mock.patch.object(transcricao, "carregar_modelo", side_effect=AssertionError("float32")), \
                mock.patch.object(medir, "processar_arquivo", return_value=entrada) as processa:
            tomada.transcrever(pedido)
        carrega.assert_called_once_with(2)
        self.assertEqual(processa.call_args.args[:2], ("a.mp4", "motor"))


@exige_numpy
@COM_FFMPEG
class FaixaDoComputador(unittest.TestCase):
    def setUp(self):
        from scripts.video.gravar import midia_de_teste as m, som

        self.m, self.som = m, som
        self.pasta = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.pasta)

    def test_o_padrao_do_comando_e_detectar(self):
        self.assertIsNone(uso.construir_parser().parse_args(["checar-tomada", "a", "--roteiro", "r", "--cena", "1", "--prosodia", "p", "--intencao", "segura"]).faixa_do_computador)

    def test_mistura_microfone_e_computador_calado_acha_a_2(self):
        voz = self.m.voz()
        arquivo = self.m.com_som(self.pasta, "a", [voz * 0.9, voz, self.m.silencio()])
        self.assertEqual(self.som.escolher_computador(arquivo, 1, 3), 2)

    def test_acha_o_computador_onde_ele_estiver_e_nao_so_na_2(self):
        voz = self.m.voz()
        arquivo = self.m.com_som(self.pasta, "b", [voz * 0.9, self.m.silencio(), voz])
        self.assertEqual(self.som.escolher_computador(arquivo, 2, 3), 1)

    def test_computador_tocando_outra_coisa_ainda_e_a_faixa_menos_parecida_com_o_microfone(self):
        voz = self.m.voz()
        arquivo = self.m.com_som(self.pasta, "c", [voz * 0.9, voz, self.m.voz(pico_db=-20)[::-1]])
        self.assertEqual(self.som.escolher_computador(arquivo, 1, 3), 2)

    def test_so_duas_faixas_a_outra_e_o_computador(self):
        arquivo = self.m.com_som(self.pasta, "d", [self.m.silencio(), self.m.voz()])
        self.assertEqual(self.som.escolher_computador(arquivo, 1, 2), 0)

    def test_sem_outra_faixa_diz_o_que_falta(self):
        arquivo = self.m.com_som(self.pasta, "e", [self.m.voz()])
        with self.assertRaisesRegex(base.ErroDaGravacao, "falta a faixa"):
            self.som.escolher_computador(arquivo, 0, 1)

    def test_so_a_voz_sem_faixa_dita_detecta_e_aprova_a_tomada_de_3_faixas(self):
        voz = self.m.voz()
        arquivo = self.m.com_som(self.pasta, "f", [voz * 0.9, voz, self.m.silencio()])
        achado = self.som.so_a_voz(arquivo, 1, None, 3)
        self.assertEqual(achado.estado, "ok")
        self.assertIn("faixa 2", achado.detalhe)

    def test_so_a_voz_com_a_faixa_0_de_mistura_reprova_como_antes(self):
        voz = self.m.voz()
        arquivo = self.m.com_som(self.pasta, "g", [voz * 0.9, voz, self.m.silencio()])
        self.assertIn("vazou", self.som.so_a_voz(arquivo, 1, 0, 3).detalhe)

    def test_a_tomada_manda_para_o_som_a_faixa_nao_dita_e_o_numero_de_faixas(self):
        voz = self.m.voz(6)
        arquivo = self.m.video_de(self.pasta, "h", "testsrc2", 6, faixas=[voz * 0.9, voz, self.m.silencio(6)])
        pedido = {"arquivo": arquivo, "faixa_da_voz": 1, "faixa_do_computador": None, "tela": None}
        with mock.patch.object(tomada, "cronometrar", side_effect=lambda f, *a: base.certo(f.__name__, str(a[1:]))) as cronometra:
            achados = tomada.do_arquivo(pedido)
        chamada = [c for c in cronometra.call_args_list if c.args[0].__name__ == "so_a_voz"][0]
        self.assertEqual(chamada.args[2:], (1, None, 3))
        self.assertIn("so_a_voz", [a.nome for a in achados])

    @unittest.skipUnless(os.path.isfile(CALADA) and os.path.isfile(LONGA), "faltam as tomadas reais do dono nesta máquina")
    def test_nas_duas_tomadas_reais_a_faixa_do_computador_e_a_2(self):
        corte = os.path.join(self.pasta, "longa.mkv")
        self.m.rodar(["-i", LONGA, "-t", "40", "-map", "0:a", "-c", "copy", corte])
        for arquivo in (CALADA, corte):
            sonda = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "a", "-show_entries", "stream=index", "-of", "csv=p=0", arquivo], capture_output=True, text=True, check=True)
            quantas = len(sonda.stdout.split())
            self.assertEqual(quantas, 3, arquivo)
            self.assertEqual(self.som.escolher_computador(arquivo, 1, quantas), 2, arquivo)

    @unittest.skipUnless(os.path.isfile(CALADA), "falta a tomada real do dono nesta máquina")
    def test_a_tomada_real_do_dono_nao_reprova_por_vazamento(self):
        self.assertEqual(self.som.so_a_voz(CALADA, 1, None, 3).estado, "ok")


@exige_numpy
@COM_FFMPEG
class CameraParada(unittest.TestCase):
    def setUp(self):
        from scripts.video.gravar import midia_de_teste as m, quadros

        self.m, self.q = m, quadros
        self.pasta = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.pasta)

    def fundo_com_canto(self, nome, canto, segundos=8):
        destino = os.path.join(self.pasta, f"{nome}.mkv")
        fonte = f"{canto}=s=96x72:r=10:d={segundos}" if "=" not in canto else f"{canto}:s=96x72:r=10:d={segundos}"
        self.m.rodar([
            "-f", "lavfi", "-i", f"color=c=0x202020:s=320x180:r=10:d={segundos}", "-f", "lavfi", "-i", fonte,
            "-filter_complex", "[0:v][1:v]overlay=x=W-w-4:y=H-h-4[v]", "-map", "[v]",
            "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", destino,
        ])
        return destino

    def achado(self, arquivo):
        sonda = self.q.sondar(arquivo)
        return self.q.sem_preto_nem_parado(self.q.varrer(arquivo, sonda["duracao"]))

    def test_tela_parada_com_a_camera_mexendo_nao_e_imagem_parada(self):
        self.assertEqual(self.achado(self.fundo_com_canto("a", "testsrc2")).estado, "ok")

    def test_camera_parada_reprova_mesmo_com_o_resto_parado(self):
        achado = self.achado(self.fundo_com_canto("b", "color=c=gray"))
        self.assertEqual((achado.nome, achado.estado), ("parado", "falhou"))
        self.assertIn("câmera", achado.detalhe)

    def test_camera_parada_com_a_tela_mexendo_reprova(self):
        destino = os.path.join(self.pasta, "c.mkv")
        self.m.rodar([
            "-f", "lavfi", "-i", "testsrc2=s=320x180:r=10:d=8", "-f", "lavfi", "-i", "color=c=gray:s=120x80:r=10:d=8",
            "-filter_complex", "[0:v][1:v]overlay=x=W-w:y=H-h[v]", "-map", "[v]",
            "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", destino,
        ])
        self.assertEqual(self.achado(destino).estado, "falhou")

    def recorte_real(self, inicio, duracao):
        destino = os.path.join(self.pasta, f"real-{inicio}.mkv")
        self.m.rodar(["-ss", str(inicio), "-i", COM_FALA, "-t", str(duracao), "-an", "-c:v", "copy", destino])
        return destino

    @unittest.skipUnless(os.path.isfile(COM_FALA), "falta a tomada real do dono nesta máquina")
    def test_trechos_reais_em_que_o_dono_fala_e_so_o_mapa_esta_parado_passam(self):
        for inicio in (43, 69):
            self.assertEqual(self.achado(self.recorte_real(inicio, 8)).estado, "ok", inicio)


if __name__ == "__main__":
    unittest.main()
