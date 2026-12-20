import io
import tempfile
import unittest
from contextlib import ExitStack, redirect_stderr, redirect_stdout
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from scripts.video.montar.exige_numpy import exige_numpy
from scripts.video.montar.test_pecas import _motion, _P, _seg
from scripts.video.montar.test_portadas import _padrao

VEL = 1.09
LINK = "youtube.com/watch?v=O_zcc6Xl12g"
PAROU = "ha violacao das regras do dono"


def _calado(pilha):
    pilha.enter_context(redirect_stdout(io.StringIO()))
    pilha.enter_context(redirect_stderr(io.StringIO()))


@exige_numpy
class RegrasQueParamAMontagem(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.motions = []

    def _tudo(self, segs, comando="tudo"):
        from scripts.video.montar import comando as cm
        from scripts.video.montar import parado, pecas, regras
        P = _P(self.motions, [{"els": []}])
        P.trab, P.cfg, P.nome, P.arq_curto = Path(self.tmp.name), {}, "parte", "parte.json"
        folga = ({"viol": [], "aviso": [], "sala": [], "curto": [], "recorte": []}, [], 0)
        resto = mock.MagicMock()
        trocas = ((regras, "regra_telas", ([], [])), (regras, "frases_prontas", mock.MagicMock()), (regras, "regra_frases", ([], [], [])), (regras, "regra_folga", folga),
                  (parado, "plano", (segs, None)), (pecas, "plano", (segs, None)), (pecas, "revelacoes", {}),
                  (regras, "regra_ritmo", ([], None, {"trechos": [], "avisos": []})), (regras, "regra_cauda", ([], [], [])), (regras, "regras_da_fala", {"reinicio": [], "ritmo": ([], ""), "frase": [], "troca": [], "fim": ([], "")}))
        with ExitStack() as pilha:
            _calado(pilha)
            for modulo, nome, valor in trocas:
                pilha.enter_context(mock.patch.object(modulo, nome, return_value=valor))
            pilha.enter_context(mock.patch.object(cm, "_modulo", side_effect=lambda nome: regras if nome == "regras" else resto))
            saida = cm._despachar(P, comando, [], False)
        return saida, resto, (P.trab / "regras.md").read_text(encoding="utf-8")

    def _montar(self, segs):
        from scripts.video.montar.base import ErroDeMontagem
        codigo, _, texto = self._tudo(segs, "regras")
        try:
            resto = self._tudo(segs)[1]
            fim = "gravou" if resto.video.call_count == 1 and resto.final.call_count == 1 else "nao gravou"
        except ErroDeMontagem as erro:
            fim = str(erro).split(":")[0]
        return fim, codigo, texto.split("## Regra ")

    def test_mutante_tela_parada_e_mapa_sem_peca_param_a_montagem(self):
        self.assertEqual(self._montar([_seg(0, 0.0, 5.8 * VEL, cob=0)])[:2], ("gravou", 0))
        fim, codigo, regras = self._montar([_seg(0, 0.0, 6.3 * VEL, cob=0)])
        self.assertEqual((fim, codigo), (PAROU, 1))
        self.assertIn("VIOLAÇÃO: cena 1: 6.3 s de imagem parada sem o dono", regras[4])
        self.assertEqual(self._montar([_seg(0, 0.0, 11.6 * VEL)])[:2], ("gravou", 0))
        fim, codigo, regras = self._montar([_seg(0, 0.0, 12.5 * VEL)])
        self.assertEqual((fim, codigo), (PAROU, 1))
        self.assertIn("VIOLAÇÃO: mapa com o dono no canto: 12.5 s sem peça nova", regras[5])

    def test_mutante_ultima_peca_e_motion_em_tela_cheia_param_a_montagem(self):
        curto = [_seg(0, 0.0, 5)]
        self.motions = [_motion(els=[(11.0, None), (20.0 - 1.6 * VEL, None)])]
        self.assertEqual(self._montar(curto)[:2], ("gravou", 0))
        self.motions = [_motion(els=[(11.0, None), (20.0 - 1.4 * VEL, None)])]
        fim, codigo, regras = self._montar(curto)
        self.assertEqual((fim, codigo), (PAROU, 1))
        self.assertIn("VIOLAÇÃO: motion m: a última peça fica 1.40 s em tela", regras[5])
        self.motions = [_motion("cheio")]
        self.assertEqual(self._montar([_seg(0, 0.0, 4, mot=[0]), _seg(0, 4.0, 6)])[:2], ("gravou", 0))
        fim, codigo, regras = self._montar([_seg(0, 0.0, 4.5, mot=[0]), _seg(0, 4.5, 5.5)])
        self.assertEqual((fim, codigo), (PAROU, 1))
        self.assertIn("VIOLAÇÃO: cena 1: o motion em tela cheia toma 45% da cena", regras[5])


@exige_numpy
class LegendaQueSeLe(unittest.TestCase):
    ANTIGA = {"legenda__piso": 0.8, "legenda__piso_maximo": 0.8, "legenda__tamanho_maximo": 99, "legenda__largura_maxima": 2000, "legenda__largura_max": 1100}
    LARGURA = ANTIGA
    FRASE = "With automated checks, automated review, lint rules, CI, CD and human review before you press merge."

    def _blocos(self, palavras):
        from scripts.video.montar import legenda
        pal = [{"w": w, "t": t, "e": t + 0.25, "k": 0, "cena": 1} for w, t in palavras]
        P = SimpleNamespace(pd=_padrao(legenda__destaque="lista", **self.LARGURA), cfg={}, raiz=Path("."), trechos=[{"emenda": "."}], telas={})
        with ExitStack() as pilha:
            _calado(pilha)
            pilha.enter_context(mock.patch.object(legenda, "plano", return_value=([{"t": 0.0, "n": 3000, "tela": "camera"}], 40.0)))
            pilha.enter_context(mock.patch.object(legenda, "palavras_no_corte", return_value=pal))
            return legenda.blocos(P)

    def _seguidas(self, texto):
        return [(w, i * 0.4) for i, w in enumerate(texto.split())]

    def test_mutante_legenda_em_uma_linha_que_cabe_na_largura_livre(self):
        from scripts.video.montar.base import ErroDeMontagem
        from scripts.video.montar.legenda_largura import largura, largura_livre
        pd = _padrao(**self.LARGURA)
        livre = largura_livre(pd)
        blocos = self._blocos(self._seguidas(" ".join([self.FRASE] * 3)))
        self.assertEqual(" ".join(b["puro"] for b in blocos), " ".join([self.FRASE] * 3))
        self.assertGreater(len(blocos), 2)
        for b in blocos:
            self.assertLessEqual(largura(b["puro"], pd.legenda), livre)
            self.assertNotIn("\\N", b["texto"])
            self.assertNotIn(" / ", b["puro"])
        larga = " ".join(["w" * 20] * 6)
        self.assertGreater(largura(larga, pd.legenda), livre)
        self.assertEqual(" ".join(b["puro"] for b in self._blocos(self._devagar(larga))), larga)
        for b in self._blocos(self._devagar(larga)):
            self.assertLessEqual(largura(b["puro"], pd.legenda), livre)
        with self.assertRaisesRegex(ErroDeMontagem, "a palavra “" + "W" * 60 + "” tem [0-9]+ px e nao cabe numa linha de 1100 px"):
            self._blocos(self._seguidas(f"The talk is at {'W' * 60} if you want it."))
        self._quebra_na_pontuacao_e_fora_de_palavra_fraca()
        self._estende_sobre_a_pausa_e_nunca_sobrepoe_o_seguinte()
        self._emenda_o_vao_curto_e_o_ultimo_bloco_acaba_com_o_video()
        self.test_mutante_bloco_que_nao_da_para_ler_para_a_montagem()
        self.test_sem_pausa_o_bloco_de_0_9_s_fica_como_esta()
        self.test_bloco_curto_se_junta_ao_vizinho_quando_cabe_em_uma_linha()

    def _duas_frases(self, vao):
        primeira, segunda = "Everything we shipped went through every check.", "Nothing reached main without a green build."
        ws = primeira.split() + segunda.split()
        ts = [5.0 + 0.1 * i for i in range(len(primeira.split()))]
        ts += [5.0 + vao + 0.1 * i for i in range(len(segunda.split()))]
        return self._blocos(list(zip(ws, ts)))

    def _devagar(self, texto):
        return [(w, i * 1.0) for i, w in enumerate(texto.split())]

    def test_mutante_bloco_que_nao_da_para_ler_para_a_montagem(self):
        from scripts.video.montar.base import ErroDeMontagem
        self.assertEqual([b["puro"] for b in self._duas_frases(1.5)], ["Everything we shipped went through every check.", "Nothing reached main without a green build."])
        with self.assertRaisesRegex(ErroDeMontagem, r"bloco com menos de 0.8 s na tela e sem vizinho com que caiba numa linha so.*\n  “Everything we shipped went through every check.” \(0.7[0-9] s, em 00:04"):
            self._duas_frases(0.8)
        with self.assertRaisesRegex(ErroDeMontagem, r"duracao negativa.*\n  “Everything we shipped went through every check.” \(-"):
            self._duas_frases(-0.6)

    def _de(self, ini, texto, passo=0.3):
        return [(w, ini + i * passo) for i, w in enumerate(texto.split())]

    def _quebra_na_pontuacao_e_fora_de_palavra_fraca(self):
        pontuacao = [("Every change goes through the automated checks first, and then a human reads it before anyone merges anything.",
                      ["Every change goes through the automated checks first,", "and then a human reads it before anyone merges anything."]),
                     ("The automated checks run on every single change, then another agent reviews it, and then you press merge.",
                      ["The automated checks run on every single change,", "then another agent reviews it, and then you press merge."])]
        fracas = [("Every change goes through the automated checks and a review by another agent before you press merge on it.",
                   ["Every change goes through the automated checks", "and a review by another agent before you press merge on it."]),
                  ("The whole point of this is that the agent reads the rules before it touches any file in the repository today.",
                   ["The whole point of this is that the agent reads the rules", "before it touches any file in the repository today."])]
        self.LARGURA = {**self.ANTIGA, "legenda__largura_max": 1400}
        self.addCleanup(self.LARGURA.clear)
        for frase, esperado in pontuacao + fracas:
            self.assertEqual([b["puro"] for b in self._blocos(self._de(0.0, frase))], esperado)
        self.LARGURA = self.ANTIGA

    def _estende_sobre_a_pausa_e_nunca_sobrepoe_o_seguinte(self):
        com_pausa = self._blocos(self._de(5.0, "It works.", 0.2) + self._de(8.0, "Next one now.", 0.3))
        self.assertEqual([b["puro"] for b in com_pausa], ["It works.", "Next one now."])
        self.assertAlmostEqual(com_pausa[0]["fim"] - com_pausa[0]["ini"], 1.1, places=6)
        self.assertLess(com_pausa[0]["fim"], com_pausa[1]["ini"])
        sem_pausa = self._blocos(self._de(5.0, "It works.", 0.2) + self._de(5.9, "Then it ships.", 0.3))
        self.assertEqual([b["puro"] for b in sem_pausa], ["It works.", "Then it ships."])
        duracao = sem_pausa[0]["fim"] - sem_pausa[0]["ini"]
        self.assertGreaterEqual(duracao, 0.8)
        self.assertLess(duracao, 1.1)
        self.assertLessEqual(sem_pausa[0]["fim"], sem_pausa[1]["ini"])

    def _emenda_o_vao_curto_e_o_ultimo_bloco_acaba_com_o_video(self):
        vao_curto = self._blocos(self._de(5.0, "It works.", 0.2) + self._de(6.3, "Then it ships.", 0.3))
        self.assertEqual([b["puro"] for b in vao_curto], ["It works.", "Then it ships."])
        self.assertGreater(vao_curto[1]["ini"] - (vao_curto[0]["ini"] + 1.1), 0.05)
        self.assertEqual(vao_curto[0]["fim"], vao_curto[1]["ini"])
        ultimo = self._blocos(self._de(38.9, "Bye now.", 0.2))
        self.assertGreater(ultimo[0]["ini"] + 1.1, 40.0 / VEL)
        self.assertLessEqual(ultimo[0]["fim"], 40.0 / VEL)
        self.assertGreaterEqual(ultimo[0]["fim"] - ultimo[0]["ini"], 0.8)

    def test_sem_pausa_o_bloco_de_0_9_s_fica_como_esta(self):
        blocos = self._duas_frases(1.0)
        self.assertEqual(len(blocos), 2)
        self.assertGreaterEqual(blocos[0]["fim"] - blocos[0]["ini"], 0.8)
        self.assertLess(blocos[0]["fim"] - blocos[0]["ini"], 1.1)

    def test_bloco_curto_se_junta_ao_vizinho_quando_cabe_em_uma_linha(self):
        blocos = self._blocos([("Don't", 5.0), ("fire.", 5.1), ("Your", 5.0 + 0.2 * VEL), ("engineer.", 5.6 + 0.2 * VEL)])
        self.assertEqual([b["puro"] for b in blocos], ["Don't fire. Your engineer."])
        self.assertGreaterEqual(blocos[0]["fim"] - blocos[0]["ini"], 0.8)


@exige_numpy
class RecorteComVolumeCasadoESemClique(unittest.TestCase):
    SR = 48000

    def _cena(self, recorte="is that the, the", **mais):
        import numpy as np
        sinal = {"voz": 0, "sala": 40, "db_sala": -58.3, "tom": 0.5, **{k: v for k, v in mais.items() if "__" not in k}}
        rng = np.random.default_rng(7)
        sala = rng.normal(0, sinal["sala"], 20 * self.SR)
        sala[10 * self.SR:15 * self.SR] *= sinal.get("calma", 0.7)
        for j in range(60 if sinal.get("boca") else 0):
            sala[int((15 + j * 0.08) * self.SR):][:480] += 3000
        mic = sala.astype(np.int16)
        ruido = rng.normal(0, sinal["voz"], 5 * self.SR)
        if "rajada" in sinal:
            ruido[:round(sinal["rajada"][0] * self.SR)] = 0
            ruido[round(sinal["rajada"][1] * self.SR):] = 0
        fala = 8000 * np.sin(2 * np.pi * 220.5 * np.arange(5 * self.SR) / self.SR) + ruido
        mic[:5 * self.SR] = fala.clip(-32768, 32767).astype(np.int16)
        db = np.full(2000, sinal["db_sala"], dtype=np.float32)
        db[:500] = -15.3
        padrao = _padrao(**{k: v for k, v in mais.items() if "__" in k})
        P = SimpleNamespace(pd=padrao, fontes={"a": SimpleNamespace(db=db, limiar=-40.0, nome="a")}, trechos=[{"recorte": recorte}])
        return P, {"fonte": "a", "f0": 0, "n": 30, "tom": sinal["tom"], "k": 0}, mic

    def _cortar(self, cena, vezes=None):
        from scripts.video.montar import som
        P, peca, mic = cena
        saida, sala = io.StringIO(), som.tom_de_sala
        with ExitStack() as pilha:
            pilha.enter_context(redirect_stdout(saida))
            pilha.enter_context(mock.patch.object(som, "_microfones", return_value={"a": mic}))
            if vezes is not None:
                pilha.enter_context(mock.patch.object(som, "tom_de_sala", side_effect=lambda *a: sala(*a) * vezes))
            if vezes == 0.0:
                pilha.enter_context(mock.patch.object(som, "preencher_buracos"))
            som._cortar_o_microfone(P, [peca])
        return saida.getvalue()

    def _fim_da_fala(self, **mais):
        import numpy as np
        from scripts.video.montar.medida import fim_da_fala
        db = np.full(500, -60.0, dtype=np.float32)
        db[100:300] = -20.0
        return fim_da_fala(db, -40.0, {"fala_fim": 2.7, "fim": 3.0, **mais}, [{"s": 1.0, "e": 2.9}])[0]

    def _emenda(self, cena, estalo=0.0, onde=0, seco=0.0):
        from scripts.video.montar import som
        from scripts.video.montar.emenda import borda_do_tom, conferir_recorte
        P, peca, mic = cena
        x = som._peca_de_voz(P, peca, mic)
        i0, larg = borda_do_tom(P, peca, len(x))
        if estalo:
            x[i0 + onde] += estalo
        if seco:
            x[i0 - larg:], x[i0 - larg - 1] = 1e-4, seco
        conferir_recorte(P, peca, x, mic)

    def _passa(self, cena, **mais):
        self._emenda(cena, **mais)

    def _reprova(self, cena, degrau, aceito, **mais):
        from scripts.video.montar.base import ErroDeMontagem
        with self.assertRaisesRegex(ErroDeMontagem, rf"trecho 1, recorte por dentro: clique na emenda, um degrau de {degrau} entre duas amostras; a sala do original e a fala que some ali aceitam {aceito} "):
            self._emenda(cena, **mais)

    def test_mutante_tom_de_sala_de_silencio_digital_reprova(self):
        import numpy as np
        from scripts.video.montar import som
        from scripts.video.montar.base import ErroDeMontagem
        from scripts.video.montar.emenda import borda_do_tom, conferir_recorte
        from scripts.video.montar.test_recorte_interno import maior_digital
        P, peca, mic = self._cena(db_sala=-120.0)
        mic[5 * self.SR:] = 0
        x = som._peca_de_voz(P, peca, mic)
        tom = x[borda_do_tom(P, peca, len(x))[0]:]
        self.assertGreater(float(10 * np.log10(np.mean(tom ** 2) + 1e-12)), -100.0)
        self.assertLess(maior_digital(x), int(0.1 * self.SR))
        conferir_recorte(P, peca, x, mic)
        P, peca, mic = self._cena()
        x = som._peca_de_voz(P, peca, mic)
        x[borda_do_tom(P, peca, len(x))[0]:] = 0.0
        with self.assertRaisesRegex(ErroDeMontagem, "trecho 1, recorte por dentro: o tom de sala que completa a folga esta em -120.0 dB, silencio digital"):
            conferir_recorte(P, peca, x, mic)

    def _fala_que_varia(self):
        seca = dict(sala=1, db_sala=-90.0, voz=2000)
        self._reprova(self._cena(sala=1, db_sala=-90.0), r"0\.1\d\d\d", r"0\.00\d\d", estalo=0.1, onde=-720)
        for rajada in ((0.0, 0.1), (0.3, 0.4), (0.42, 0.45)):
            self._reprova(self._cena(rajada=rajada, **seca), r"0\.1\d\d\d", r"0\.007\d", estalo=0.1, onde=-720)
            self._reprova(self._cena(rajada=rajada, **seca), r"0\.1999", r"0\.007\d", seco=0.2)
        self._passa(self._cena(rajada=(0.44, 0.48), **seca), estalo=0.1, onde=-720)
        self._passa(self._cena(rajada=(0.44, 0.48), **seca), seco=0.2)
        self._passa(self._cena(rajada=(23277 / self.SR, 23279 / self.SR), **seca), estalo=0.05, onde=-720)
        self._reprova(self._cena(rajada=(0.44, 0.48), **seca), r"0\.5\d\d\d", r"0\.3\d\d\d", estalo=0.5, onde=-720)

    def _sala_do_original(self):
        seca = dict(sala=1, db_sala=-90.0)
        for onde in (-1, 0, 1, 50, 2400):
            self._reprova(self._cena(**seca), r"0\.1000", r"0\.0005", estalo=0.1, onde=onde)
            self._reprova(self._cena(), r"0\.\d\d\d\d", r"0\.006\d", estalo=0.1, onde=onde)
        self._reprova(self._cena(boca=True), r"0\.05\d\d", r"0\.006\d", estalo=0.05, onde=50)
        self._reprova(self._cena(**seca), r"0\.1999", r"0\.007\d", seco=0.2)

    def test_mutante_recorte_com_volume_casado_e_sem_clique(self):
        import numpy as np
        from scripts.video.montar.base import ErroDeMontagem
        from scripts.video.montar.test_pecas import RecortePorDentro
        self.assertEqual((self._fim_da_fala(), self._fim_da_fala(recorte="is that the, the")), (3.0, 2.7))
        with self.assertRaisesRegex(ErroDeMontagem, "trecho 1: o recorte por dentro .* precisa de fala_fim"):
            RecortePorDentro()._parte()._trecho(0, {**RecortePorDentro.BRUTO, "recorte": "is that the, the"}, None)
        self.assertRegex(self._cortar(self._cena()), r"recorte por dentro do trecho 1: tom de sala em -61\.\d dB, a sala em volta em -58\.3 dB; maior degrau na emenda 0\.005\d, aceito 0\.006\d")
        self.assertIn("recorte por dentro", self._cortar(self._cena(), 1.1))
        with self.assertRaisesRegex(ErroDeMontagem, r"trecho 1, recorte por dentro: o tom de sala .* esta em -49\.\d dB e a sala em volta em -58\.3 dB.*o volume nao casa"):
            self._cortar(self._cena(), 4.0)
        with self.assertRaisesRegex(ErroDeMontagem, r"esta em -120\.0 dB, silencio digital \(limite -100 dB\)"):
            self._cortar(self._cena(), 0.0)
        self.assertEqual(self._cortar(self._cena(recorte=None), 4.0), "")

        for transicao, degrau, aceito in ((0.0, r"0\.24\d\d", r"0\.006\d"), (0.0002, r"0\.029\d", r"0\.006\d"), (0.0006, r"0\.010\d", r"0\.006\d"), (0.0008, r"0\.008\d", r"0\.007\d")):
            self._reprova(self._cena(som__tom_de_sala__transicao=transicao), degrau, aceito)
        self._passa(self._cena(som__tom_de_sala__transicao=0.001))
        self._passa(self._cena(sala=1, db_sala=-90.0))
        self._passa(self._cena(db_sala=-90.0, tom=2.0))
        self._reprova(self._cena(sala=1, db_sala=-90.0, som__tom_de_sala__transicao=0.005), r"0\.0010", r"0\.0005")

        voz = self._cena(voz=2000)
        self.assertGreater(float(np.abs(np.diff(voz[2][:5 * self.SR].astype(np.float32) / 32768)).max()), 0.35)
        self._passa(voz)
        self._reprova(self._cena(voz=2000, som__tom_de_sala__transicao=0.0), r"0\.2\d\d\d", r"0\.006\d")

        self._fala_que_varia()
        self._sala_do_original()
        with self.assertRaisesRegex(ErroDeMontagem, "trecho 1, recorte por dentro: nao ha silencio do original perto do recorte"):
            self._emenda(self._cena(som__tom_de_sala__raios=[1.0, 600.0, 1e9]))


if __name__ == "__main__":
    unittest.main()
