import unittest
from unittest import mock

from scripts.video.montar.exige_numpy import exige_numpy
from scripts.video.montar.parte_de_teste import fonte, medidas, nivel, palavra, parte, trecho


def _w(texto, t, **mais):
    return {"w": texto, "n": texto.lower().strip(".,?!"), "s": t, "e": t + 0.3, "t": t, "k": 0, "peca": 0, **mais}


def _seg(k=0, f0=0, n=60, t=0.0, **mais):
    return {"k": k, "f0": f0, "n": n, "t": t, "fonte": "a", "cena": 1, "tela": "camera", **mais}


def _sem_velocidade():
    return mock.patch("scripts.video.montar.fala_final.saida", side_effect=lambda P, t: t)


@exige_numpy
class Fluxo(unittest.TestCase):
    def test_o_tocado_para_no_tom_de_sala(self):
        from scripts.video.montar.fala_final import _tocado
        self.assertEqual(_tocado(_seg(f0=30, n=60), 30), (1.0, 3.0))
        self.assertEqual(_tocado(_seg(f0=30, n=60, tom=2.5), 30), (1.0, 2.5))
        self.assertEqual(_tocado(_seg(f0=30, n=60, tom=9.0), 30), (1.0, 3.0))

    def test_a_pontuacao_vem_da_palavra_escrita_no_mesmo_lugar(self):
        from scripts.video.montar.fala_final import _com_pontuacao
        escritas = [palavra("Fim.", 1.0, 1.3), palavra("fim?", 5.0, 5.3)]
        self.assertEqual(_com_pontuacao(escritas, palavra("fim", 1.19, 1.4)), "Fim.")
        self.assertEqual(_com_pontuacao(escritas, palavra("fim", 5.0, 5.4)), "fim?")
        self.assertEqual(_com_pontuacao(escritas, palavra("fim", 1.21, 1.4)), "fim")
        self.assertEqual(_com_pontuacao(escritas, palavra("outra", 1.0, 1.4)), "outra")

    def test_a_voz_pede_20_ms_acima_da_referencia(self):
        from scripts.video.montar.fala_final import _com_voz
        f = fonte(nivel(1.0, (0.50, 0.52)))
        self.assertTrue(_com_voz(f, -20.0, 0.0, 1.0))
        self.assertFalse(_com_voz(f, -19.0, 0.0, 1.0))
        self.assertFalse(_com_voz(f, -20.0, 0.51, 1.0))

    def _fluxo(self, palavras, segs, falas=((0.0, 3.0),)):
        from scripts.video.montar.fala_final import fluxo
        P = parte([trecho(0, inicio=0.0, fim=3.0), trecho(1)], fontes={"a": fonte(nivel(6.0, *falas), palavras)})
        return fluxo(P, segs)

    def test_so_entra_a_palavra_com_metade_ou_mais_dentro_da_peca(self):
        ws = [palavra("antes", 0.6, 1.2), palavra("meio", 0.9, 1.1), palavra("dentro.", 1.2, 1.5), palavra("sai", 2.9, 3.11), palavra("zero", 2.0, 2.0)]
        saida_ = self._fluxo(ws, [_seg(f0=30, n=60, t=5.0)], falas=((0.0, 3.5),))
        self.assertEqual([w["w"] for w in saida_], ["meio", "dentro."])
        self.assertEqual([w["t"] for w in saida_], [5.0, 5.2])
        self.assertEqual({k: saida_[1][k] for k in ("n", "s", "e", "peca", "k")}, {"n": "dentro", "s": 1.2, "e": 1.5, "peca": 0, "k": 0})

    def test_palavra_sem_voz_no_microfone_nao_conta(self):
        ws = [palavra("um", 0.5, 0.9), palavra("fantasma", 1.5, 1.9)]
        saida_ = self._fluxo(ws, [_seg(n=90)], falas=((0.5, 0.9),))
        self.assertEqual([w["w"] for w in saida_], ["um"])
        saida_ = self._fluxo([palavra("corta", 0.5, 1.5)], [_seg(f0=30, n=60)], falas=((0.5, 1.0),))
        self.assertEqual(saida_, [])


