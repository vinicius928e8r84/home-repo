import json
import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from scripts import pessoal
from scripts.video.montar.exige_numpy import exige_numpy
from scripts.video.montar.test_portadas import _padrao

FONTES = Path(__file__).resolve().parents[1] / "fontes-tipo"
CREDITO = "Deliberate Thought by Kevin MacLeod (incompetech.com), licensed under Creative Commons: By Attribution 4.0 License, http://creativecommons.org/licenses/by/4.0/"


@exige_numpy
class LegendaVotada(unittest.TestCase):
    def _estilo(self):
        from scripts.video.montar import ass
        P = SimpleNamespace(pd=_padrao(), telas={})
        return next(e for e in ass._estilos(P) if e.startswith("Style: Fala"))

    def test_estilo_da_fala_e_o_votado_fonte_cinza_contorno_e_sombra(self):
        campos = self._estilo().split(":", 1)[1].split(",")
        self.assertEqual(campos[1], "Shantell Sans Bold")
        self.assertEqual(campos[2], "46")
        self.assertEqual((campos[3], campos[4]), ("&H00FFFFFF", "&H00A8A8A8"))
        self.assertEqual((campos[5], campos[6]), ("&H000E0B0B", "&H80000000"))
        self.assertEqual((campos[16], campos[17]), ("2.2", "2.5"))

    def test_a_fonte_votada_esta_no_repositorio(self):
        self.assertTrue((FONTES / _padrao().legenda.arquivo_da_fonte).exists())
        self.assertTrue((FONTES / _padrao().etiqueta.arquivo_da_fonte).exists())


@exige_numpy
class RodapeVotado(unittest.TestCase):
    def _P(self, nome="What it isn't", arquivo="mapas/x/parte-1-cena-3.mp4"):
        return SimpleNamespace(pd=_padrao(etiqueta__modo="caixa"), cfg={}, trechos=[], telas={}, cenas={1: {"nome": nome, "mapa": {"arquivo": arquivo}}})

    def test_o_rodape_vai_para_o_lugar_que_o_mapa_deixa_livre(self):
        from scripts.video.montar import rodape, rodape_lugar
        with mock.patch.object(rodape_lugar, "lugar", return_value=(700, 60)) as lugar, mock.patch.object(rodape, "mapas_da_serie", return_value=FONTES):
            ev = rodape.etiquetas(self._P("The three parts", "mapas/x/sem-fonte.mp4"), {1: 0.0}, lambda P, t: t)
        self.assertEqual(lugar.call_count, 1)
        self.assertIn("\\pos(700,156)", ev[0])

    def test_a_caixa_do_dono_conta_como_tinta_para_o_rodape(self):
        import numpy as np
        from scripts.video.montar import rodape_lugar
        quadro = np.full((1080, 1920, 3), 12, dtype=np.uint8)
        base = SimpleNamespace(pronto=False, fundo=(12, 12, 12), quadro=lambda t, s: quadro, fechar=lambda: None)
        P = SimpleNamespace(cenas={1: {"mapa": {"ancoras": []}}})
        t = {"i": 0, "cena": 1, "tela": "mapa"}
        with mock.patch.object(rodape_lugar, "Base", return_value=base), mock.patch.object(rodape_lugar, "geo_do", return_value={"dono": [1300, 700, 1900, 1080]}):
            m = rodape_lugar.mascara_da_cena(P, t)
        self.assertTrue(m[700:1080, 1300:1900].all())
        self.assertFalse(m[0:600, 0:1200].any())


@exige_numpy
class RodapeSemTituloRepetido(unittest.TestCase):
    def _P(self, nome, arquivo="mapas/x/parte-1-cena-3.mp4"):
        return SimpleNamespace(pd=_padrao(etiqueta__modo="caixa"), cfg={}, trechos=[], telas={}, cenas={1: {"nome": nome, "mapa": {"arquivo": arquivo}}})

    def _com_fonte(self, passos):
        pasta = tempfile.TemporaryDirectory()
        self.addCleanup(pasta.cleanup)
        Path(pasta.name, "parte-1-cena-3.json").write_text(json.dumps({"passos": passos}), encoding="utf-8")
        return mock.patch("scripts.video.montar.rodape.mapas_da_serie", return_value=Path(pasta.name))

    def test_titulo_igual_na_tela_desde_o_comeco_tira_o_rodape(self):
        from scripts.video.montar import rodape
        with self._com_fonte([{"na": "@inicio", "pecas": [{"tipo": "titulo", "texto": "What it isn't"}]}]):
            self.assertTrue(rodape.titulo_do_mapa_na_tela(self._P("what IT isn't"), 1, "what IT isn't"))
            self.assertEqual(rodape.etiquetas(self._P("What it isn't"), {1: 0.0}, lambda P, t: t), [])

    def test_mutante_titulo_diferente_ou_que_so_entra_depois_deixa_o_rodape(self):
        from scripts.video.montar import rodape, rodape_lugar
        with self._com_fonte([{"na": "@inicio", "pecas": [{"tipo": "titulo", "texto": "Software Factory"}]},
                              {"na": "first thing", "pecas": [{"tipo": "titulo", "texto": "What it isn't"}]},
                              {"na": "@inicio", "pecas": [{"tipo": "texto", "texto": "What it isn't"}]}]):
            with mock.patch.object(rodape_lugar, "lugar", return_value=(70, 760)):
                ev = rodape.etiquetas(self._P("What it isn't"), {1: 0.0}, lambda P, t: t)
        self.assertEqual(len(ev), 3)

    def test_sem_fonte_do_mapa_o_rodape_fica(self):
        from scripts.video.montar import rodape
        with self._com_fonte([]):
            self.assertFalse(rodape.titulo_do_mapa_na_tela(self._P("A", "mapas/x/nao-existe.mp4"), 1, "A"))

    def test_sem_a_pasta_pessoal_a_cena_com_mapa_diz_o_que_falta(self):
        from scripts.video.montar import chave_do_mapa, rodape
        P = self._P("A")
        P.cenas[1]["mapa"]["arquivo"] = "mapas/x/parte-1-cena-3.mp4"
        with mock.patch.dict(os.environ, {"HOME_PESSOAL": "/nao/existe"}):
            for chamada in (lambda: rodape.titulo_do_mapa_na_tela(P, 1, "A"), lambda: chave_do_mapa.rotulos(P, 1)):
                with self.assertRaisesRegex(pessoal.Falta, "videos/serie/mapas"):
                    chamada()


