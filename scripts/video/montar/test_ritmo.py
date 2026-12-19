import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from statistics import median
from types import SimpleNamespace

from scripts.video.montar.exige_numpy import exige_numpy


def _pd():
    from scripts.video.montar import padrao
    return padrao.carregar()


def _fala(ppm, palavras=100, t0=0.0):
    dur = 60.0 / ppm
    return [{"w": f"w{i}", "s": t0 + i * dur, "e": t0 + (i + 1) * dur} for i in range(palavras)]


def _P(*trechos, pasta="."):
    falas = [f for _, f, *_ in trechos]
    cenas = [c[0] if c else 1 for _, _, *c in trechos]
    return SimpleNamespace(pd=_pd(), trab=Path(pasta), palavras_do=lambda t: falas[t["i"]],
                           trechos=[{"i": i, "cena": cenas[i], "inicio": float(i), "velocidade": v} for i, (v, *_) in enumerate(trechos)])


def _ppm_finais(P, vels):
    from scripts.video.montar.ritmo import _por_trecho
    return _por_trecho(P, vels)


@exige_numpy
class RitmoDoPlano(unittest.TestCase):
    def test_mutante_a_conta_usa_a_velocidade_de_cada_trecho(self):
        from scripts.video.montar.ritmo import palavras_por_minuto, regra_ritmo
        lento, rapido = _P((0.95, _fala(167))), _P((1.2, _fala(167)))
        self.assertEqual((palavras_por_minuto(lento), palavras_por_minuto(rapido)), (159, 200))
        self.assertEqual(len(regra_ritmo(lento)[0]), 1)
        self.assertIn("abaixo de 1.00", regra_ritmo(lento)[0][0])
        self.assertIn("200 palavras por minuto", regra_ritmo(rapido)[0][0])

    def test_o_teto_e_185_por_trecho_e_185_passa(self):
        from scripts.video.montar.ritmo import regra_ritmo
        self.assertEqual(regra_ritmo(_P((1.0, _fala(185))))[0], [])
        self.assertEqual(len(regra_ritmo(_P((1.01, _fala(186))))[0]), 1)

    def test_mutante_a_1_00_acima_de_185_e_aviso_e_nao_violacao(self):
        from scripts.video.montar.ritmo import regra_ritmo
        viol, _, plano = regra_ritmo(_P((1.0, _fala(190))))
        self.assertEqual(viol, [])
        self.assertEqual(len(plano["avisos"]), 1)
        self.assertIn("190 palavras por minuto", plano["avisos"][0])
        viol, _, plano = regra_ritmo(_P((1.01, _fala(190))))
        self.assertEqual((len(viol), plano["avisos"]), (1, []))

    def test_mutante_a_base_1_09_numa_fala_que_cabe_nao_reprova(self):
        from scripts.video.montar.ritmo import regra_ritmo
        self.assertEqual(regra_ritmo(_P((1.09, _fala(160)), (1.09, _fala(150))))[0], [])

    def test_mutante_um_trecho_rapido_reprova_mesmo_com_a_media_baixa(self):
        from scripts.video.montar.ritmo import regra_ritmo
        P = _P((1.09, _fala(120), 1), (1.09, _fala(120), 1), (1.09, _fala(120), 1), (1.09, _fala(190), 2))
        viol = regra_ritmo(P)[0]
        self.assertEqual(len(viol), 1)
        self.assertIn("trecho 4 (cena 2)", viol[0])

    def test_mutante_pausa_longa_nao_conta_como_fala(self):
        from scripts.video.montar.ritmo import palavras_por_minuto
        com_pausa = _fala(200, 10) + _fala(200, 10, t0=8.0)
        self.assertEqual(palavras_por_minuto(_P((1.0, com_pausa))), 200)

    def test_trecho_sem_palavras_nao_quebra(self):
        from scripts.video.montar.ritmo import regra_ritmo
        self.assertEqual(regra_ritmo(_P((1.09, [])))[0], [])

    def test_o_relatorio_traz_a_tabela_das_velocidades_propostas(self):
        from scripts.video.montar.ritmo import regra_ritmo, texto_do_ritmo
        texto = "\n".join(texto_do_ritmo(regra_ritmo(_P((1.09, _fala(120), 1), (1.09, _fala(190), 2)))))
        self.assertIn("| 1 | 1 | 120 | 1.09 | 1.12 * | 134 |  |", texto)
        self.assertIn("| 2 | 2 | 190 | 1.09 | 1.00 * | 190 ! | a 1.09 a fala passaria de 185 palavras por minuto (207); desce só o bastante |", texto)
        self.assertIn("- VIOLAÇÃO: trecho 2 (cena 2)", texto)
        self.assertIn("- AVISO: trecho 2 (cena 2): mesmo a 1.00 vez a gravação", texto)

    def test_mutante_velocidade_abaixo_do_piso_reprova_na_regra_7(self):
        from scripts.video.montar.ritmo import regra_ritmo
        for v in (0.8, 0.95):
            viol = regra_ritmo(_P((v, _fala(120))))[0]
            self.assertEqual(len(viol), 1)
            self.assertIn(f"velocidade {v:.2f}, abaixo de 1.00", viol[0])
        viol = regra_ritmo(_P((1.05, _fala(120))))[0]
        self.assertEqual(len(viol), 1)
        self.assertIn("abaixo da base 1.09 sem motivo", viol[0])
        self.assertEqual(regra_ritmo(_P((1.05, _fala(175))))[0], [])
        viol = regra_ritmo(_P((1.04, _fala(175))))[0]
        self.assertEqual(len(viol), 1)
        self.assertIn("o mínimo que faz caber é 1.05", viol[0])

    def test_a_dica_nao_conta_como_violacao(self):
        from scripts.video.montar.ritmo import regra_ritmo, texto_do_ritmo
        achado = regra_ritmo(_P((1.09, _fala(190))))
        self.assertEqual(len(achado[0]), 1)
        self.assertIn("`montar ritmo` propõe", "\n".join(texto_do_ritmo(achado)))


