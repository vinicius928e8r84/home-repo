import unittest
from unittest import mock

from scripts.video.montar.exige_numpy import exige_numpy
from scripts.video.montar.parte_de_teste import fonte, medidas, nivel, parte, trecho


def _seg(k=0, f0=0, n=66, **mais):
    return {"k": k, "f0": f0, "n": n, "fim": ".", "pre": 0.1, **mais}


def _quem(ate="00:02.20"):
    return f"trecho 1 (cena 1, `camera-a.mp4` 00:01.00 – {ate}, “…”)"


@exige_numpy
class Folga(unittest.TestCase):
    def _regra(self, t=None, seg=None, **med):
        from scripts.video.montar.regras import regra_folga
        segs, outros, fontes = med.pop("segs", None), med.pop("outros", ()), med.pop("fontes", None)
        t0 = trecho(0, **{"fim": 2.2, **(t or {})})
        ts = [t0, *outros]
        ms = [medidas(t0, **{"fim_som": 2.0, "som_antes": 0.0, **med})] + [medidas(o) for o in outros]
        segs = segs or [_seg(**(seg or {}))] + [_seg(i + 1, n=int(round((o["fim"] + 0.2) * 30))) for i, o in enumerate(outros)]
        P = parte(ts, ms, fontes)
        with mock.patch("scripts.video.montar.regras.plano", return_value=(segs, 9.0)):
            achados, linhas, dentro = regra_folga(P)
        return {k: v for k, v in achados.items() if v}, linhas, dentro

    def _linha(self, **kw):
        achados, linhas, _ = self._regra(**kw)
        return achados, linhas[2].split(" | ")

    def test_folga_boa_so_vira_linha_da_tabela(self):
        achados, linhas, dentro = self._regra()
        self.assertEqual((achados, dentro), ({}, 0))
        self.assertEqual(linhas[2], "| 1 | 1 | `-a` | 0.10 s | 00:02.00 | 00:02.20 (+0.20) | 00:02.20 (+0.20) |  |")
        self.assertEqual(len(linhas), 3)

    def test_os_cortes_de_fim_de_frase_sao_contados(self):
        _, _, dentro = self._regra(segs=[_seg(fim="f"), _seg(fim="f!"), _seg(fim="h")])
        self.assertEqual(dentro, 2)

    def test_borda_estendida_quando_a_lista_terminava_antes_da_folga(self):
        achados, linha = self._linha(t={"fim": 2.1})
        self.assertEqual(achados, {"aviso": [f"{_quem(ate='00:02.10')}: a lista terminava 0.10 s depois da última palavra; a borda foi estendida de 00:02.10 para 00:02.20 (folga 0.20 s), na mesma tomada"]})
        self.assertEqual(linha[-1], "borda estendida |")
        self.assertEqual(self._linha(t={"fim": 2.146})[0], {})
        self.assertIn("aviso", self._linha(t={"fim": 2.144})[0])

    def test_emenda_no_meio_da_frase_diz_como_continua(self):
        base = f"{_quem(ate='00:01.80')}: a lista corta no meio da frase (emenda `,`), -0.20 s em relação ao fim da última palavra; "
        cauda = "; não há fim de frase onde pôr a folga"

        def viol(prox):
            achados, linha = self._linha(t={"emenda": ",", "fim": 1.8}, outros=prox)
            self.assertEqual(linha[-1], "**emenda no meio da frase** |")
            return achados["viol"]
        self.assertEqual(viol([trecho(1, inicio=2.5, fim=3.0)]), [base + "a frase continua na mesma gravação 0.70 s depois (a lista tira uma pausa do meio da frase)" + cauda])
        self.assertEqual(viol([trecho(1, inicio=1.8, fim=3.0)])[0], base + "a frase continua na mesma gravação 0.00 s depois (a lista tira uma pausa do meio da frase)" + cauda)
        for inicio in (3.4, 1.0):
            self.assertEqual(viol([trecho(1, inicio=inicio, fim=9.0)]), [base + f"a frase continua com outra tentativa da mesma gravação, em 00:0{inicio:.2f}" + cauda])
        outra = [trecho(1, fonte="b", inicio=2.0, fim=3.0)]
        achados, _ = self._linha(t={"emenda": ",", "fim": 1.8}, outros=outra, fontes={"a": fonte(nivel(30.0)), "b": fonte(nivel(30.0), nome="b")})
        self.assertEqual(achados["viol"], [base + "a frase continua com outra gravação" + cauda])
        self.assertEqual(viol([]), [base + "a frase continua com outra gravação" + cauda])

    def test_fala_colada(self):
        achados, linha = self._linha(colada=True)
        self.assertEqual(achados, {"viol": [f"{_quem()}: ele continua falando sem pausa depois do fim da lista; não há silêncio onde pôr a folga"]})
        self.assertEqual(linha[-1], "**fala colada** |")

    def test_borda_fixa_com_menos_que_o_piso(self):
        achados, linha = self._linha(seg={"n": 63})
        self.assertEqual(achados, {"viol": [f"{_quem()}: só há 0.10 s depois da última palavra (borda fixa)"]})
        self.assertEqual(linha[-1], "**só 0.10 s** |")

    def test_tom_de_sala_quando_o_gravado_nao_alcanca(self):
        achados, linha = self._linha(seg={"tom": 2.05, "gravado": 0.07}, som_depois=2.07)
        self.assertEqual(achados, {"sala": [f"{_quem()}: a gravação só tem 0.07 s de silêncio depois da última palavra (a fala seguinte começa em 00:02.07); "
                                            "ficam 0.05 s da gravação e o resto da folga, até 0.20 s, é tom de sala do próprio original"]})
        self.assertEqual(linha[-1], "tom de sala (gravados 0.05 s) |")
        self.assertEqual(self._linha(seg={"tom": 2.14, "gravado": 0.17})[0], {})
        self.assertIn("sala", self._linha(seg={"tom": 2.14, "gravado": 0.16})[0])

    def test_recorte_por_dentro(self):
        achados, linha = self._linha(t={"recorte": "um resto"}, seg={"tom": 2.05, "gravado": 0.07})
        self.assertEqual(achados, {"recorte": [f"{_quem()}: sai “um resto”, que vinha colado no fim da fala (a fala que fica acaba em 00:02.00); "
                                               "ficam 0.05 s da gravação e o resto da folga, até 0.20 s, é tom de sala do próprio original"]})
        self.assertEqual(linha[-1], "recorte por dentro |")
        self.assertIn("viol", self._linha(t={"recorte": "um resto"}, seg={"n": 63})[0])
        self.assertIn("viol", self._linha(t={"recorte": "um resto", "emenda": ",", "fim": 1.8})[0])
        self.assertIn("recorte", self._linha(t={"recorte": "um resto"}, seg={"n": 65})[0])

    def test_folga_pedida_na_lista_e_quadro_perdido(self):
        achados, _ = self._linha(t={"folga": 0.2}, seg={"fim_ajuste": (0.23, 0.2)})
        self.assertEqual(achados, {"ajuste": [f"{_quem()}: a pausa medida passaria de 0.23 s (alvo 0.20 s); o fim perdeu um quadro e ficou em 0.20 s"],
                                   "dono": [f"{_quem()}: folga de 0.20 s pedida na lista, mantida; pausa medida 0.20 s"]})
        self.assertIn("(alvo 0.15 s)", self._linha(seg={"fim_ajuste": (0.23, 0.2)})[0]["ajuste"][0])
        self.assertNotIn("viol", self._linha(t={"folga": 0.1, "fim": 2.1}, seg={"n": 63})[0])

    def test_comeco_curto_diz_o_motivo(self):
        achados, linha = self._linha(seg={"pre": 0.04}, ini_som=1.0, som_antes=0.99)
        self.assertEqual(achados, {"curto": [f"{_quem()}: 0.04 s antes da primeira palavra, em vez de 0.10 s; a fala anterior vem colada, sem pausa: o corte fica na borda da lista"]})
        self.assertEqual(linha[3], "**0.04 s**")
        achados, _ = self._linha(seg={"pre": 0.04}, ini_som=1.0, som_antes=0.9)
        self.assertEqual(achados["curto"], [f"{_quem()}: 0.04 s antes da primeira palavra, em vez de 0.10 s; a gravação só tem 0.10 s de silêncio ali (o som anterior acaba em 00:00.90)"])
        self.assertEqual(self._linha(seg={"pre": 0.096})[0], {})
        self.assertIn("curto", self._linha(seg={"pre": 0.094})[0])
        achados, linha = self._linha(seg={"pre": None})
        self.assertEqual((achados, linha[3]), ({}, "borda da lista (emenda)"))

    def test_o_texto_do_trecho_vem_pelo_fim(self):
        achados, _ = self._linha(t={"texto": " " + "x" * 5 + "y" * 42 + " "}, colada=True)
        self.assertIn("“…" + "y" * 42 + "”)", achados["viol"][0])

    def test_emenda_entre_tentativas_aparece_na_linha(self):
        outro = [trecho(1, inicio=5.0, fim=6.0)]
        _, linha = self._linha(t={"emenda": ",", "fim": 2.1}, outros=outro)
        self.assertEqual(linha[-1], "borda estendida; emenda entre tentativas, com folga |")
        _, linha = self._linha(t={"emenda": ",", "fim": 2.2}, outros=outro)
        self.assertEqual(linha[-1], "emenda entre tentativas, com folga |")
        _, linha = self._linha(t={"emenda": ",", "fim": 2.2})
        self.assertEqual(linha[-1], " |")


