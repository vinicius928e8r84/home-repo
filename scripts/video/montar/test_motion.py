import unittest
from types import SimpleNamespace

from scripts.video.montar.exige_numpy import exige_numpy
from scripts.video.montar.relogio import uniforme


def _pd():
    from scripts.video.montar import padrao
    return padrao.carregar()


def _pal(texto, t0=10.0, passo=0.5):
    return [{"t": t0 + i * passo, "e": t0 + i * passo + 0.4, "w": w, "k": 0, "cena": 1} for i, w in enumerate(texto.split())]


def _seg(k, t, n, **mais):
    return {"k": k, "t": t, "n": n, "f0": 0, "cena": 1, "tela": "mapa", **mais}


def _ctx(a=10.0, b=20.0, segs=()):
    pd = _pd()
    return SimpleNamespace(pal=_pal("An issue, a label, a clock."), cena=1, rel=uniforme(pd.ritmo.velocidade), pd=pd, a=a, b=b, segs=list(segs))


@exige_numpy
class HoraDoMotion(unittest.TestCase):
    def test_a_deixa_e_a_hora_em_que_a_palavra_e_dita(self):
        from scripts.video.montar.motion_plano import hora
        ctx = _ctx()
        self.assertAlmostEqual(hora(ctx, "a label", "x"), 11.0)
        self.assertAlmostEqual(hora(ctx, {"na": "a", "vez": 2}, "x"), 12.0)
        self.assertAlmostEqual(hora(ctx, {"na": "a label", "fim": True}, "x"), 11.9)
        self.assertAlmostEqual(hora(ctx, {"na": "issue", "depois": 1.0}, "x"), 10.5 + ctx.pd.ritmo.velocidade)

    def test_inicio_e_fim_sao_os_da_janela(self):
        from scripts.video.montar.motion_plano import hora
        ctx = _ctx()
        self.assertEqual((hora(ctx, "@inicio", "x"), hora(ctx, "@fim", "x")), (10.0, 20.0))

    def test_a_borda_do_trecho_vem_do_plano(self):
        from scripts.video.montar.base import ErroDeMontagem
        from scripts.video.montar.motion_plano import hora
        ctx = _ctx(segs=[_seg(0, 10.0, 60), _seg(1, 12.0, 30)])
        fps = ctx.pd.quadro.fps
        self.assertAlmostEqual(hora(ctx, {"trecho": 2}, "x"), 12.0)
        self.assertAlmostEqual(hora(ctx, {"trecho": 2, "fim": True}, "x"), 12.0 + 30 / fps)
        with self.assertRaisesRegex(ErroDeMontagem, "nao esta no corte"):
            hora(ctx, {"trecho": 9}, "x")

    def test_deixa_que_ninguem_diz_e_recusada(self):
        from scripts.video.montar.base import ErroDeMontagem
        from scripts.video.montar.motion_plano import hora
        with self.assertRaisesRegex(ErroDeMontagem, "nao e dita na cena 1"):
            hora(_ctx(), "a cron job", "x")


@exige_numpy
class ElementoDoMotion(unittest.TestCase):
    E = {"tipo": "texto", "texto": "oi", "x": 1, "y": 2, "na": "label"}

    def test_entra_um_pouco_antes_da_palavra_e_sai_antes_do_fim(self):
        from scripts.video.montar.motion_plano import _elemento
        ctx = _ctx()
        mp = ctx.pd.motion
        e = _elemento(ctx, dict(self.E), {}, "x")
        self.assertEqual((e["t"], e["fim"], e["dur"], e["efeito"]), (round(11.5 - mp.adianto, 4), round(20.0 - mp.saida, 4), mp.duracao, "sobe"))
        self.assertEqual(e["d"], {"tipo": "texto", "texto": "oi"})

    def test_no_painel_a_peca_fica_ate_o_fim_e_sai_so_se_pedirem(self):
        from scripts.video.montar.motion_plano import _elemento
        ctx = _ctx()
        self.assertIsNone(_elemento(ctx, dict(self.E), {"painel": "cheio"}, "x")["fim"])
        self.assertEqual(_elemento(ctx, {**self.E, "sai": {"na": "clock"}}, {"painel": "cheio"}, "x")["fim"], 12.5)

    def test_pulsos_e_niveis_viram_horas(self):
        from scripts.video.montar.motion_plano import _elemento
        e = _elemento(_ctx(), {**self.E, "pulsos": [{"na": "clock"}], "niveis": [["clock", 0.2]]}, {}, "x")
        self.assertEqual((e["pulsos"], e["niveis"]), ([12.5], [[12.5, 0.2]]))

    def test_o_adianto_nao_tira_a_primeira_palavra_da_janela(self):
        from scripts.video.montar.motion_plano import _elemento
        self.assertEqual(_elemento(_ctx(), {**self.E, "na": "An issue"}, {}, "x")["t"], 10.0)

    def test_deixa_fora_da_janela_e_recusada(self):
        from scripts.video.montar.base import ErroDeMontagem
        from scripts.video.montar.motion_plano import _elemento
        with self.assertRaisesRegex(ErroDeMontagem, "cai fora da janela"):
            _elemento(_ctx(a=12.0), dict(self.E), {}, "x")

    def test_efeito_que_nao_existe_e_recusado(self):
        from scripts.video.montar.base import ErroDeMontagem
        from scripts.video.montar.motion_plano import _elemento
        with self.assertRaisesRegex(ErroDeMontagem, "efeito desconhecido"):
            _elemento(_ctx(), {**self.E, "efeito": "gira"}, {}, "x")


