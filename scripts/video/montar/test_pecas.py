import unittest
from types import SimpleNamespace
from unittest import mock

from scripts.video.montar.exige_numpy import exige_numpy
from scripts.video.montar.relogio import uniforme


def _pd():
    from scripts.video.montar import padrao
    return padrao.carregar()


def _seg(k, t, dur, cena=1, **mais):
    return {"k": k, "t": t, "n": int(dur * 30), "f0": 0, "cena": cena, "tela": "mapa", **mais}


def _P(motions=(), coberturas=()):
    telas = {"mapa": {"zoom": "dono"}, "camera": {"zoom": "quadro"}}
    return SimpleNamespace(pd=_pd(), relogio=uniforme(_pd().ritmo.velocidade), telas=telas, trechos=[{"tela": "mapa"}, {"tela": "camera"}], motions=list(motions), coberturas=list(coberturas))


def _motion(painel=None, els=(), b=20.0):
    return {"nome": "m", "painel": painel, "a": 10.0, "b": b, "els": [{"t": t, "fim": fim, "pulsos": [], "niveis": [], "d": {"tipo": "texto"}} for t, fim in els]}


@exige_numpy
class TelaParada(unittest.TestCase):
    def test_o_dono_some_no_mapa_cheio_e_no_painel(self):
        from scripts.video.montar.parado import sem_dono
        P = _P([_motion("dono"), _motion("cheio"), _motion()])
        self.assertTrue(sem_dono(P, _seg(0, 0.0, 1, cob=0)))
        self.assertFalse(sem_dono(P, _seg(0, 0.0, 1)))
        self.assertFalse(sem_dono(P, _seg(0, 0.0, 1, mot=[0])))
        self.assertTrue(sem_dono(P, _seg(1, 0.0, 1, mot=[0])))
        self.assertTrue(sem_dono(P, _seg(0, 0.0, 1, mot=[1])))
        self.assertFalse(sem_dono(P, _seg(1, 0.0, 1, mot=[2])))

    def test_maior_parada_e_o_maior_vao_entre_mudancas(self):
        from scripts.video.montar.parado import maior_parada
        self.assertEqual(maior_parada({"a": 0.0, "b": 10.0, "ts": [2.0, 9.0, 15.0]}, uniforme(1.0)), (7.0, 2.0, 9.0))
        self.assertEqual(maior_parada({"a": 0.0, "b": 10.0, "ts": []}, uniforme(1.0)), (10.0, 0.0, 10.0))

    def test_pecas_seguidas_sem_o_dono_contam_juntas(self):
        from scripts.video.montar.parado import trechos_sem_dono
        P = _P(coberturas=[{"els": [{"t": 3.0}, {"t": 8.0}]}])
        runs = trechos_sem_dono(P, [_seg(0, 0.0, 5, cob=0), _seg(0, 5.0, 5, cob=0), _seg(0, 10.0, 5), _seg(0, 15.0, 5, cob=0)])
        self.assertEqual([(r["a"], r["b"]) for r in runs], [(0.0, 10.0), (15.0, 20.0)])
        self.assertEqual(sorted(set(runs[0]["ts"])), [3.0, 8.0])

    def test_video_no_motion_conta_como_imagem_que_muda(self):
        from scripts.video.montar.parado import _do_motion
        m = _motion("cheio", [(10.0, None)], b=14.0)
        m["els"][0]["d"] = {"tipo": "video"}
        self.assertEqual(sorted(set(_do_motion(m))), [10.0, 11.0, 12.0, 13.0, 14.0])

    def _regra(self, els):
        from scripts.video.montar import parado
        P = _P(coberturas=[{"els": [{"t": t} for t in els]}])
        with mock.patch.object(parado, "plano", return_value=([_seg(0, 0.0, 20, cob=0)], None)):
            return parado.regra_parado(P)

    def test_mapa_cheio_parado_mais_que_o_limite_e_violacao(self):
        viol, linhas = self._regra([])
        self.assertEqual(len(viol), 1)
        self.assertIn("18.3 s de imagem parada sem o dono", viol[0])
        self.assertIn("**parada demais**", linhas[-1])

    def test_mapa_cheio_com_peca_nova_a_tempo_passa(self):
        viol, linhas = self._regra([5.0, 10.0, 15.0])
        self.assertEqual(viol, [])
        self.assertIn("certo", linhas[-1])