def _achados_folga(**mais):
    return {**{k: [] for k in ("viol", "aviso", "sala", "curto", "recorte", "ajuste", "dono")}, **mais}


@exige_numpy
class TextoDoRelatorio(unittest.TestCase):
    def _P(self, **cfg):
        return parte([trecho(0)], cfg=cfg)

    def test_as_regras_1_a_3_sem_violacao(self):
        from scripts.video.montar.regras import _texto_das_regras
        txt = _texto_das_regras(self._P(), (([], ["L1"]), ([], [], ["L2"]), (_achados_folga(), ["L3"], 4)))
        self.assertEqual(txt[0], "# parte: as regras do dono")
        self.assertEqual(txt[2], "Gerado por `python -m scripts.video montar parte.json regras`. Violações: regra 1, 0; regra 2, 0; regra 3, 0.")
        self.assertEqual(txt.count("Nenhuma violação."), 2)
        self.assertIn("Nenhuma frase gravada ficou fora do corte.", txt)
        self.assertIn("conta como dita com 60% ou mais das palavras", "\n".join(txt))
        self.assertIn("## Regra 3: nunca cortar antes do fim da frase (0.15 s depois da última palavra, 0.10 s antes da primeira)", txt)
        self.assertIn("os 4 cortes de pausa", "\n".join(txt))
        self.assertEqual([x for x in txt if x in ("L1", "L2", "L3")], ["L1", "L2", "L3"])

    def test_cada_achado_tem_o_seu_rotulo(self):
        from scripts.video.montar.regras import _texto_das_regras
        a3 = _achados_folga(viol=["v3"], aviso=["a"], sala=["s"], curto=["c"], recorte=["r"], ajuste=["j"], dono=["d"])
        txt = _texto_das_regras(self._P(titulo="Aula", cobertura_minima=0.5), ((["v1", "w1"], []), (["v2"], ["g"], []), (a3, [], 0)))
        self.assertEqual(txt[0], "# Aula: as regras do dono")
        self.assertIn("regra 1, 2; regra 2, 1; regra 3, 1.", txt[2])
        self.assertIn("com 50% ou mais", "\n".join(txt))
        for linha in ("- VIOLAÇÃO: v1", "- VIOLAÇÃO: w1", "- VIOLAÇÃO (gravada e fora do corte): v2", "- Sem trecho igual e sem gravação igual: g", "- VIOLAÇÃO: v3",
                      "- Recorte por dentro do take: r", "- Folga completada com tom de sala: s", "- Folga ajustada pelo montar: j",
                      "- Folga escolhida pelo dono na lista (intacta): d", "- Começo curto: c", "- Corrigido: a"):
            self.assertIn(linha, txt)
        self.assertNotIn("Nenhuma violação.", txt)

    def test_parado_e_pecas(self):
        from scripts.video.montar.regras import _texto_das_pecas, _texto_do_parado
        P = self._P()
        parado = _texto_do_parado(P, ([], ["T"]))
        self.assertTrue(parado[0].startswith(f"## Regra 4: sem imagem parada e sem o dono por mais de {P.pd.regras.parado_sem_dono:.0f} s"))
        self.assertEqual(parado[4:], ["Nenhuma violação.", "", "T", ""])
        self.assertEqual(_texto_do_parado(P, (["p"], []))[4:], ["- VIOLAÇÃO: p", "", ""])
        self.assertEqual(_texto_das_pecas(([], ["T"]))[4:], ["Nenhuma violação.", "", "T", ""])
        self.assertEqual(_texto_das_pecas((["q"], []))[4:], ["- VIOLAÇÃO: q", "", ""])