@exige_numpy
class JanelaDoMotion(unittest.TestCase):
    def _resolver(self, m):
        from scripts.video.montar.motion_plano import resolver
        pd = _pd()
        return resolver(SimpleNamespace(pd=pd, relogio=uniforme(pd.ritmo.velocidade)), m, (_pal("An issue, a label, a clock."), {1: 10.0}, {1: 20.0}, [])), pd

    def test_sem_de_nem_ate_a_janela_e_a_cena_inteira(self):
        r, _ = self._resolver({"cena": 1})
        self.assertEqual((r["a"], r["b"], r["els"], r["nome"]), (10.0, 20.0, [], "da cena 1"))

    def test_painel_pode_ter_uma_imagem_de_fundo(self):
        r, _ = self._resolver({"cena": 1, "painel": "dono", "imagem": {"arquivo": "motion/mapa.png"}})
        self.assertEqual((r["painel"], r["imagem"]), ("dono", {"arquivo": "motion/mapa.png"}))
        self.assertIsNone(self._resolver({"cena": 1})[0]["imagem"])

    def test_mutante_imagem_do_painel_cobre_o_quadro_inteiro_no_fundo_do_mapa(self):
        import tempfile
        from pathlib import Path
        from PIL import Image
        from scripts.video.montar.motion_video import Pintor
        pd = _pd()
        tam = (pd.quadro.largura, pd.quadro.altura)
        with tempfile.TemporaryDirectory() as d:
            im = Image.new("RGB", (192, 108), (200, 10, 10))
            im.paste((16, 16, 17), (0, 0, 5, 5))
            im.save(Path(d) / "mapa.png")
            pintor = Pintor.__new__(Pintor)
            pintor.P, pintor.q, pintor.paineis = SimpleNamespace(pd=pd, raiz=Path(d)), pd.quadro, {}
            pintor.p, pintor.g = {"zoom": 1.0}, {"dono": [1344, 698, 1920, 1080], "zoom_ok": False}
            im = pintor._painel(0, {"fundo": [12, 12, 12], "painel": "dono", "imagem": {"arquivo": "mapa.png"}})
        self.assertEqual(im.size, tam)
        self.assertEqual(im.getpixel((100, 100)), (200, 10, 10, 255))
        self.assertEqual(im.getpixel((1700, 900)), (200, 10, 10, 255))
        self.assertEqual(im.getpixel((10, 10)), (12, 12, 12, 255))

    def test_janela_falada_ganha_as_margens_do_padrao(self):
        r, pd = self._resolver({"cena": 1, "nome": "m", "de": "issue", "ate": "label", "elementos": [{"tipo": "texto", "texto": "a", "x": 0, "y": 0, "na": "label"}]})
        fps, mp = pd.quadro.fps, pd.motion
        self.assertEqual((r["a"], r["b"]), (round((10.5 - mp.antes) * fps) / fps, round((11.9 + mp.depois) * fps) / fps))
        self.assertEqual(len(r["els"]), 1)

    def test_janela_que_acaba_antes_de_comecar_e_recusada(self):
        from scripts.video.montar.base import ErroDeMontagem
        with self.assertRaisesRegex(ErroDeMontagem, "acaba antes de comecar"):
            self._resolver({"cena": 1, "de": "clock", "ate": "issue"})

    def test_cena_fora_do_corte_e_recusada(self):
        from scripts.video.montar.base import ErroDeMontagem
        from scripts.video.montar.motion_plano import resolver
        with self.assertRaisesRegex(ErroDeMontagem, "a cena 7 nao esta no corte"):
            resolver(SimpleNamespace(pd=_pd(), relogio=uniforme(1.0)), {"cena": 7}, ([], {1: 10.0}, {1: 20.0}, []))

    def test_etiquetas_viram_uma_fileira_de_pecas(self):
        r, _ = self._resolver({"cena": 1, "elementos": [{"tipo": "etiquetas", "x": 100, "y": 50, "itens": [{"texto": "issue", "na": "issue"}, {"texto": "label", "na": "label"}]}]})
        self.assertEqual([e["d"]["tipo"] for e in r["els"]], ["etiqueta", "etiqueta"])
        self.assertLess(r["els"][0]["x"], r["els"][1]["x"])

    def test_eventos_sao_as_horas_em_que_a_imagem_muda(self):
        from scripts.video.montar.motion_plano import eventos, tem_video
        m = {"a": 10.0, "b": 20.0, "els": [{"t": 11.0, "pulsos": [12.0], "niveis": [[13.0, 0.5]], "fim": 19.0, "d": {"tipo": "texto"}},
                                           {"t": 25.0, "pulsos": [], "niveis": [], "fim": None, "d": {"tipo": "video"}}]}
        self.assertEqual(eventos(m), [10.0, 11.0, 12.0, 13.0, 19.0])
        self.assertTrue(tem_video(m))


