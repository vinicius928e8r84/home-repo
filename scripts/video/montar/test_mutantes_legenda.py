import contextlib
import io
import unittest
from unittest import mock

from scripts.video.montar.exige_numpy import exige_numpy
from scripts.video.montar.parte_de_teste import parte, trecho


def _w(w, t, e=None, **mais):
    return {"w": w, "t": t, "e": t + 0.3 if e is None else e, "k": 0, "cena": 1, **mais}


def _frase(texto, passo=1.0):
    return [_w(w, i * passo) for i, w in enumerate(texto.split())]


def _larguras(px=10):
    return mock.patch("scripts.video.montar.legenda.largura", side_effect=lambda texto, lg: len(texto) * px)


def _P(*trechos, **lg):
    P = parte(list(trechos) or [trecho(0, velocidade=1.0)], cfg={})
    for nome, valor in lg.items():
        setattr(P.pd.legenda, nome, valor)
    return P


def _textos(grupos):
    return [" ".join(w["w"] for w in g) for g in grupos]


@exige_numpy
class Divisao(unittest.TestCase):
    def _partir(self, texto, cabe, **mais):
        from scripts.video.montar.legenda import partir
        modo, passo, P = mais.get("modo", (1.0, None)), mais.get("passo", 1.0), mais.get("P")
        with _larguras():
            return _textos(partir(_frase(texto, passo), lambda w: cabe * 10, (P or _P()).pd, modo))

    def test_o_tamanho_conta_os_espacos(self):
        from scripts.video.montar.legenda import _tam
        self.assertEqual(_tam(_frase("ab c def")), 8)

    def test_a_multa_premia_pontuacao_e_pune_palavra_fraca_no_fim(self):
        from scripts.video.montar.legenda import _multa
        fracas = {"the"}
        for sinal in ",;:.?!":
            self.assertEqual(_multa({"w": "ok" + sinal}, 2.0, fracas), -300.0)
        self.assertEqual(_multa({"w": "The"}, 0.5, fracas), 110.0)
        self.assertEqual(_multa({"w": "o.k"}, 1.0, fracas), 0.0)

    def test_frase_que_cabe_nao_e_partida(self):
        self.assertEqual(self._partir("aaa bbb", 7), ["aaa bbb"])
        self.assertEqual(self._partir("aaa bbb", 6), ["aaa", "bbb"])

    def test_divide_no_menor_numero_de_linhas_de_tamanhos_parecidos(self):
        self.assertEqual(self._partir("aaaa bbbb cccc dddd", 10), ["aaaa bbbb", "cccc dddd"])
        self.assertEqual(self._partir("aa bb cc dd ee ff", 9), ["aa bb cc", "dd ee ff"])

    def test_prefere_quebrar_na_pontuacao_e_nao_depois_de_palavra_fraca(self):
        self.assertEqual(self._partir("alfa beta, gama delta epsi", 18), ["alfa beta,", "gama delta epsi"])
        self.assertEqual(self._partir("mesa velha the porta azul", 16), ["mesa velha", "the porta azul"])

    def test_o_peso_zero_ignora_pontuacao_e_palavra_fraca(self):
        self.assertEqual(self._partir("abcdef the abcdefgh", 12), ["abcdef", "the abcdefgh"])
        self.assertEqual(self._partir("abcdef the abcdefgh", 12, modo=(0.0, None)), ["abcdef the", "abcdefgh"])

    def test_a_ultima_linha_nao_leva_multa(self):
        self.assertEqual(self._partir("abcdef abcdef the", 13), ["abcdef", "abcdef the"])

    def test_palavra_mais_larga_que_a_linha_para_dizendo_qual(self):
        from scripts.video.montar.base import ErroDeMontagem
        with self.assertRaisesRegex(ErroDeMontagem, "a palavra “enorme” tem 60 px e nao cabe numa linha de 50 px"):
            self._partir("um enorme x", 5)

    def test_linha_curta_demais_na_tela_custa_caro(self):
        P = _P(minimo=1.1, resto=0.45)
        self.assertEqual(self._partir("aa bb cc dd", 8, passo=0.5, P=P), ["aa bb", "cc dd"])
        ws = [_w("aa", 0.0), _w("bb", 0.1), _w("cc", 0.2), _w("dd", 2.4, 4.0)]
        from scripts.video.montar.legenda import partir
        with _larguras():
            self.assertEqual(_textos(partir(ws, lambda w: 80, P.pd, (1.0, P))), ["aa bb cc", "dd"])
            self.assertEqual(_textos(partir(ws, lambda w: 80, P.pd, (1.0, None))), ["aa bb", "cc dd"])

    def test_o_fim_da_ultima_linha_conta_o_resto_na_velocidade_do_trecho(self):
        from scripts.video.montar.legenda import Divisor
        P = _P(minimo=1.1, resto=0.45)
        d = Divisor([_w("a", 0.0, 0.3)], None, P.pd, (1.0, P))
        self.assertTrue(d._curto_demais(0, 1))
        P.pd.legenda.resto = 0.81
        self.assertFalse(d._curto_demais(0, 1))


