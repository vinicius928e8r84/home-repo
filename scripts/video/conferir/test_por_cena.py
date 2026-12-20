import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from scripts.video.montar.exige_numpy import NO_CI, TEM_NUMPY, exige_numpy

if TEM_NUMPY or NO_CI:
    from scripts.video.conferir import passada_parte, por_cena, sincronia

ASS = ["Dialogue: 0,0:00:01.00,0:00:03.00,F,,0,0,0,,um", "Dialogue: 0,0:00:10.00,0:00:12.00,F,,0,0,0,,dois"]


def peca(v0, k):
    return {"t": v0, "k": k, "v0": v0, "v1": v0 + 5}


def na_borda(a, b):
    return [(x, y) for x, y in ((0.0, 8.0), (8.0, None)) if por_cena.na_janela({"ini": x, "fim": y}, a, b)]


@exige_numpy
class PorCena(unittest.TestCase):
    def setUp(self):
        self.pasta = tempfile.TemporaryDirectory()
        self.addCleanup(self.pasta.cleanup)
        self.ass = Path(self.pasta.name) / "legendas.ass"
        self.clipes = {0: "a.mp4", 1: "b.mp4"}
        self.vel = 1.0
        self.cod = {"fios": 2}
        self.codigo = "v1"
        ass = mock.patch.object(por_cena.cache, "assinatura_do_codigo", side_effect=lambda *m: self.codigo)
        ass.start()
        self.addCleanup(ass.stop)

    def cenas(self, falas=ASS, troca=None, inicios=(0.0, 8.0)):
        self.clipes.update(troca or {})
        self.ass.write_text("\n".join(falas), encoding="utf-8")
        P = SimpleNamespace(trab=Path(self.pasta.name), trechos=[{"cena": 1}, {"cena": 2}], pd=SimpleNamespace(codificacao=SimpleNamespace(**self.cod)))
        c = SimpleNamespace(parte=P, op=SimpleNamespace(legendas=None), lembrar=lambda _, f: f())
        with mock.patch.object(por_cena, "pecas_no_video", return_value=[peca(inicios[0], 0), peca(inicios[1], 1)]), \
                mock.patch.object(por_cena, "clipe_de", side_effect=lambda P, s: (Path(self.clipes[s["k"]]), None)), \
                mock.patch.object(por_cena, "velocidade_em", side_effect=lambda P, t: self.vel):
            return por_cena.cenas_do_video(c)

    def chaves(self, **kw):
        return [x["chave"] for x in self.cenas(**kw)]

    def test_as_cenas_cobrem_o_video_do_zero_ao_fim(self):
        c = self.cenas()
        self.assertEqual([(x["ini"], x["fim"]) for x in c], [(0.0, 8.0), (8.0, None)])

    def test_mudar_uma_fala_so_muda_a_chave_da_cena_dela(self):
        a = self.chaves()
        b = self.chaves(falas=[ASS[0], ASS[1].replace("dois", "tres")])
        self.assertEqual(a[0], b[0])
        self.assertNotEqual(a[1], b[1])

    def test_o_clipe_trocado_so_muda_a_cena_dele(self):
        a = self.chaves()
        b = self.chaves(troca={1: "c.mp4"})
        self.assertEqual(a[0], b[0])
        self.assertNotEqual(a[1], b[1])

    def test_a_cena_que_comeca_mais_tarde_tem_outra_chave_mesmo_com_os_mesmos_clipes(self):
        a = self.chaves()
        b = self.chaves(inicios=(0.0, 9.0))
        self.assertEqual(a[0] == b[0], False)
        self.assertNotEqual(a[1], b[1])

    def test_a_primeira_cena_comeca_em_zero_e_as_cenas_saem_em_ordem_de_tempo(self):
        c = self.cenas(inicios=(0.5, 8.0))
        self.assertEqual(c[0]["ini"], 0.0)
        self.clipes = {0: "b.mp4", 1: "a.mp4"}
        with mock.patch.object(por_cena, "pecas_no_video", return_value=[peca(8.0, 1), peca(0.0, 0)]):
            self.assertEqual([x["ini"] for x in self.cenas_sem_pecas()], [0.0, 8.0])

    def cenas_sem_pecas(self):
        P = SimpleNamespace(trab=Path(self.pasta.name), trechos=[{"cena": 1}, {"cena": 2}], pd=SimpleNamespace(codificacao=SimpleNamespace(**self.cod)))
        c = SimpleNamespace(parte=P, op=SimpleNamespace(legendas=None), lembrar=lambda _, f: f())
        with mock.patch.object(por_cena, "clipe_de", side_effect=lambda P, s: (Path(self.clipes[s["k"]]), None)), mock.patch.object(por_cena, "velocidade_em", return_value=1.0):
            return por_cena.cenas_do_video(c)

    def test_a_fala_que_so_encosta_na_borda_da_cena_nao_entra(self):
        falas = ["Dialogue: 0,0:00:06.00,0:00:08.00,F,,0,0,0,,fim", "Dialogue: 0,0:00:08.00,0:00:09.00,F,,0,0,0,,ini"]
        a = self.chaves(falas=falas)
        b = self.chaves(falas=[falas[0].replace("fim", "FIM"), falas[1]])
        c = self.chaves(falas=[falas[0], falas[1].replace("ini", "INI")])
        self.assertEqual((a[1] == b[1], a[0] == b[0]), (True, False))
        self.assertEqual((a[0] == c[0], a[1] == c[1]), (True, False))

    def test_a_janela_que_so_encosta_na_borda_nao_pega_a_cena_vizinha(self):
        self.assertEqual(na_borda(8.0, 9.0), [(8.0, None)])
        self.assertEqual(na_borda(7.0, 8.0), [(0.0, 8.0)])

    def test_mudar_a_codificacao_ou_o_codigo_do_final_muda_a_chave_de_todas_as_cenas(self):
        a = self.chaves()
        self.cod = {"fios": 4}
        b = self.chaves()
        self.cod = {"fios": 2}
        self.codigo = "v2"
        c = self.chaves()
        for outra in (b, c):
            self.assertEqual([x == y for x, y in zip(a, outra)], [False, False])

    def test_o_codigo_que_mede_entra_na_chave(self):
        c = self.contexto(self.pasta.name, [{"ini": 0.0, "fim": None, "chave": "A"}])
        with mock.patch.object(por_cena.cache, "assinatura_do_codigo", return_value="v1"):
            por_cena.lembrar(c, (0, 1), lambda: [1], ("t", 1, ()))
        with mock.patch.object(por_cena.cache, "assinatura_do_codigo", return_value="v2"):
            self.assertEqual(por_cena.lembrar(c, (0, 1), lambda: [2], ("t", 1, ())), [2])

    def test_a_velocidade_muda_a_chave(self):
        a = self.chaves()
        self.vel = 1.1
        self.assertNotEqual(a, self.chaves())

    def contexto(self, pasta, cenas):
        P = object()
        c = SimpleNamespace(parte=P, op=SimpleNamespace(cache=pasta), lembrar=lambda _, f: cenas)
        return c

    def lembrar(self, c, janela, fazer, extra=1):
        with mock.patch.object(por_cena.cache, "assinatura_do_codigo", return_value="x"):
            return por_cena.lembrar(c, janela, fazer, ("t", extra, ()))

    def test_so_a_cena_da_janela_entra_na_chave_do_resultado(self):
        cenas = [{"ini": 0.0, "fim": 8.0, "chave": "A"}, {"ini": 8.0, "fim": None, "chave": "B"}]
        chamadas = []
        c = self.contexto(self.pasta.name, cenas)
        self.lembrar(c, (1.0, 2.0), lambda: chamadas.append(1) or [1])
        cenas[1]["chave"] = "C"
        self.assertEqual(self.lembrar(c, (1.0, 2.0), lambda: chamadas.append(1) or [2]), [1])
        self.lembrar(c, (9.0, 10.0), lambda: chamadas.append(1) or [3])
        self.assertEqual(len(chamadas), 2)

    def test_janela_na_emenda_olha_as_duas_cenas(self):
        cenas = [{"ini": 0.0, "fim": 8.0, "chave": "A"}, {"ini": 8.0, "fim": None, "chave": "B"}]
        c = self.contexto(self.pasta.name, cenas)
        self.assertEqual(self.lembrar(c, (7.5, 8.5), lambda: [1]), [1])
        cenas[1]["chave"] = "C"
        self.assertEqual(self.lembrar(c, (7.5, 8.5), lambda: [2]), [2])

    def test_sem_cache_ou_sem_parte_mede_sempre(self):
        c = SimpleNamespace(parte=None, op=SimpleNamespace(cache=self.pasta.name))
        self.assertEqual(por_cena.lembrar(c, (0, 1), lambda: [7], ("t", 1, ())), [7])
        c = SimpleNamespace(parte=object(), op=SimpleNamespace(cache=""))
        self.assertEqual(por_cena.lembrar(c, (0, 1), lambda: [8], ("t", 1, ())), [8])

    def test_o_dado_diferente_mede_de_novo(self):
        cenas = [{"ini": 0.0, "fim": None, "chave": "A"}]
        c = self.contexto(self.pasta.name, cenas)
        self.assertEqual(self.lembrar(c, (0, 1), lambda: [1], extra=1), [1])
        self.assertEqual(self.lembrar(c, (0, 1), lambda: [2], extra=2), [2])


    def test_a_sincronia_guarda_so_a_imagem_da_peca_na_janela_dela(self):
        q = {"t": 1.0, "v0": 2.0, "v1": 7.0, "k": 0, "fonte": "f"}
        fonte = SimpleNamespace(video=__file__)
        c = SimpleNamespace(parte=SimpleNamespace(fontes={"f": fonte}))
        with mock.patch.object(sincronia, "escolher", return_value=[q]), mock.patch.object(sincronia, "medir_som", return_value=(1.0, 0.9)), \
                mock.patch.object(sincronia, "medir_imagem", return_value=5.0) as imagem, mock.patch.object(sincronia.por_cena, "lembrar", side_effect=lambda c, j, f, d: f()) as guardar:
            saida = sincronia.medir_pecas(c)
        self.assertEqual((saida[0]["imagem"], saida[0]["som"], imagem.call_count), (5.0, 1.0, 1))
        self.assertEqual((guardar.call_args[0][3][0], guardar.call_args[0][1], guardar.call_args[0][3][1][0]), ("sincronia-imagem", (2.0, 7.0), q))
        self.assertEqual(guardar.call_args[0][3][1][1][0], str(Path(__file__).resolve()))

    def test_a_passada_guarda_o_enquadramento_de_cada_emenda_na_janela_dela(self):
        e = {"t": 10.0, "achados": ["a"]}
        with mock.patch.object(passada_parte.passada_imagem, "detector", return_value=None), mock.patch.object(passada_parte.passada_imagem, "enquadramento_da_emenda", return_value=["rosto"]), \
                mock.patch.object(passada_parte.por_cena, "lembrar", side_effect=lambda c, j, f, d: f()) as guardar:
            saida = passada_parte.juntar_imagem(SimpleNamespace(video="v"), {}, [e])
        self.assertEqual((saida[0]["rosto"], saida[0]["achados"]), (["rosto"], ["a", "rosto"]))
        self.assertEqual((guardar.call_args[0][3][:2], guardar.call_args[0][1]), (("passada-rosto", e), (9.5, 10.5)))
        self.assertIn(passada_parte.passada_imagem, guardar.call_args[0][3][2])


if __name__ == "__main__":
    unittest.main()