@exige_numpy
class MarcasDoMotion(unittest.TestCase):
    def _P(self, **m):
        return SimpleNamespace(pd=_pd(), cfg={}, motions=[{"nome": "m", "a": 11.0, "b": 12.0, "tela": None, "painel": None, **m}])

    def test_painel_parte_o_trecho_nas_bordas(self):
        from scripts.video.montar.motion_plano import _marcar
        P = self._P(painel="cheio")
        segs = [_seg(0, 10.0, 3 * P.pd.quadro.fps)]
        _marcar(P, segs)
        self.assertEqual([(s["t"], s.get("mot")) for s in segs], [(10.0, None), (11.0, [0]), (12.0, None)])

    def test_motion_ancorado_nao_parte_o_trecho(self):
        from scripts.video.montar.motion_plano import _marcar
        P = self._P()
        segs = [_seg(0, 10.0, 3 * P.pd.quadro.fps), _seg(1, 13.0, 30)]
        _marcar(P, segs)
        self.assertEqual([s.get("mot") for s in segs], [[0], None])

    def test_motion_que_troca_a_tela_marca_a_peca(self):
        from scripts.video.montar.motion_plano import _marcar
        P = self._P(tela="mapa cheio")
        segs = [_seg(0, 10.0, 3 * P.pd.quadro.fps)]
        _marcar(P, segs)
        self.assertEqual([s["tela"] for s in segs], ["mapa", "mapa cheio", "mapa"])

    def test_motion_em_cima_de_cobertura_e_recusado(self):
        from scripts.video.montar.base import ErroDeMontagem
        from scripts.video.montar.motion_plano import _marcar
        with self.assertRaisesRegex(ErroDeMontagem, "em cima de um mapa em tela cheia"):
            _marcar(self._P(), [_seg(0, 10.0, 90, cob=0)])

    def test_parte_sem_motions_fica_sem_nada(self):
        from scripts.video.montar.motion_plano import animar
        P = self._P()
        animar(P, [])
        self.assertEqual(P.motions, [])


@exige_numpy
class DesenhoDoMotion(unittest.TestCase):
    def test_fileira_quebra_a_linha_quando_passa_da_largura(self):
        from scripts.video.montar.desenho import fileira
        nomes = ["issue", "label", "clock", "cron job", "another agent"]
        pecas = fileira({"x": 100, "y": 50, "largura": 300, "cor": "laranja", "itens": [{"texto": n, "na": n} for n in nomes]})
        self.assertEqual([(p["tipo"], p["cor"], p["na"]) for p in pecas], [("etiqueta", "laranja", n) for n in nomes])
        self.assertEqual((pecas[0]["x"], pecas[0]["y"]), (100, 50))
        self.assertGreater(pecas[1]["x"], pecas[0]["x"])
        descidas = [p for p in pecas if p["y"] > 50]
        self.assertTrue(descidas)
        self.assertEqual(descidas[0]["x"], 100)

    def test_cada_tipo_de_peca_vira_imagem(self):
        from scripts.video.montar.desenho import imagem_de
        pecas = [{"tipo": "texto", "texto": "Lauren Tan", "tamanho": 96}, {"tipo": "caixa", "largura": 400, "altura": 150, "cor": "roxo", "texto": "Agents"},
                 {"tipo": "etiqueta", "texto": "issue", "cor": "laranja"}, {"tipo": "barra", "largura": 10, "altura": 190, "cor": "roxo"},
                 {"tipo": "risco", "largura": 400, "altura": 150}, {"tipo": "linha", "largura": 34, "altura": 68, "pontos": [[[3, 34], [30, 34]]]},
                 {"tipo": "forma", "tamanho": [128, 128], "raio": 28, "fundo": [27, 26, 23], "poligonos": [{"cor": [255, 210, 122], "pontos": [[64, 14], [64, 114], [38, 92]]}]}]
        for d in pecas:
            im = imagem_de(d, None)
            self.assertGreater(min(im.size), 0, d["tipo"])
        self.assertEqual(imagem_de(pecas[1], None).size, (400, 150))
        self.assertEqual(imagem_de(pecas[6], None).size, (128, 128))

    def test_tipo_de_peca_que_nao_existe_e_recusado(self):
        from scripts.video.montar.base import ErroDeMontagem
        from scripts.video.montar.desenho import imagem_de
        with self.assertRaisesRegex(ErroDeMontagem, "tipo de desenho desconhecido"):
            imagem_de({"tipo": "holograma"}, None)


