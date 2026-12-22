import hashlib
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from scripts.video.montar import final_blocos as fb
from scripts.video.montar.test_final_blocos import _com_cenas

ASS_VAZIA = ("[Script Info]\nScriptType: v4.00+\nPlayResX: 64\nPlayResY: 36\n\n[V4+ Styles]\nFormat: Name, Fontname, Fontsize, PrimaryColour, Bold, Alignment\nStyle: Fala,Arial,10,&H00FFFFFF,0,2\n\n"
             "[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n")
LOSSLESS = ["-c:v", "libx264", "-qp", "0", "-pix_fmt", "yuv420p"]


def _ff(*args):
    subprocess.run(["ffmpeg", "-v", "error", "-nostdin", "-y", *args], check=True)


def _quadros(arq):
    saida = subprocess.run(["ffmpeg", "-v", "error", "-nostdin", "-i", str(arq), "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], capture_output=True, check=True).stdout
    tam = 64 * 36 * 3
    return [hashlib.sha1(saida[i:i + tam]).hexdigest() for i in range(0, len(saida), tam)]


class UmaCamadaPorCena(unittest.TestCase):
    def _P(self, cenas=(5, 5, 5)):
        P = _com_cenas(*cenas)
        P.cenas[5] = {"camada": {"render": "r", "python": "py"}}
        return P

    def _blocos(self, P):
        usar = [{"k": k, "t": t, "n": 60, "arq": Path(f"c{k}.mp4")} for k, t in ((0, 0.0), (1, 2.0), (2, 4.0))]
        return [[p] for p in usar], [(0, 60), (60, 120), (120, 180)]

    def test_os_blocos_da_cena_dividem_uma_camada_com_a_janela_da_cena_inteira(self):
        P = self._P()
        blocos, limites = self._blocos(P)
        with mock.patch.object(fb.camada_do_mapa, "da_cena", return_value=Path("cena-05.mp4")) as da:
            fb.camadas_dos_blocos(P, list(zip(blocos, limites)), "[Events]", True)
        self.assertEqual([c.args[1:3] for c in da.call_args_list], [(5, (0, 180))])
        self.assertEqual([(b[0]["camada"], b[0]["camada_de"]) for b in blocos], [(Path("cena-05.mp4"), 0)] * 3)

    def test_sem_gerar_so_calcula_o_nome_e_nao_renderiza(self):
        P = self._P()
        blocos, limites = self._blocos(P)
        with mock.patch.object(fb.camada_do_mapa, "da_cena", side_effect=AssertionError("renderizou")), \
                mock.patch.object(fb.camada_do_mapa, "caminho_da_cena", return_value=Path("cena-05.mp4")) as nome:
            fb.camadas_dos_blocos(P, list(zip(blocos, limites)), "[Events]", False)
        self.assertEqual(nome.call_count, 1)
        self.assertEqual(blocos[2][0]["camada"], Path("cena-05.mp4"))

    def test_cena_sem_camada_fica_sem_camada_e_a_chave_nao_muda(self):
        P = _com_cenas(1, 1)
        blocos = [[{"k": 0, "t": 0.0, "n": 60, "arq": Path("a.mp4")}], [{"k": 1, "t": 2.0, "n": 60, "arq": Path("b.mp4")}]]
        antes = [fb._chave(P, b, q, "[Events]") for b, q in zip(blocos, [(0, 60), (60, 120)])]
        fb.camadas_dos_blocos(P, list(zip(blocos, [(0, 60), (60, 120)])), "[Events]", True)
        self.assertNotIn("camada", blocos[0][0])
        self.assertEqual(antes, [fb._chave(P, b, q, "[Events]") for b, q in zip(blocos, [(0, 60), (60, 120)])])

    def test_a_chave_da_cena_sem_camada_tem_so_os_dez_campos_da_main(self):
        P = _com_cenas(1)
        with mock.patch.object(fb.json, "dumps", wraps=fb.json.dumps) as dumps:
            fb._chave(P, [{"k": 0, "t": 2.0, "n": 60, "arq": Path("a.mp4")}], (60, 120), "[Events]")
        self.assertEqual(len(dumps.call_args.args[0]), 10)

    def test_a_chave_do_bloco_muda_com_a_camada_e_com_o_deslocamento_dela(self):
        P = _com_cenas(5)
        base = [{"k": 0, "t": 2.0, "n": 60, "arq": Path("a.mp4")}]
        def chave(**extra):
            return fb._chave(P, [dict(base[0], **extra)], (60, 120), "[Events]")
        self.assertEqual(len({chave(), chave(camada=Path("a.mp4"), camada_de=0), chave(camada=Path("b.mp4"), camada_de=0), chave(camada=Path("a.mp4"), camada_de=30)}), 4)


@unittest.skipUnless(shutil.which("ffmpeg"), "sem ffmpeg")
class QuadrosIguaisComODeUmBlocoSo(unittest.TestCase):

    def _entradas(self, d):
        _ff("-f", "lavfi", "-i", "nullsrc=s=64x36:r=30,format=rgb24,geq=r='mod(N*4,256)':g='mod(N*7,256)':b='X*4'", "-frames:v", "60", *LOSSLESS, str(d / "camada.mp4"))
        _ff("-f", "lavfi", "-i", "color=c=0x303090:s=64x36:r=30", "-frames:v", "60", *LOSSLESS, str(d / "clipe.mp4"))
        _ff("-f", "lavfi", "-i", "color=c=white:s=32x36:r=30", "-vf", "pad=64:36:0:0:black,format=gray", "-frames:v", "60", "-c:v", "libx264", "-qp", "0", "-pix_fmt", "gray", str(d / "m.mp4"))
        for nome, (a, b) in (("a", (0, 30)), ("b", (30, 60)), ("c", (0, 60))):
            for src, dst in (("clipe", f"{nome}.mp4"), ("m", f"{nome}.masc.mp4")):
                _ff("-i", str(d / f"{src}.mp4"), "-vf", f"trim=start_frame={a}:end_frame={b},setpts=PTS-STARTPTS", *(["-c:v", "libx264", "-qp", "0", "-pix_fmt", "gray"] if src == "m" else LOSSLESS), str(d / dst))

    def _bloco(self, P, d, nome, janela):
        de, ate, camada_de = janela
        p = {"k": 0, "t": de / 30, "n": ate - de, "arq": d / f"{nome}.mp4", "camada": d / "camada.mp4", "camada_de": camada_de}
        saida = d / f"{nome}-{de}.mp4"
        with mock.patch.object(fb, "_filtros", lambda P, b, de_s: (f"setpts=PTS+{b[0]['t']:.6f}/TB", [])), mock.patch.object(fb, "_escala", return_value=""), \
                mock.patch.object(fb, "final_video", return_value=LOSSLESS):
            fb._codificar(P, [p], (de, ate), saida)
        return _quadros(saida)

    def _montar(self, camada_de_do_2):
        P = _com_cenas(5)
        P.pd.quadro = SimpleNamespace(fps=30, largura=64, altura=36)
        with tempfile.TemporaryDirectory() as t:
            d = Path(t)
            P.trab = d
            (d / "legendas.ass").write_text(ASS_VAZIA)
            self._entradas(d)
            inteira = self._bloco(P, d, "c", (0, 60, 0))
            partes = self._bloco(P, d, "a", (0, 30, 0)) + self._bloco(P, d, "b", (30, 60, camada_de_do_2))
        return inteira, partes

    def test_a_cena_em_dois_blocos_da_os_mesmos_quadros_da_cena_em_um(self):
        inteira, partes = self._montar(0)
        self.assertEqual(len(inteira), 60)
        self.assertEqual(partes, inteira)
        self.assertGreater(len(set(inteira)), 30)

    def test_mutante_camada_que_recomeca_no_segundo_bloco_muda_os_quadros(self):
        inteira, partes = self._montar(30)
        self.assertNotEqual(partes, inteira)


class CoberturaDoMapaEmCenaComCamada(unittest.TestCase):
    def test_reprova_com_mensagem_clara_e_nao_com_keyerror(self):
        from scripts.video.montar import cobertura
        from scripts.video.montar.base import ErroDeMontagem
        P = SimpleNamespace(cenas={5: {"camada": {"render": "r"}}}, pd=None)
        with mock.patch.object(cobertura, "janela_da_cobertura", return_value=(1.0, 2.0)), self.assertRaisesRegex(ErroDeMontagem, "cena 5.*camada do Astra"):
            cobertura._cobertura(P, {"cena": 5, "do_mapa": True}, ({}, {}, {}))


if __name__ == "__main__":
    unittest.main()
