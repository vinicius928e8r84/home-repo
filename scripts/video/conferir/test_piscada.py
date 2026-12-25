import contextlib
import itertools
import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from scripts.video.montar.exige_numpy import NO_CI, TEM_NUMPY, exige_numpy

if TEM_NUMPY or NO_CI:
    import numpy as np

    from scripts.video.conferir import medicao, piscada
    from scripts.video.conferir.base import ErroDeConferencia, Relatorio
    from scripts.video.conferir.test_uso import rodar


def tela(nivel):
    return np.full(64, nivel, np.int16)


def video_com(meio, antes=20, depois=20, fim=50):
    return [tela(50)] * antes + [tela(n) for n in meio] + [tela(fim)] * depois


@exige_numpy
class Piscadas(unittest.TestCase):
    def test_mutante_tela_que_pisca_avisa_e_corte_ou_zoom_nao(self):
        for meio in ([90], [90, 90], [90] * 10):
            self.assertEqual(piscada.piscadas(video_com(meio)), [(20, len(meio))])
        for passa in (video_com([90] * 11), video_com([90] * 30, fim=90), video_com(range(50, 90, 3), fim=90), video_com([53])):
            self.assertEqual(piscada.piscadas(passa), [])

    def test_acha_duas_seguidas_e_a_que_fica_no_fim_do_video(self):
        self.assertEqual(piscada.piscadas(video_com([90], depois=5) + video_com([10, 10], antes=1, depois=1)), [(20, 1), (27, 2)])

    def test_video_de_um_quadro_ou_vazio_nao_quebra(self):
        self.assertEqual(piscada.piscadas([tela(1)]), [])
        self.assertEqual(piscada.piscadas([]), [])

    def test_o_achado_e_aviso_com_o_tempo_e_nunca_reprova(self):
        (item,) = self.conferir(video_com([90]), piscada.Limite(60, 60))
        self.assertEqual((item["estado"], item["detalhes"]), ("aviso", ["00:00.67: a tela muda por 1 quadro e volta"]))

    def conferir(self, quadros, limite, cpu=0.0):
        c = SimpleNamespace(video="v.mp4", rel=Relatorio(), duracao=lambda: 100.0)
        gasto = itertools.count(0, cpu)
        with mock.patch.object(piscada, "abrir", return_value=contextlib.nullcontext(iter(quadros))), mock.patch.object(piscada, "limite_do", return_value=limite), \
                mock.patch.object(piscada, "gasto_do", side_effect=lambda *_: next(gasto)):
            piscada.conferir_piscada(c)
        return c.rel.itens

    def test_mutante_parada_no_limite_diz_ate_onde_leu_e_guarda_o_que_achou(self):
        (item,) = self.conferir(video_com([90], depois=600), piscada.Limite(4, 60), cpu=1.0)
        self.assertEqual(item["estado"], "aviso")
        self.assertRegex(item["texto"], r"leu só até 00:04\.00 de 01:40\.00")
        self.assertEqual(item["detalhes"], ["00:00.67: a tela muda por 1 quadro e volta"])

    def test_mutante_parada_sem_achado_nao_parece_limpa(self):
        for limite in (piscada.Limite(4, 60), piscada.Limite(60, 0)):
            (item,) = self.conferir(video_com([50] * 600), limite, cpu=1.0)
            self.assertEqual(item["estado"], "sem medida")
            self.assertIn("leu só até", item["texto"])

    def test_mutante_limite_cresce_com_a_duracao_do_video(self):
        curto, longo = piscada.limite_do(60), piscada.limite_do(1800)
        self.assertEqual(curto.cpu_s, medicao.carregar()["checagens"]["piscada.conferir_piscada"]["cpu_s"] * piscada.FRACAO_DO_ORCAMENTO)
        self.assertGreater(piscada.limite_do(955).cpu_s, 253 * 1.05)
        self.assertGreater(longo.cpu_s, 1.8 * piscada.limite_do(955).cpu_s)
        self.assertGreater(longo.relogio_s, curto.relogio_s)