@exige_numpy
class RegrasInteiras(unittest.TestCase):
    def test_grava_o_relatorio_resume_e_soma_as_violacoes(self):
        import tempfile
        from pathlib import Path

        from scripts.video.montar import regras as modulo
        n = iter(range(1, 30))

        def itens(q):
            return [f"i{next(n)}" for _ in range(q)]
        v1, v2, a2, v3 = itens(1), itens(2), itens(3), itens(4)
        parado, pecas, acel, ritmo, cauda = itens(5), itens(1), itens(2), itens(3), itens(2)
        a3 = _achados_folga(viol=v3, sala=["s"] * 2, recorte=["r"] * 3, curto=["c"] * 4, aviso=["a"] * 5, ajuste=["j"] * 6, dono=["d"] * 7)
        fala = {"repeticao": ["x", "y"], "pausa": (["z"], [])}
        with tempfile.TemporaryDirectory() as raiz:
            P = parte([trecho(0)], trab=Path(raiz) / "a" / "b")
            trocas = {"regra_telas": (v1, []), "regra_frases": (v2, a2, []), "regra_folga": (a3, [], 0), "regra_parado": (parado, []),
                      "regra_pecas": (pecas, []), "regra_aceleracao": (acel,), "regras_da_fala": fala, "regra_ritmo": (ritmo,), "regra_cauda": (cauda,),
                      "texto_da_aceleracao": ["ACEL"], "texto_do_ritmo": ["RITMO"], "texto_da_cauda": ["CAUDA"], "texto_da_fala": ["FALA"], "total_da_fala": 9}
            with mock.patch.multiple(modulo, **{k: mock.Mock(return_value=v) for k, v in trocas.items()}), \
                    mock.patch.object(modulo.frases_prontas, "guardar") as guardar, mock.patch.object(modulo, "dizer") as dizer:
                total = modulo.regras(P)
                self.assertEqual(modulo.regras(P), total)
            texto = (P.trab / "regras.md").read_text(encoding="utf-8")
        self.assertEqual(total, 1 + 2 + 4 + 5 + 1 + 2 + 3 + 2 + 9)
        guardar.assert_called_with(P, a2)
        self.assertTrue(texto.endswith("\nACEL\nRITMO\nCAUDA\nFALA"))
        self.assertIn("## Regra 1:", texto)
        self.assertEqual(dizer.call_args.args[0],
                         "regras: regra 1 (telas) 1 violacoes; regra 2 (frases) 2 violacoes e 3 frases sem gravacao; "
                         "regra 3 (folga) 4 violacoes, 2 folgas completadas com tom de sala, 3 recortes por dentro, 4 comecos curtos e 5 bordas estendidas, "
                         "6 folgas ajustadas pelo montar e 7 folgas escolhidas pelo dono na lista ; regra 4 (tela parada sem o dono) 5 violacoes; "
                         "regra 5 (ritmo das pecas) 1 violacoes; regra 6 (aceleracao por trecho) 2 violacoes; regra 7 (palavras por minuto) 3 violacoes; "
                         f"regra 8 (ultima palavra inteira) 2 violacoes; regras 9 a 13 (fala final) 9 violacoes (repeticao 2, pausa 1) -> {P.trab / 'regras.md'}")


if __name__ == "__main__":
    unittest.main()
