import tempfile
import threading
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from scripts.video.montar import final_blocos as fb
from scripts.video.montar.exige_numpy import exige_numpy
from scripts.video.montar.test_velocidade import _P, _segs

ASS = "[Events]\nDialogue: 0,0:00:00.00,0:00:02.00,Fala,,0,0,0,,um\nDialogue: 0,0:00:01.50,0:00:05.00,Fala,,0,0,0,,dois\nDialogue: 0,0:00:04.00,0:00:06.00,Fala,,0,0,0,,tres"


def _com_cenas(*cenas):
    P = _P(*[1.0] * len(cenas))
    P.cenas = {c: {} for c in cenas}
    for t, c in zip(P.trechos, cenas):
        t["cena"] = c
    P.pd.codificacao.final_video, P.pd.codificacao.cor = ["-crf", "14"], []
    P.pd.codificacao.final_audio = ["-c:a", "aac"]
    P.pd.quadro = SimpleNamespace(fps=30, largura=1920, altura=1080)
    return P


def _deslocada(ass, segundos):
    saida = []
    for linha in ass.splitlines():
        c = linha.split(",", 9)
        if linha.startswith("Dialogue:"):
            c[1], c[2] = (f"0:00:{fb._segundos(x) + segundos:05.2f}" for x in (c[1], c[2]))
        saida.append(",".join(c))
    return "\n".join(saida)


def _le(caminho, nome, antigo):
    return antigo + b"x" if caminho.name == nome else open(caminho, "rb").read()


def _textos(linhas):
    return [x.rsplit(",", 1)[1] for x in linhas[1:]]


@exige_numpy
class Blocos(unittest.TestCase):
    def test_cada_trecho_e_um_bloco_e_trecho_comprido_parte_em_8_s(self):
        P = _com_cenas(1, 1, 2, 3)
        segs, _ = _segs(2, 2, 2, 2)
        self.assertEqual([[p["k"] for p in b] for b in fb._blocos(P, segs)], [[0], [1], [2], [3]])
        longo, _ = _segs(3, 3, 3, 3, 3)
        for p in longo:
            p["k"] = 0 if p["k"] < 4 else 1
        self.assertEqual([[p["t"] for p in b] for b in fb._blocos(P, longo)], [[0.0, 3.0, 6.0], [9.0], [12.0]])

    def test_so_as_falas_que_tocam_o_bloco_entram_com_o_tempo_a_partir_do_comeco_dele(self):
        linhas = fb._ass_do_bloco(ASS, 60, 150, 30)
        self.assertEqual(linhas[0], "[Events]")
        self.assertEqual(_textos(linhas), ["dois", "tres"])
        self.assertEqual([x.split(",")[1:3] for x in linhas[1:]], [["-0.50", "3.00"], ["2.00", "4.00"]])

    def test_a_fala_que_cruza_a_fronteira_entra_nos_dois_blocos(self):
        self.assertEqual(_textos(fb._ass_do_bloco(ASS, 0, 60, 30)), ["um", "dois"])
        self.assertEqual(_textos(fb._ass_do_bloco(ASS, 60, 150, 30)), ["dois", "tres"])