@exige_numpy
class Repeticao(unittest.TestCase):
    def _achados(self, *ws):
        from scripts.video.montar.fala_final import reinicios
        with _sem_velocidade():
            return reinicios(None, list(ws))

    def test_tres_palavras_repetidas_viram_um_so_achado(self):
        ws = [_w(x, i * 0.5) for i, x in enumerate("eu vou la eu vou la".split())]
        self.assertEqual(self._achados(*ws), ["00:00.00: “eu vou la” dito duas vezes seguidas (trecho 1 e 1); corte o primeiro ou troque a tomada"])

    def test_a_segunda_vez_aponta_o_trecho_dela_e_os_achados_saem_em_ordem(self):
        ws = [_w("sim", 0.0), _w("sim", 1.0, k=1, peca=1), _w("nos", 2.0), _w("vamos", 2.5), _w("nos", 3.0), _w("vamos", 3.5)]
        achados = self._achados(*ws)
        self.assertEqual([a[:8] for a in achados], ["00:00.00", "00:02.00"])
        self.assertIn("“sim” dito duas vezes seguidas (trecho 1 e 2)", achados[0])

    def test_uma_palavra_so_repete_de_verdade_quando_troca_de_peca(self):
        self.assertEqual(self._achados(_w("muito", 0.0), _w("muito", 0.5)), [])
        self.assertEqual(len(self._achados(_w("muito", 0.0), _w("muito", 0.5, peca=1))), 1)

    def test_fim_de_frase_sobreposicao_e_palavra_sem_letra_nao_contam(self):
        self.assertEqual(self._achados(_w("vamos.", 0.0), _w("vamos", 0.5, peca=1)), [])
        self.assertEqual(self._achados(_w("a", 0.0), _w("b", 0.4), _w("a", 0.55, e=0.9), _w("b", 1.0)), [])
        self.assertEqual(len(self._achados(_w("a", 0.0), _w("b", 0.4), _w("a", 0.65, e=0.9), _w("b", 1.0))), 1)
        vazio = {"n": "", "w": "-"}
        self.assertEqual(self._achados(_w("-", 0.0, **vazio), _w("-", 0.5, peca=1, **vazio)), [])

    def test_reinicio_pede_prefixo_de_3_e_sobra_de_2(self):
        def um(x, y, **mais):
            return self._achados(_w(x, 0.0), _w(y, 0.5, **mais))
        self.assertEqual(um("com", "comum"), ["00:00.00: reinício “com” → “comum” (trecho 1); a palavra recomeça sem pausa, troque a tomada"])
        self.assertEqual(um("co", "comum"), [])
        self.assertEqual(um("com", "coma"), [])
        self.assertEqual(um("com", "sacola"), [])
        self.assertEqual(len(um("com", "comum", s=0.1)), 0)


@exige_numpy
class Ritmo(unittest.TestCase):
    def _ritmo(self, *trechos_ppm, n=6):
        from scripts.video.montar.fala_final import ritmo
        pal = []
        for k, ppm in enumerate(trechos_ppm):
            passo = 0.0 if ppm is None else 60.0 * n / ppm / n
            pal += [{"w": "x", "t": 100.0 * k + j * passo, "e": 100.0 * k + (j + 1) * passo, "k": k} for j in range(n)]
        P = parte([trecho(i) for i in range(len(trechos_ppm))])
        with mock.patch("scripts.video.montar.fala_final.palavras_em", return_value=pal), _sem_velocidade():
            return ritmo(P, [])

    def test_so_entra_trecho_com_6_palavras_ou_mais(self):
        self.assertEqual(self._ritmo(180.0, n=5), ([], "sem trechos com palavras bastantes"))
        self.assertEqual(self._ritmo(180.0, n=6), ([], "1 trechos, mediana 180 palavras por minuto ouvidas"))

    def test_sem_velocidade_no_trecho_vale_a_base(self):
        from scripts.video.montar.fala_final import ritmo
        t = trecho(0)
        del t["velocidade"]
        pal = [{"w": "x", "t": 0.0, "e": 2.0, "k": 0}] * 6 + [{"w": "x", "t": 5.0, "e": 17.0, "k": 1}] * 6 + [{"w": "x", "t": 30.0, "e": 32.0, "k": 2}] * 6
        P = parte([t, trecho(1), trecho(2)])
        P.pd.ritmo.velocidade = 1.11
        with mock.patch("scripts.video.montar.fala_final.palavras_em", return_value=pal), _sem_velocidade():
            achados, medido = ritmo(P, [])
        self.assertEqual(medido, "3 trechos, mediana 180 palavras por minuto ouvidas")
        self.assertEqual([a[:8] for a in achados], ["trecho 2"])
        with mock.patch("scripts.video.montar.fala_final.palavras_em", return_value=[{**w, "k": 0} for w in pal[6:12]] + [{**w, "k": 1} for w in pal[:6]] + pal[12:]), _sem_velocidade():
            achados, _ = ritmo(P, [])
        self.assertIn("com 1.11 vez", achados[0])

    def test_o_limite_exato_passa_e_o_texto_completo(self):
        from scripts.video.montar.fala_final import ritmo
        pal = []
        for k, dur in enumerate((2.0, 2.0, 4.0)):
            pal += [{"w": "x", "t": 10.0 * k, "e": 10.0 * k + dur, "k": k}] * 6
        P = parte([trecho(i, velocidade=1.2) for i in range(3)])
        for minimo, esperado in ((0.5, 0), (0.51, 1)):
            P.pd.regras.ppm_minimo = minimo
            with mock.patch("scripts.video.montar.fala_final.palavras_em", return_value=pal), _sem_velocidade():
                achados, _ = ritmo(P, [])
            self.assertEqual(len(achados), esperado)
        self.assertEqual(achados[0], "trecho 3 (cena 1): 90 palavras por minuto ouvidas, 0.50 da mediana (180), lento demais com 1.20 vez; a aceleração que o levaria à mediana é 2.40 vez (teto 1.30)")
        P.pd.regras.ppm_minimo, P.pd.regras.ppm_maximo = 0.1, 1.0
        with mock.patch("scripts.video.montar.fala_final.palavras_em", return_value=pal), _sem_velocidade():
            self.assertEqual(ritmo(P, [])[0], [])