@exige_numpy
class MusicaVotada(unittest.TestCase):
    def _montar(self, existe):
        import numpy as np
        from scripts.video.montar import som
        raiz = tempfile.TemporaryDirectory()
        self.addCleanup(raiz.cleanup)
        if existe:
            Path(raiz.name, "musica").mkdir()
            Path(raiz.name, "musica", "Deliberate-Thought.mp3").write_bytes(b"x")
        P = SimpleNamespace(pd=_padrao(), cfg={}, raiz=Path(raiz.name), trab=Path(raiz.name))
        sr = P.pd.quadro.amostragem
        falas, linhas = [], []
        real = np.full((sr * 4, 2), 0.1, dtype=np.float32)
        sintetica = np.full((sr * 4, 2), 0.2, dtype=np.float32)
        with mock.patch.object(som, "ler_musica", side_effect=lambda *a: falas.append(str(a[0])) or real), \
                mock.patch.object(som, "gerar_musica", return_value=sintetica), mock.patch.object(som, "gravar_wav"), \
                mock.patch.object(som, "lufs", return_value=P.pd.som.lufs_musica), mock.patch.object(som, "dizer", side_effect=linhas.append):
            mus = som._musica(P, 3.0, sr * 3)
        return mus, falas, linhas

    def test_com_o_arquivo_da_deliberate_thought_a_musica_e_ela_e_o_credito_sai_no_log(self):
        mus, lidas, linhas = self._montar(True)
        self.assertEqual(len(lidas), 1)
        self.assertTrue(lidas[0].endswith("musica/Deliberate-Thought.mp3"))
        self.assertIn(f"musica: musica/Deliberate-Thought.mp3; credito para a descricao: {CREDITO}", linhas)
        self.assertAlmostEqual(float(mus[int(48000 * 1.5), 0]), 0.045, places=3)

    def test_sem_o_arquivo_cai_na_base_sintetica_sem_credito(self):
        mus, lidas, linhas = self._montar(False)
        self.assertEqual((lidas, linhas), ([], []))
        self.assertAlmostEqual(float(mus[int(48000 * 1.5), 0]), 0.2, places=3)

    def test_credito_do_padrao_e_o_da_licenca_cc_by_4(self):
        self.assertEqual(_padrao().som.musica_credito, CREDITO)
        self.assertEqual(_padrao().som.musica_faixa, "musica/Deliberate-Thought.mp3")


@exige_numpy
class DeslocarNoSom(unittest.TestCase):
    def test_o_som_chama_deslocar_com_as_partes_cortadas_e_usa_o_que_ele_mexe(self):
        import numpy as np
        from scripts.video.montar import som
        pd = _padrao()
        spf = pd.quadro.amostragem // pd.quadro.fps
        mic = np.zeros(spf * 60, dtype="<i2")
        P = SimpleNamespace(pd=pd, fontes={"f": SimpleNamespace(limiar=-44.0)}, trechos=[{}])
        segs = [{"fonte": "f", "k": 0, "f0": 0, "n": 10}, {"fonte": "f", "k": 0, "f0": 20, "n": 10}]

        def marca(P_, segs_, partes_, mics_):
            partes_[0][:] = 7.0
        voz = mock.patch.object(som, "_peca_de_voz", side_effect=lambda P_, p, m: np.zeros(p["n"] * spf, dtype=np.float32))
        with voz, mock.patch.object(som, "_microfones", return_value={"f": mic}), mock.patch.object(som.corte_pausa, "deslocar", side_effect=marca) as d:
            partes, _ = som._cortar_o_microfone(P, segs)
        self.assertEqual(d.call_count, 1)
        self.assertTrue((partes[0] == 7.0).all())


if __name__ == "__main__":
    unittest.main()