@exige_numpy
@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "precisa do ffmpeg")
class NoRascunho(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.video = os.path.join(tmp.name, "parte-1-v2-rascunho.mp4")
        cmd = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-f", "lavfi", "-i", "color=gray:s=320x180:r=30:d=2", "-f", "lavfi", "-i", "anoisesrc=d=2:r=48000:a=0.3",
               "-vf", "drawbox=c=white:t=fill:enable='eq(n,30)'", "-c:v", "libx264", "-preset", "ultrafast", "-c:a", "aac", cls.video]
        subprocess.run(cmd, check=True)

    def test_o_rascunho_roda_so_som_e_piscada_e_acha_a_piscada(self):
        saida = Path(self.video).with_name("r.json")
        codigo, _, erro = rodar("conferir", self.video, "--saida", str(saida), "--paralelo", "1")
        self.assertIn(codigo, (0, 1), erro)
        self.assertIn("não aprova o vídeo", erro)
        itens = json.loads(saida.read_text(encoding="utf-8"))["itens"]
        self.assertEqual({i["grupo"] for i in itens}, {"som", "piscada"})
        self.assertEqual([i["detalhes"] for i in itens if i["grupo"] == "piscada"], [["00:01.00: a tela muda por 1 quadro e volta"]])

    def test_o_rascunho_recusa_os_outros_grupos(self):
        for flags in (["--so", "som,estilo"], ["--experimentais"]):
            codigo, _, erro = rodar("conferir", self.video, *flags)
            self.assertEqual(codigo, 2)
            self.assertIn("nada foi conferido", erro)

    def test_video_quebrado_e_erro_e_nao_video_sem_piscada(self):
        ruim = Path(self.video).with_name("ruim.mp4")
        ruim.write_bytes(b"x")
        with self.assertRaises(ErroDeConferencia):
            with piscada.abrir(ruim) as quadros:
                list(quadros)

    def test_mutante_parar_no_meio_nao_vira_erro_nem_deixa_ffmpeg_vivo(self):
        with piscada.abrir(self.video) as quadros:
            next(quadros)
        self.assertIsNotNone(quadros.processo.poll())
        with mock.patch.object(piscada, "limite_do", return_value=piscada.Limite(0, 60)):
            c = SimpleNamespace(video=self.video, rel=Relatorio(), duracao=lambda: 2.0)
            piscada.conferir_piscada(c)
        (item,) = c.rel.itens
        self.assertIn("leu só até", item["texto"])


@exige_numpy
@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "precisa do ffmpeg")
class ParadaNoLimiteComOrcamentoDeVerdade(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.pasta = tmp.name
        cls.video = os.path.join(tmp.name, "parte-1-v2-rascunho.mp4")
        subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-f", "lavfi", "-i", "color=gray:s=320x180:r=30:d=2", "-f", "lavfi", "-i", "anoisesrc=d=2:r=48000:a=0.3", "-c:v", "libx264", "-preset", "ultrafast", "-c:a", "aac", cls.video], check=True)
        dados = json.loads(Path(medicao.ARQUIVO).read_text(encoding="utf-8"))
        dados["checagens"]["piscada.conferir_piscada"] = {"cpu_s": 12, "motivo": "teste"}
        cls.orcamentos = os.path.join(tmp.name, "orcamentos.json")
        Path(cls.orcamentos).write_text(json.dumps(dados), encoding="utf-8")

    def rodar_ate_o_limite(self, *flags):
        relogio = [0.0]

        @contextlib.contextmanager
        def abrir(_video):
            class Lidos:
                processo = SimpleNamespace(pid=-1)

                def __iter__(self):
                    for q in video_com([90], depois=600):
                        relogio[0] += 0.125
                        yield q

            yield Lidos()

        saida = os.path.join(self.pasta, "r.json")
        with mock.patch.dict(os.environ, {medicao.VARIAVEL: "piscada"}), mock.patch.object(medicao, "ARQUIVO", self.orcamentos), mock.patch.object(medicao, "cpu_s", side_effect=lambda: relogio[0]), mock.patch.object(piscada, "abrir", abrir):
            codigo, _, erro = rodar("conferir", self.video, "--saida", saida, *flags)
        return codigo, erro, saida

    def confere(self, codigo, erro, saida):
        self.assertIn(codigo, (0, 1), erro)
        self.assertNotIn("ORÇAMENTO ESTOURADO", erro)
        self.assertIn("leu só até", json.dumps(json.loads(Path(saida).read_text(encoding="utf-8")), ensure_ascii=False))

    def test_mutante_parar_no_limite_com_paralelo_1_sai_com_relatorio(self):
        self.confere(*self.rodar_ate_o_limite("--paralelo", "1"))

    def test_mutante_parar_no_limite_com_so_piscada_sai_com_relatorio(self):
        self.confere(*self.rodar_ate_o_limite("--so", "piscada"))


if __name__ == "__main__":
    unittest.main()