@exige_numpy
class Silencios(unittest.TestCase):
    def _achados(self, falas, segs=None, ws=(), ancoras=(), **regras):
        from scripts.video.montar.fala_final import silencios
        P = parte([trecho(0), trecho(1)], fontes={"a": fonte(nivel(30.0, *falas))})
        for nome, valor in regras.items():
            setattr(P.pd.regras, nome, valor)
        marcas = [(1, "âncora", a) for a in ancoras]
        with mock.patch("scripts.video.montar.fala_final.marcas_do_roteiro", return_value=marcas), _sem_velocidade():
            return silencios(P, segs or [_seg(n=150)], list(ws))

    def test_o_silencio_no_meio_da_frase_diz_onde_e_quanto(self):
        self.assertEqual(self._achados([(0.0, 1.0), (2.5, 5.0)]), (["00:01.00: 1.50 s de silêncio (o limite é 1.00 s) entre os trechos 1 e 1"], []))
        self.assertEqual(self._achados([(0.0, 1.0), (2.0, 5.0)]), ([], []))

    def test_o_silencio_que_vai_ate_o_fim_do_video_nao_conta(self):
        self.assertEqual(self._achados([(0.0, 1.0)]), ([], []))

    def test_o_silencio_no_comeco_conta_e_atravessa_pecas(self):
        segs = [_seg(n=30), _seg(k=1, f0=30, n=60, t=1.0)]
        self.assertEqual(self._achados([(1.5, 3.0)], segs), (["00:00.00: 1.50 s de silêncio (o limite é 1.00 s) entre os trechos 1 e 2"], []))

    def test_troca_de_cena_ou_de_tela_tem_limite_proprio(self):
        for muda in ({"cena": 2}, {"tela": "mapa"}):
            segs = [_seg(n=60), _seg(k=1, f0=60, n=90, t=2.0, **muda)]
            self.assertEqual(self._achados([(0.0, 1.5), (2.4, 5.0)], segs),
                             ([], ["00:01.50: 0.90 s de silêncio (o limite é 0.80 s) entre os trechos 1 e 2 com troca de cena ou de tela"]))

    def test_o_silencio_que_acaba_na_emenda_nao_e_troca(self):
        segs = [_seg(n=60), _seg(k=1, f0=60, n=90, t=2.0, cena=2)]
        self.assertEqual(self._achados([(0.0, 0.5), (2.0, 5.0)], segs)[1], [])
        self.assertEqual(len(self._achados([(0.0, 0.5), (2.0, 5.0)], segs)[0]), 1)

    def test_o_tom_de_sala_tambem_e_silencio(self):
        segs = [_seg(n=90, tom=1.0), _seg(f0=90, n=60, t=3.0)]
        self.assertEqual(len(self._achados([(0.0, 3.0), (3.0, 5.0)], segs)[0]), 1)

    def test_a_pausa_depois_de_ancora_dita_no_fim_da_frase_nao_conta(self):
        falas = [(0.0, 1.0), (2.5, 5.0)]
        ws = [_w("Grande.", 0.5), _w("depois", 2.5)]
        self.assertEqual(self._achados(falas, ws=ws, ancoras=["isso é Grande"]), ([], []))
        self.assertEqual(len(self._achados(falas, ws=[_w("Grande", 0.5)], ancoras=["grande"])[0]), 1)
        self.assertEqual(len(self._achados(falas, ws=ws, ancoras=["outra"])[0]), 1)
        self.assertEqual(len(self._achados(falas, ws=[_w("Grande.", 2.5)], ancoras=["grande"])[0]), 1)

    def test_ancora_vazia_e_ignorada(self):
        from scripts.video.montar.fala_final import _ancoras
        with mock.patch("scripts.video.montar.fala_final.marcas_do_roteiro", return_value=[(1, "piada", "—"), (1, "âncora", "um Dois!")]):
            self.assertEqual(_ancoras(None), {"dois"})