@exige_numpy
class RitmoDasPecas(unittest.TestCase):
    def test_ultima_peca_que_fica_pouco_em_tela_e_violacao(self):
        from scripts.video.montar.pecas import ultimas_pecas
        self.assertEqual(len(ultimas_pecas(_P([_motion(els=[(11.0, None), (19.0, None)])]))), 1)
        self.assertEqual(ultimas_pecas(_P([_motion(els=[(18.0, None), (11.0, None)])])), [])
        self.assertEqual(ultimas_pecas(_P([_motion(els=[(18.0, 19.9)]), _motion()])), [])
        self.assertIn("0.92 s em tela", ultimas_pecas(_P([_motion(els=[(18.0, 19.0)])]))[0])

    def test_motion_em_tela_cheia_tem_teto_por_cena(self):
        from scripts.video.montar.pecas import motion_cheio
        P = _P([_motion("cheio"), _motion()])
        viol, partes = motion_cheio(P, [_seg(0, 0.0, 5, mot=[0]), _seg(0, 5.0, 5, mot=[1]), _seg(0, 10.0, 10, cena=2, mot=[1])])
        self.assertEqual(partes, {1: 0.5})
        self.assertIn("cena 1: o motion em tela cheia toma 50% da cena", viol[0])
        viol, partes = motion_cheio(P, [_seg(0, 0.0, 4, mot=[0]), _seg(0, 4.0, 6)])
        self.assertEqual((viol, partes), ([], {1: 0.4}))

    def test_painel_com_o_mapa_de_fundo_nao_conta_como_motion_em_tela_cheia(self):
        from scripts.video.montar.pecas import motion_cheio
        P = _P([{**_motion("dono"), "imagem": {"arquivo": "mapa.png"}}])
        self.assertEqual(motion_cheio(P, [_seg(0, 0.0, 9, mot=[0]), _seg(0, 9.0, 1)]), ([], {}))

    def _mapa(self, segs, motions=(), rev=None):
        from scripts.video.montar import pecas
        with mock.patch.object(pecas, "revelacoes", return_value=rev or {}):
            return pecas.mapa_sem_peca(_P(motions), segs)

    def test_mapa_com_o_dono_no_canto_sem_peca_nova_e_violacao(self):
        viol, maior = self._mapa([_seg(0, 0.0, 30)])
        self.assertIn("27.5 s sem peça nova", viol[0])
        self.assertEqual((round(maior[0], 1), *maior[1:]), (27.5, 0.0, 30.0))

    def test_revelacao_motion_e_troca_de_cena_contam_como_peca_nova(self):
        self.assertEqual(self._mapa([_seg(0, 0.0, 30)], rev={1: {"els": [{"t": 10.0}, {"t": 20.0}]}})[0], [])
        self.assertEqual(self._mapa([_seg(0, 0.0, 30, mot=[0])], [_motion(els=[(10.0, None), (20.0, None)])])[0], [])
        self.assertEqual(self._mapa([_seg(0, 0.0, 10), _seg(0, 10.0, 10, cena=2), _seg(0, 20.0, 10, cena=3)])[0], [])

    def test_camera_e_mapa_cheio_ficam_fora_da_conta(self):
        viol, maior = self._mapa([_seg(1, 0.0, 30), _seg(0, 30.0, 30, cob=0)])
        self.assertEqual((viol, maior), ([], (0.0, 0.0, 0.0)))

    def test_regra_junta_as_tres_contas(self):
        from scripts.video.montar import pecas
        P = _P([_motion("cheio", [(19.5, None)])])
        with mock.patch.object(pecas, "revelacoes", return_value={}), mock.patch.object(pecas, "plano", return_value=([_seg(0, 0.0, 30), _seg(0, 30.0, 30, mot=[0])], None)):
            viol, linhas = pecas.regra_pecas(P)
        self.assertEqual(len(viol), 3)
        self.assertEqual(len(linhas), 3)
        self.assertIn("cena 1, 50%", linhas[2])


@exige_numpy
class RecortePorDentro(unittest.TestCase):
    BRUTO = {"arquivo": "a.mp4", "cena": 1, "inicio": 1.0, "fim": 3.0}

    def _parte(self):
        from scripts.video.montar.parte import Parte
        P = Parte.__new__(Parte)
        P.pd, P.cfg, P.telas = _pd(), {}, {"camera": {"zoom": "quadro"}}
        P.fonte = lambda video: SimpleNamespace(nome="a")
        return P

    def test_recorte_chega_ao_trecho(self):
        t = self._parte()._trecho(0, {**self.BRUTO, "recorte": "is that the, the", "fala_fim": 2.7}, None)
        self.assertEqual((t["recorte"], t["fala_fim"]), ("is that the, the", 2.7))
        self.assertIsNone(self._parte()._trecho(0, dict(self.BRUTO), None)["recorte"])

    def test_recorte_sem_fala_fim_e_recusado(self):
        from scripts.video.montar.base import ErroDeMontagem
        with self.assertRaisesRegex(ErroDeMontagem, "trecho 4: o recorte por dentro .* precisa de fala_fim"):
            self._parte()._trecho(3, {**self.BRUTO, "recorte": "is that the, the"}, None)

    def test_a_fala_acaba_no_fala_fim_mesmo_com_som_colado_depois(self):
        import numpy as np
        from scripts.video.montar.medida import fim_da_fala
        db = np.full(500, -60.0, dtype=np.float32)
        db[100:300] = -20.0
        ws = [{"s": 1.0, "e": 2.9}]
        self.assertEqual(fim_da_fala(db, -40.0, {"fala_fim": 2.7, "fim": 3.0}, ws)[0], 3.0)
        self.assertEqual(fim_da_fala(db, -40.0, {"fala_fim": 2.7, "fim": 3.0, "recorte": "is that the"}, ws)[0], 2.7)

    def _avaliar(self, fu, emenda="."):
        from scripts.video.montar import regras
        P = SimpleNamespace(pd=_pd(), trechos=[])
        t = {"i": 0, "recorte": "is that the, the", "emenda": emenda, "fim": 3.0}
        m = {"fim_som": 2.7, "colada": True, "som_depois": 2.72}
        with mock.patch.object(regras, "_quem", return_value="trecho 1"), mock.patch.object(regras, "emenda_solta", return_value=False):
            return regras._avaliar_folga(P, t, m, (0.0, fu, 3.0, {"tom": 2.71, "gravado": 0.01}))

    def test_recorte_com_a_folga_inteira_nao_e_fala_colada(self):
        rotulo, achado = self._avaliar(0.3)
        self.assertEqual((rotulo, list(achado)), ("recorte por dentro", ["recorte"]))
        self.assertIn("sai “is that the, the”", achado["recorte"])
        self.assertIn("ficam 0.01 s da gravação", achado["recorte"])

    def test_recorte_sem_folga_ou_no_meio_da_frase_segue_violacao(self):
        self.assertIn("viol", self._avaliar(0.1)[1])
        self.assertIn("viol", self._avaliar(0.3, emenda=",")[1])