@exige_numpy
class Chave(unittest.TestCase):
    def _chave(self, ass=ASS, atraso=0, velocidade=1.0, cor="a"):
        P = _com_cenas(1)
        P.pd.codificacao.final_video = ["-crf", "14", cor]
        bloco = [{"arq": Path("clipe-a.mp4"), "n": 60, "t": 2.0}]
        with mock.patch.object(fb, "saida", side_effect=lambda P, t: t + atraso), mock.patch.object(fb, "velocidade_em", return_value=velocidade):
            return fb._chave(P, bloco, (60 + round(atraso * 30), 150 + round(atraso * 30)), _deslocada(ass, round(atraso)) if atraso else ass)

    def test_a_mesma_cena_deslocada_um_numero_inteiro_de_quadros_tem_a_mesma_chave(self):
        self.assertEqual(self._chave(), self._chave(atraso=1))

    def test_trocar_a_legenda_a_velocidade_ou_o_encoder_muda_a_chave(self):
        base = self._chave()
        self.assertNotEqual(base, self._chave(ass=ASS.replace("dois", "DOIS")))
        self.assertNotEqual(base, self._chave(velocidade=1.25))
        self.assertNotEqual(base, self._chave(cor="b"))

    def test_o_mesmo_bloco_com_outra_fase_do_quadro_tem_outra_chave(self):
        self.assertNotEqual(self._chave(atraso=1), self._chave(atraso=1.01))

    def test_mudar_o_codigo_que_monta_o_filtro_muda_a_chave(self):
        base = self._chave()
        for nome in ("final_blocos.py", "final.py", "velocidade.py", "base.py"):
            antigo = Path(fb.__file__).with_name(nome).read_bytes()
            with mock.patch.object(Path, "read_bytes", lambda self, n=nome, a=antigo: _le(self, n, a)):
                self.assertNotEqual(base, self._chave(), nome)

    def test_uma_legenda_de_fora_do_bloco_nao_muda_a_chave(self):
        self.assertEqual(self._chave(), self._chave(ass=ASS + "\nDialogue: 0,0:00:30.00,0:00:31.00,Fala,,0,0,0,,longe"))