@exige_numpy
class FimDoVideo(unittest.TestCase):
    def _fim(self, n, fim_som=2.0, f0=30):
        from scripts.video.montar.fala_final import fim_do_video
        ts = [trecho(0), trecho(1)]
        P = parte(ts, [medidas(ts[0]), medidas(ts[1], fim_som=fim_som)])
        with _sem_velocidade():
            return fim_do_video(P, [_seg(), _seg(k=1, f0=f0, n=n, t=10.0)])

    def test_a_sobra_e_medida_na_ultima_peca(self):
        self.assertEqual(self._fim(45), ([], "0.50 s depois da última palavra"))
        self.assertEqual(self._fim(46)[0], [])
        achado, medido = self._fim(48)
        self.assertEqual(medido, "0.60 s depois da última palavra")
        self.assertEqual(achado, ["depois da última palavra (acaba em 00:11.00) o vídeo segue 0.60 s; o limite é 0.55 s (`ritmo.fim_do_video`): o resto é boca parada ou respiração"])

    def test_fala_que_acabou_antes_da_peca_conta_a_peca_toda(self):
        self.assertEqual(self._fim(15, fim_som=0.5)[1], "0.50 s depois da última palavra")


@exige_numpy
class RegrasDaFala(unittest.TestCase):
    def test_junta_as_cinco_regras(self):
        from scripts.video.montar import fala_final
        with mock.patch.multiple(fala_final, plano=mock.Mock(return_value=(["s"], 1.0)), fluxo=mock.Mock(return_value=["w"]), silencios=mock.Mock(return_value=(["f"], ["t"])),
                                 reinicios=mock.Mock(return_value=["r"]), ritmo=mock.Mock(return_value=(["p"], "m")), fim_do_video=mock.Mock(return_value=([], "x"))):
            self.assertEqual(fala_final.regras_da_fala("P"), {"reinicio": ["r"], "ritmo": (["p"], "m"), "frase": ["f"], "troca": ["t"], "fim": ([], "x")})
            fala_final.silencios.assert_called_once_with("P", ["s"], ["w"])

    def test_cada_regra_tem_titulo_e_lista_na_ordem(self):
        from scripts.video.montar.fala_final import texto_da_fala, total_da_fala
        achados = {"reinicio": [], "ritmo": (["a", "b"], "x"), "frase": ["c"], "troca": [], "fim": (["d"], "y")}
        txt = texto_da_fala(achados)
        self.assertEqual([x.split(":")[0] for x in txt if x.startswith("## ")], [f"## Regra {n}" for n in range(9, 14)])
        self.assertEqual([x for x in txt if x.startswith(("- ", "Nenhuma", "Medido"))],
                         ["Nenhuma violação.", "- VIOLAÇÃO: a", "- VIOLAÇÃO: b", "Medido: x.", "- VIOLAÇÃO: c", "Nenhuma violação.", "- VIOLAÇÃO: d", "Medido: y."])
        self.assertEqual(total_da_fala(achados), 4)


if __name__ == "__main__":
    unittest.main()