@exige_numpy
class Falas(unittest.TestCase):
    def _falas(self, pal, *trechos):
        from scripts.video.montar.legenda import _falas
        return _textos(_falas(_P(*trechos), pal))

    def test_quebra_em_fim_de_frase_e_em_pausa_maior_que_o_vao(self):
        self.assertEqual(self._falas([_w("um.", 0.0), _w("dois", 0.4), _w("tres", 1.0)]), ["um.", "dois tres"])
        self.assertEqual(self._falas([_w("um", 0.0, 0.3), _w("dois", 1.0, 1.2), _w("tres", 1.91)]), ["um dois", "tres"])
        self.assertEqual(self._falas([]), [])

    def test_o_vao_cresce_com_a_velocidade(self):
        rapido = trecho(0, velocidade=1.3)
        self.assertEqual(self._falas([_w("um", 0.0, 0.3), _w("dois", 1.2)], rapido), ["um dois"])

    def test_trecho_novo_so_continua_com_virgula_na_mesma_cena(self):
        pal = [_w("um", 0.0), _w("dois", 0.4, k=1)]
        junta = [trecho(0, emenda=",", velocidade=1.0), trecho(1, velocidade=1.0)]
        self.assertEqual(self._falas(pal, *junta), ["um dois"])
        self.assertEqual(self._falas(pal, trecho(0, velocidade=1.0), trecho(1, velocidade=1.0)), ["um", "dois"])
        self.assertEqual(self._falas(pal, junta[0], trecho(1, cena=2, velocidade=1.0)), ["um", "dois"])


@exige_numpy
class Canto(unittest.TestCase):
    def _cantar(self, b, destaques=()):
        from scripts.video.montar.legenda import cantar
        P = _P()
        P.cfg["destaques"] = list(destaques)
        return cantar(P, b), P.pd.legenda

    def test_cada_palavra_dura_ate_a_proxima_e_a_primeira_leva_a_antecipacao(self):
        texto, _ = self._cantar([_w("um", 1.0), _w("dois", 1.5), _w("tres", 2.0, 2.4)])
        self.assertEqual(texto, "{\\k53}um {\\k50}dois {\\k40}tres")

    def test_a_ultima_dura_pelo_menos_5_centesimos_e_nenhuma_fica_sem_tempo(self):
        texto, _ = self._cantar([_w("um", 1.0), _w("dois", 1.0, 1.0)])
        self.assertEqual(texto, "{\\k4}um {\\k5}dois")

    def test_o_destaque_da_lista_ganha_a_cor_forte_e_volta(self):
        texto, lg = self._cantar([_w("Custo,", 1.0), _w("zero", 1.5, 1.8)], destaques=["custo"])
        self.assertEqual(texto, "{\\k53}{\\1c" + lg.cor_forte + "&}Custo,{\\1c" + lg.cor_cantada + "&} {\\k30}zero")