@exige_numpy
class Montagem(unittest.TestCase):
    def test_bloco_pronto_nao_e_codificado_de_novo(self):
        P = _com_cenas(1, 2)
        segs, total = _segs(2, 2)

        def rodar(cmd, **kw):
            Path(cmd[-1]).write_bytes(b"x")
            return SimpleNamespace(returncode=0)

        with tempfile.TemporaryDirectory() as d, mock.patch.object(fb, "saida", side_effect=lambda P, t: t), mock.patch.object(fb, "velocidade_em", return_value=1.0), \
                mock.patch.object(fb, "rodar", side_effect=rodar) as roda, mock.patch.object(fb, "quantos_quadros", return_value=60), mock.patch.object(fb, "quantos_clipes", return_value=2), \
                mock.patch.object(fb, "_filtros", return_value=("setpts=PTS", [])):
            P.trab = Path(d)
            (P.trab / "legendas.ass").write_text(ASS)
            (P.trab / "som.wav").write_bytes(b"x")
            for p in segs:
                p["arq"] = P.trab / "c.mp4"
            padrao = P.pd.codificacao.fios_final
            for fios in (8, padrao):
                P.pd.codificacao.fios_final = fios
                fb.final_por_blocos(P, segs, total, P.trab / "f.mp4")
            blocos = [c.args[0] for c in roda.call_args_list if "-an" in c.args[0]]
        self.assertEqual(len(blocos), 2)
        self.assertIn("-frames:v", blocos[0])
        self.assertEqual(blocos[0][blocos[0].index("-frames:v") + 1], "60")


    def test_oito_nucleos_dividem_dois_blocos_se_couberem_na_memoria(self):
        c = _com_cenas(1).pd.codificacao
        self.assertEqual(c.fios_final, 4)
        for livre, esperado in ((4096, 2), (4095, 1)):
            self.assertEqual(fb.quantos_clipes(c.fios_final, c.memoria_clipe_mb, nucleos=8, livre_mb=livre), esperado)

    def test_blocos_novos_codificam_juntos_e_o_aac_so_refaz_quando_o_som_muda(self):
        P = _com_cenas(1, 2, 3)
        segs, total = _segs(2, 2, 2)
        juntos = threading.Barrier(2, timeout=5)

        def rodar(cmd, **kw):
            if "-an" in cmd and not juntos.broken:
                juntos.wait()
            Path(cmd[-1]).write_bytes(b"x")
            return SimpleNamespace(returncode=0)

        with tempfile.TemporaryDirectory() as d, mock.patch.object(fb, "saida", side_effect=lambda P, t: t), mock.patch.object(fb, "velocidade_em", return_value=1.0), \
                mock.patch.object(fb, "rodar", side_effect=rodar) as roda, mock.patch.object(fb, "quantos_quadros", return_value=60), \
                mock.patch.object(fb, "quantos_clipes", return_value=2), mock.patch.object(fb, "_filtros", return_value=("setpts=PTS", [])):
            P.trab = Path(d)
            (P.trab / "legendas.ass").write_text(ASS)
            (P.trab / "som.wav").write_bytes(b"x")
            for p in segs:
                p["arq"] = P.trab / "c.mp4"
            fb.final_por_blocos(P, segs[:2], 4.0, P.trab / "f.mp4")
            juntos.abort()
            (P.trab / "legendas.ass").write_text(ASS.replace("um", "UM"))
            fb.final_por_blocos(P, segs[:2], 4.0, P.trab / "f.mp4")
            cmds = [c.args[0] for c in roda.call_args_list]
        self.assertEqual(len([c for c in cmds if "som.wav" in c]), 1)
        self.assertEqual(len([c for c in cmds if "-an" in c]), 3)

    def _montar(self, rodar, quantos, trechos, segs_n):
        P = _com_cenas(*range(1, trechos + 1))
        segs, total = _segs(*[2] * segs_n)
        with tempfile.TemporaryDirectory() as d, mock.patch.object(fb, "saida", side_effect=lambda P, t: t), mock.patch.object(fb, "velocidade_em", return_value=1.0), \
                mock.patch.object(fb, "rodar", side_effect=rodar), mock.patch.object(fb, "quantos_quadros", return_value=60), \
                mock.patch.object(fb, "quantos_clipes", return_value=quantos), mock.patch.object(fb, "_filtros", return_value=("setpts=PTS", [])):
            P.trab = Path(d)
            (P.trab / "legendas.ass").write_text(ASS)
            (P.trab / "som.wav").write_bytes(b"x")
            for p in segs:
                p["arq"] = P.trab / "c.mp4"
            try:
                fb.final_por_blocos(P, segs, total, P.trab / "f.mp4")
            finally:
                self.junta = (P.trab / "final-blocos" / "junta.txt").exists()

    def test_bloco_que_falha_derruba_a_montagem_antes_de_juntar(self):
        def rodar(cmd, **kw):
            if "-an" in cmd:
                return SimpleNamespace(returncode=1)
            Path(cmd[-1]).write_bytes(b"x")
            return SimpleNamespace(returncode=0)

        with self.assertRaises(fb.ErroDeMontagem):
            self._montar(rodar, 2, 2, 2)
        self.assertFalse(self.junta)

    def test_blocos_com_a_mesma_chave_sao_codificados_uma_vez(self):
        escritos = []

        def rodar(cmd, **kw):
            if "-an" in cmd:
                escritos.append(cmd[-1])
            Path(cmd[-1]).write_bytes(b"x")
            return SimpleNamespace(returncode=0)

        with mock.patch.object(fb, "_chave", return_value="igual"):
            self._montar(rodar, 2, 2, 2)
        self.assertEqual(len(escritos), 1)

    def test_o_aac_nao_toma_a_vaga_dos_blocos(self):
        ao_mesmo_tempo, agora, trava = [0], [0], threading.Lock()

        def rodar(cmd, **kw):
            if "-an" in cmd:
                with trava:
                    agora[0] += 1
                    ao_mesmo_tempo[0] = max(ao_mesmo_tempo[0], agora[0])
                time.sleep(0.2)
                with trava:
                    agora[0] -= 1
            Path(cmd[-1]).write_bytes(b"x")
            return SimpleNamespace(returncode=0)

        with mock.patch.object(fb, "_audio", return_value=Path("a.m4a")):
            self._montar(rodar, 1, 3, 3)
        self.assertEqual(ao_mesmo_tempo[0], 1)

if __name__ == "__main__":
    unittest.main()