@exige_numpy
class ProporVelocidades(unittest.TestCase):
    def _propostas(self, *trechos):
        from scripts.video.montar.ritmo import propor
        return [r["proposta"] for r in propor(_P(*trechos))["trechos"]]

    def _lote(self, ppms, cena=None):
        return [(1.09, _fala(p), i + 1 if cena is None else cena) for i, p in enumerate(ppms)]

    def test_mutante_quanto_mais_lenta_a_fala_mais_rapido_o_trecho_ate_1_30(self):
        self.assertEqual(self._propostas(*self._lote((100, 140, 190, 190, 190))), [1.3, 1.28, 1.0, 1.0, 1.0])

    def test_mutante_nunca_abaixo_de_1_09_sem_o_motivo_dos_185(self):
        for ppms in ((90, 120, 150, 160, 100), (100, 110, 120, 130, 160), (100, 100, 100, 100, 100), (110, 150, 105, 140, 100, 120, 100)):
            for v, ppm in zip(self._propostas(*self._lote(ppms)), ppms):
                if v < 1.09 - 1e-9:
                    self.assertGreater(ppm * 1.09, 185, f"{ppm} palavras por minuto propostas a {v} sem motivo")

    def test_mutante_abaixo_de_1_09_so_o_bastante_para_caber_em_185_e_nunca_abaixo_de_1_00(self):
        vels = self._propostas(*self._lote((170, 175, 180, 185, 186, 200, 260)))
        self.assertEqual(vels, [1.08, 1.05, 1.02, 1.0, 1.0, 1.0, 1.0])
        self.assertGreaterEqual(min(vels), 1.0)

    def test_mutante_trecho_que_cabe_a_1_09_nao_desce_nem_com_alvo_180(self):
        self.assertEqual(self._propostas(*self._lote((165, 160, 150))), [1.09, 1.12, 1.2])

    def test_mutante_o_piso_e_a_base_do_padrao_e_nao_um_numero_fixo(self):
        from scripts.video.montar.ritmo import propor
        P = _P(*self._lote((175, 175, 175)))
        P.pd.ritmo.velocidade = 1.05
        self.assertEqual(min(r["proposta"] for r in propor(P)["trechos"]), 1.05)

    def test_mutante_trecho_sem_saida_a_1_00_vai_para_o_plano_como_aviso(self):
        from scripts.video.montar.ritmo import propor
        linhas = propor(_P(*self._lote((190, 150))))["trechos"]
        self.assertEqual([(r["proposta"], r["sem_saida"]) for r in linhas], [(1.0, True), (1.2, False)])

    def test_mutante_nenhum_trecho_passa_de_185_se_houver_saida(self):
        ppms = (90, 120, 150, 175, 185, 200, 230)
        trechos = self._lote(ppms)
        P = _P(*trechos)
        vels = self._propostas(*trechos)
        for ppm, final in zip(ppms, _ppm_finais(P, vels)):
            self.assertTrue(final <= 185 + 1e-9 or ppm > 185)
        self.assertLessEqual(max(vels), 1.3)

    def test_mutante_a_mediana_fica_ate_1_12_e_so_baixa_o_necessario(self):
        vels = self._propostas(*self._lote((100, 110, 120, 130, 160)))
        self.assertLessEqual(median(vels), 1.12 + 1e-9)
        self.assertEqual(vels, [1.3, 1.3, 1.12, 1.12, 1.12])

    def test_mutante_degrau_de_ate_0_08_entre_vizinhos_da_mesma_cena(self):
        vels = self._propostas(*self._lote((100, 120, 140, 150, 110), cena=1))
        for a, b in zip(vels, vels[1:]):
            self.assertLessEqual(abs(b - a), 0.08 + 1e-9)
        self.assertEqual(vels, [1.2, 1.12, 1.12, 1.12, 1.2])

    def test_o_degrau_nunca_leva_o_trecho_abaixo_do_piso(self):
        trechos = [(1.09, _fala(p), 1) for p in (100, 160, 100, 190, 120)]
        vels = self._propostas(*trechos)
        self.assertEqual(vels, [1.2, 1.12, 1.09, 1.0, 1.09])
        self.assertTrue(all(v >= 1.0 for v in vels))

    def test_o_plano_proposto_passa_na_regra_6_e_na_7_numa_passada(self):
        from scripts.video.montar import aceleracao
        from scripts.video.montar.ritmo import regra_ritmo
        trechos = [(1.09, _fala(p), 1 + i // 3) for i, p in enumerate((100, 160, 100, 190, 120, 175, 110, 130))]
        vels = self._propostas(*trechos)
        P = _P(*[(v, f, c) for v, (_, f, c) in zip(vels, trechos)])
        P.pd = _P(*trechos).pd
        P.trechos = [{**t, "velocidade": v} for t, v in zip(P.trechos, vels)]
        self.assertEqual(aceleracao.regra_aceleracao(P)[0], [])
        self.assertEqual(regra_ritmo(P)[0], [])
        self.assertEqual(self._propostas(*[(v, f, c) for v, (_, f, c) in zip(vels, trechos)]), vels)

    def test_na_troca_de_cena_o_degrau_e_livre(self):
        self.assertEqual(self._propostas((1.09, _fala(100), 1), (1.09, _fala(190), 2)), [1.12, 1.0])

    def test_o_comando_grava_os_ajustes_e_a_tabela(self):
        from scripts.video.montar.ritmo import ritmo
        with tempfile.TemporaryDirectory() as pasta, contextlib.redirect_stdout(io.StringIO()) as saida:
            self.assertEqual(ritmo(_P((1.09, _fala(190), 1), pasta=pasta)), 0)
            gravado = json.loads((Path(pasta) / "ritmo.json").read_text(encoding="utf-8"))
        self.assertEqual(gravado["ajustes"], [{"trecho": 1, "inicio": 0.0, "muda": {"velocidade": 1.0}}])
        self.assertEqual(gravado["trechos"][0]["proposta"], 1.0)
        self.assertIn("palavras por minuto hoje", saida.getvalue())


if __name__ == "__main__":
    unittest.main()