@exige_numpy
class EfeitosDoMotion(unittest.TestCase):
    def _img(self):
        from PIL import Image
        return Image.new("RGBA", (100, 40), (255, 255, 255, 255))

    def test_no_fim_da_entrada_a_peca_esta_no_lugar(self):
        from scripts.video.montar import motion
        for efeito in motion.EFEITOS:
            self.assertEqual(motion.entrada(self._img(), efeito, 1.0)[1:], (0.0, 0.0, 1.0, 1.0), efeito)

    def test_cada_efeito_comeca_do_seu_jeito(self):
        from scripts.video.montar import motion
        im = self._img()
        self.assertEqual(motion.entrada(im, "sobe", 0.0)[1:], (0.0, 28.0, 0.0, 1.0))
        self.assertEqual(motion.entrada(im, "esq", 0.0)[1:3], (-56.0, 0.0))
        self.assertEqual(motion.entrada(im, "dir", 0.0)[1:3], (56.0, 0.0))
        self.assertAlmostEqual(motion.entrada(im, "pop", 0.0)[4], 0.6)
        self.assertEqual(motion.entrada(im, "traco", 0.5)[0].size, (50, 40))
        self.assertEqual(motion.entrada(im, "some", 0.0)[3], 0.0)

    def test_pulso_so_mexe_dentro_da_sua_janela(self):
        from scripts.video.montar import motion
        self.assertEqual((motion.pulso(4.9, [5.0]), motion.pulso(5.6, [5.0])), (1.0, 1.0))
        self.assertAlmostEqual(motion.pulso(5.25, [5.0]), 1.07)

    def test_nivel_anda_entre_os_pontos(self):
        from scripts.video.montar import motion
        pts = [[5.0, 1.0], [6.0, 0.2]]
        self.assertEqual((motion.nivel(1.0, []), motion.nivel(4.0, pts), motion.nivel(9.0, pts)), (1.0, 1.0, 0.2))
        self.assertAlmostEqual(motion.nivel(5.5, pts), 0.6)

    def test_video_do_motion_pode_ser_cortado_antes_de_caber_na_caixa(self):
        from unittest import mock
        from scripts.video.montar import motion_video
        P = SimpleNamespace(pd=_pd(), raiz=None)
        d = {"arquivo": "/x/demo.mp4", "largura": 1408, "altura": 762}
        with mock.patch.object(motion_video.subprocess, "Popen") as popen:
            motion_video.Leitor(P, {**d, "corte": [0, 0, 1916, 1036], "velocidade": 1.09}, 2.0)
            motion_video.Leitor(P, d, 0.0)
        com, sem = [c.args[0] for c in popen.call_args_list]
        self.assertEqual(com[com.index("-vf") + 1], "crop=1916:1036:0:0,setpts=PTS/1.09,fps=30,scale=1408:762:flags=lanczos")
        self.assertEqual(com[com.index("-ss") + 1], "2.1800")
        self.assertEqual(sem[sem.index("-vf") + 1], "setpts=PTS/1.0,fps=30,scale=1408:762:flags=lanczos")

    def test_estado_da_peca_em_cada_hora(self):
        from scripts.video.montar.motion_video import SAIDA, estado_de
        e = {"t": 5.0, "dur": 0.4, "fim": 8.0, "pulsos": [], "niveis": []}
        self.assertIsNone(estado_de(e, 4.99))
        self.assertEqual(estado_de(e, 5.2), (0.5, 1.0, 1.0))
        self.assertEqual(estado_de(e, 7.0), (1.0, 1.0, 1.0))
        self.assertEqual(estado_de(e, 8.0 + SAIDA / 2), (1.0, 1.0, 0.5))
        self.assertIsNone(estado_de(e, 8.0 + SAIDA))
        self.assertEqual(estado_de({**e, "fim": None}, 99.0), (1.0, 1.0, 1.0))


if __name__ == "__main__":
    unittest.main()