@exige_numpy
class Blocos(unittest.TestCase):
    SEGS = [{"t": 0.0, "n": 60, "tela": "camera"}, {"t": 2.0, "n": 60, "tela": "mapa"}]

    def test_a_tela_do_instante(self):
        from scripts.video.montar.legenda import _tela
        self.assertEqual([_tela(self.SEGS, t, 30) for t in (0.0, 1.99, 2.0, 3.9, 99.0)], ["camera", "camera", "mapa", "mapa", "mapa"])
        self.assertEqual(_tela([self.SEGS[1], self.SEGS[0]], 99.0, 30), "camera")

    def test_o_limite_usa_o_x_da_legenda_da_tela(self):
        from scripts.video.montar.legenda import _limite
        P = _P()
        P.telas = {"camera": {}, "mapa": {"legenda_x": 500}}
        with mock.patch("scripts.video.montar.legenda.largura_livre", side_effect=lambda pd, x: x or 560):
            de = _limite(P, self.SEGS)
            self.assertEqual((de({"t": 1.0}), de({"t": 2.5})), (560, 500))

    def test_o_bloco_entra_antes_e_fica_o_resto(self):
        from scripts.video.montar.legenda import _bloco
        P = _P()
        ws = [_w("um", 2.5), {**_w("dois", 3.0, 3.5), "forte": True}]
        with mock.patch("scripts.video.montar.legenda.marcas", return_value="M"):
            b = _bloco(P, ws, self.SEGS)
        self.assertAlmostEqual(b["ini"], 2.47)
        self.assertAlmostEqual(b["fim"], 3.95)
        self.assertEqual((b["tela"], b["puro"], b["fortes"], b["marcas"]), ("mapa", "um dois", 1, "M"))

    def _fins(self, *blocos, total=20.0):
        from scripts.video.montar.legenda import _acertar_fins
        out = [{"ini": a, "fim": b} for a, b in blocos]
        _acertar_fins(out, total, _P(minimo=1.1, emenda_ate=0.3).pd.legenda)
        return [round(b["fim"], 3) for b in out]

    def test_cada_bloco_fica_o_minimo_sem_invadir_o_proximo_nem_o_fim(self):
        self.assertEqual(self._fins((0.0, 0.5), (5.0, 7.0)), [1.1, 7.0])
        self.assertEqual(self._fins((0.0, 0.5), (0.8, 2.5)), [0.8, 2.5])
        self.assertEqual(self._fins((19.5, 19.8)), [20.0])
        self.assertEqual(self._fins((0.0, 1.75), (2.0, 4.0)), [2.0, 4.0])
        self.assertEqual(self._fins((0.0, 1.65), (2.0, 4.0)), [1.65, 4.0])

    def test_duracao_negativa_para_e_zero_passa(self):
        from scripts.video.montar.base import ErroDeMontagem
        from scripts.video.montar.legenda import _fora_de_ordem
        _fora_de_ordem([{"ini": 1.0, "fim": 1.0, "puro": "a"}])
        with self.assertRaisesRegex(ErroDeMontagem, "“b” \\(-0.50 s, em 00:02.00\\)"):
            _fora_de_ordem([{"ini": 2.0, "fim": 1.5, "puro": "b"}])

    def _par(self, i, limite, cenas=(1, 1, 1)):
        from scripts.video.montar.legenda import _par_que_cabe
        P = _P(*[trecho(k, cena=c) for k, c in enumerate(cenas)])
        grupos = [[_w("aa", 0.0, k=0)], [_w("bb", 1.0, k=1)], [_w("cccccc", 2.0, k=2)]]
        with _larguras():
            return _par_que_cabe(P, grupos, i, lambda w: limite)

    def test_junta_com_o_seguinte_antes_do_anterior(self):
        self.assertEqual(self._par(1, 100), 1)
        self.assertEqual(self._par(2, 100), 1)
        self.assertEqual(self._par(0, 100), 0)
        self.assertEqual(self._par(1, 70), 0)
        self.assertEqual(self._par(1, 90), 1)
        self.assertIsNone(self._par(1, 40))
        self.assertEqual(self._par(1, 100, cenas=(1, 1, 2)), 0)
        self.assertIsNone(self._par(1, 100, cenas=(1, 2, 3)))

    def _sem(self, grupos, piso=0.4, total=20.0, limite=999):
        from scripts.video.montar.legenda import _sem_curtos
        P = _P(trecho(0, velocidade=1.0), piso=piso, resto=0.45, minimo=0.0, emenda_ate=0.0, entra_antes=0.0)
        segs = [{"t": 0.0, "n": 600, "tela": "camera"}]
        with _larguras(), mock.patch("scripts.video.montar.legenda.marcas", return_value=[]):
            return [b["puro"] for b in _sem_curtos(P, grupos, (segs, lambda w: limite, total))]

    def test_bloco_abaixo_do_piso_junta_com_o_vizinho(self):
        self.assertEqual(self._sem([[_w("a", 1.0)], [_w("b", 1.2)], [_w("c", 5.0)]]), ["a b", "c"])
        self.assertEqual(self._sem([[_w("a", 1.0)], [_w("b", 1.4)]]), ["a", "b"])

    def test_bloco_curto_sem_vizinho_que_caiba_para_a_montagem(self):
        from scripts.video.montar.base import ErroDeMontagem
        grupos = [[_w("a", 1.0)], [_w("b", 1.2)], [_w("c", 1.3)]]
        with self.assertRaisesRegex(ErroDeMontagem, "(?s)menos de 0.4 s.*“a” \\(0.20 s, em 00:01.00\\)\n  “b” \\(0.10 s"):
            self._sem(grupos, limite=10)

    def _blocos(self, destaque, fortes):
        from scripts.video.montar import legenda
        P = _P()
        P.pd.legenda.destaque = destaque
        pal = [_w("um", 0.0), _w("dois", 0.4)]
        with _larguras(), mock.patch.object(legenda, "plano", return_value=([{"t": 0.0, "n": 600, "tela": "camera"}], 20.0)), \
                mock.patch.object(legenda, "palavras_no_corte", return_value=pal), mock.patch.object(legenda, "marcas", return_value=[]), \
                mock.patch.object(legenda, "largura_livre", return_value=999), mock.patch.object(legenda, "conferir_estilo"), \
                mock.patch.object(legenda.chave_do_mapa, "marcar", return_value=4), mock.patch.object(legenda, "marcar_fortes", return_value=fortes), \
                contextlib.redirect_stdout(io.StringIO()) as saida:
            return [b["puro"] for b in legenda.blocos(P)], saida.getvalue()

    def test_blocos_dizem_os_rotulos_e_as_frases_nao_achadas(self):
        self.assertEqual(self._blocos("rotulos", (3, 1)), (["um dois"], "legenda: 4 palavras-chave dos rotulos do mapa (a primeira vez de cada uma na cena)\n"
                                                                        "prosodia: 2 de 3 frases do mapa nao foram achadas no corte (sem destaque de palavra forte nelas)\n"))
        self.assertEqual(self._blocos("lista", (3, 3))[1], "")
        self.assertEqual(self._blocos("lista", None)[1], "")


if __name__ == "__main__":
    unittest.main()