@exige_numpy
class MapaCheioAteOTrecho(unittest.TestCase):
    C = {"cena": 1, "imagem": "mapa.png", "de_caixa": [0, 0, 10, 10], "de": "issue"}

    def _cobertura(self, c):
        from scripts.video.montar.cobertura import _cobertura
        pal = [{"t": 10.0, "e": 10.4, "w": "issue", "k": 0, "cena": 1}]
        P = SimpleNamespace(pd=_pd(), raiz=None)
        with mock.patch("scripts.video.montar.cobertura.caminho_de", return_value="mapa.png"):
            return _cobertura(P, c, (pal, {1: 30.0}, {1: 12.0, 2: 21.5}))

    def test_sem_ate_trecho_vai_ate_o_fim_da_cena(self):
        pd = _pd()
        self.assertEqual(self._cobertura(dict(self.C))["b"], round((30.0 + pd.zoom.cobertura_depois) * pd.quadro.fps) / pd.quadro.fps)

    def test_ate_trecho_acaba_junto_com_o_trecho(self):
        self.assertEqual(self._cobertura({**self.C, "ate_trecho": 2})["b"], 21.5)

    def test_ate_trecho_fora_do_corte_e_recusado(self):
        from scripts.video.montar.base import ErroDeMontagem
        with self.assertRaisesRegex(ErroDeMontagem, r"o trecho 9 \(ate_trecho\) nao esta no corte"):
            self._cobertura({**self.C, "ate_trecho": 9})


@exige_numpy
class LegendaEmUmaLinha(unittest.TestCase):
    def _palavras(self, texto):
        return [{"w": w, "t": i * 0.3, "e": i * 0.3 + 0.25} for i, w in enumerate(texto.split())]

    def test_bloco_que_cabe_fica_em_uma_linha_so(self):
        from scripts.video.montar.legenda import partir
        ws = self._palavras("what was built and you")
        self.assertEqual(partir(ws, lambda w: 1800, _pd()), [ws])

    def test_partir_nunca_devolve_bloco_maior_que_a_largura(self):
        from scripts.video.montar.legenda import _texto, partir
        from scripts.video.montar.legenda_largura import largura
        pd = _pd()
        ws = self._palavras("Every change goes through the same five steps: explore, approve, implement, review and merge. " * 3)
        blocos = partir(ws, lambda w: 1000, pd)
        self.assertEqual([w for b in blocos for w in b], ws)
        self.assertGreater(len(blocos), 3)
        self.assertTrue(all(largura(_texto(b), pd.legenda) <= 1000 for b in blocos))

    def test_palavra_mais_larga_que_a_linha_e_recusada(self):
        from scripts.video.montar.base import ErroDeMontagem
        from scripts.video.montar.legenda import partir
        with self.assertRaisesRegex(ErroDeMontagem, "nao cabe numa linha de 300 px"):
            partir(self._palavras("see supercalifragilisticexpialidocious now"), lambda w: 300, _pd())

    def test_largura_do_texto_acompanha_o_libass(self):
        from scripts.video.montar.legenda_largura import largura
        lg = _pd().legenda
        self.assertAlmostEqual(largura("Every change goes through the same five steps: explore, approve", lg), 1254, delta=8)
        self.assertAlmostEqual(largura("So what the hell are we doing here today, honestly?", lg), 997, delta=8)

    def test_largura_livre_vem_das_margens_de_cada_tela(self):
        from scripts.video.montar.legenda_largura import largura_livre
        pd = _pd()
        self.assertEqual(largura_livre(pd), 1800)
        self.assertEqual(largura_livre(pd, 800), 1480)


if __name__ == "__main__":
    unittest.main()
