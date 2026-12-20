import unittest
from types import SimpleNamespace

from scripts.video.montar.exige_numpy import exige_numpy
from scripts.video.montar.test_portadas import _padrao


def _P(modo="caixa", **cfg):
    return SimpleNamespace(pd=_padrao(etiqueta__modo=modo), cfg=cfg, trechos=[], telas={}, cenas={1: {"nome": "what it is"}, 2: {"nome": "end", "sem_etiqueta": True}, 3: {"nome": "next"}})


@exige_numpy
class RodapeDeCena(unittest.TestCase):
    def test_tres_eventos_por_cena_com_numero_titulo_e_risco(self):
        from scripts.video.montar import rodape
        ev = rodape.eventos(_P(), (1.0, 4.0), ("01", "What it is"), (70, 760))
        self.assertEqual(len(ev), 3)
        self.assertIn("\\fs120", ev[0])
        self.assertTrue(ev[0].endswith("}01"))
        self.assertTrue(ev[1].endswith("}What it is"))
        self.assertIn("\\p1", ev[2])
        self.assertIn("0:00:01.00,0:00:04.00", ev[0])

    def test_numero_vem_da_cor_violet_do_mapa(self):
        from scripts.video.montar import rodape
        self.assertEqual(rodape.cor_ass("violet"), "&H00C93EAE&")
        self.assertIn("\\1c&H00C93EAE&", rodape.eventos(_P(), (0, 3), ("01", "A"), (70, 760))[0])

    def test_numera_pela_base_pula_cena_sem_etiqueta_e_primeira_sem_etiqueta(self):
        from scripts.video.montar import rodape
        inicios = {1: 0.0, 2: 10.0, 3: 20.0}
        ev = rodape.etiquetas(_P(etiqueta_base=4), inicios, lambda P, t: t)
        self.assertEqual([e.rsplit("}", 1)[1] for e in ev[::3]], ["05", "07"])
        ev = rodape.etiquetas(_P(primeira_sem_etiqueta=True), inicios, lambda P, t: t)
        self.assertEqual([e.rsplit("}", 1)[1] for e in ev[::3]], ["03"])
        ev = rodape.etiquetas(_P("assinatura", etiqueta_base=4), inicios, lambda P, t: t)
        self.assertEqual([e.rsplit("}", 1)[1] for e in ev[::2]], ["05 / What it is", "07 / Next"])

    def test_traco_da_assinatura_tem_largura_minima_e_cresce_com_o_titulo(self):
        from scripts.video.montar import rodape
        P = _P("assinatura")
        minimo = P.pd.etiqueta.assinatura.traco_minimo

        def largura(titulo):
            caminho = rodape.assinatura(P, (0, 3), ("01", titulo))[1].rsplit("}", 1)[1]
            return max(float(x) for x in caminho.replace("m ", "").replace("l ", "").split()[::2])
        self.assertEqual(largura("A"), minimo)
        self.assertGreater(largura("Why the codebase comes first and more words"), minimo)

    def test_risco_e_um_caminho_que_comeca_em_zero(self):
        from scripts.video.montar import rodape
        r = rodape.risco(100, 1.0)
        self.assertTrue(r.startswith("m 0 "))
        self.assertEqual(r.count(" l "), 8)

    def test_ass_t(self):
        from scripts.video.montar.rodape import ass_t
        self.assertEqual(ass_t(3725.5), "1:02:05.50")


@exige_numpy
class MusicaDoPadrao(unittest.TestCase):
    def test_wav_le_direto_e_mp3_passa_pelo_ffmpeg(self):
        import numpy as np
        from unittest import mock
        from scripts.video.montar import audio
        pcm = (np.arange(8, dtype="<i2") * 1000).tobytes()
        with mock.patch.object(audio, "rodar", return_value=SimpleNamespace(returncode=0, stdout=pcm)) as r:
            x = audio.ler_musica("faixa.mp3", 48000, 10.0)
        self.assertEqual(x.shape, (4, 2))
        self.assertIn("-t", r.call_args[0][0])
        with mock.patch.object(audio, "rodar", return_value=SimpleNamespace(returncode=1, stdout=b"")):
            with self.assertRaises(ValueError):
                audio.ler_musica("faixa.mp3", 48000, 10.0)

    def test_padrao_traz_a_faixa_e_o_credito_de_cc_by(self):
        sm = _padrao().som
        self.assertTrue(sm.musica_faixa.endswith("Deliberate-Thought.mp3"))
        self.assertIn("Kevin MacLeod", sm.musica_credito)
        self.assertIn("by/4.0", sm.musica_credito)


if __name__ == "__main__":
    unittest.main()
