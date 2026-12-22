import io
import tempfile
import unittest
from contextlib import ExitStack, redirect_stderr, redirect_stdout
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from scripts.video.montar.exige_numpy import exige_numpy
from scripts.video.montar.test_portadas import _padrao

PAROU = "ha violacao das regras do dono"


def _fala(ppm, palavras=100):
    dur = 60.0 / ppm
    return [{"w": f"w{i}", "s": i * dur, "e": (i + 1) * dur} for i in range(palavras)]


def _P(*velocidades, base=1.09, ppms=None, cenas=None):
    pd = _padrao(ritmo__velocidade=base)
    trechos = [{"i": i, "cena": i + 1 if cenas is None else cenas[i], "tela": "camera", **({} if v is None else {"velocidade": v})} for i, v in enumerate(velocidades)]
    falas = [[] if ppms is None or ppms[i] is None else _fala(ppms[i]) for i in range(len(velocidades))]
    return SimpleNamespace(pd=pd, trechos=trechos, cfg={}, nome="parte", arq_curto="parte.json", telas={}, palavras_do=lambda t: falas[t["i"]])


class Velocidade(unittest.TestCase):
    def julgar(self, *velocidades):
        from scripts.video.montar import aceleracao
        P = _P(*velocidades)
        return aceleracao.julgar(aceleracao.velocidades(P), *aceleracao.limites(P))

    def test_mutante_degrau_entre_vizinhos_da_mesma_cena(self):
        from scripts.video.montar import aceleracao
        vels = lambda *v: [(i + 1, 1, x) for i, x in enumerate(v)]
        self.assertEqual(aceleracao.degraus_altos(vels(1.09, 1.17, 1.09), 0.08), [])
        achados = aceleracao.degraus_altos(vels(1.09, 1.18), 0.08)
        self.assertEqual(len(achados), 1)
        self.assertIn("trechos 1 e 2 (cena 1)", achados[0])

    def test_mutante_degrau_ao_lado_de_trecho_abaixo_da_base_so_vale_para_quem_desceu_pelos_185(self):
        from scripts.video.montar import aceleracao
        vels = lambda *v: [(i + 1, 1, x) for i, x in enumerate(v)]
        self.assertEqual(aceleracao.degraus_altos(vels(1.0, 1.09), 0.08, 1.09, {1}), [])
        self.assertEqual(len(aceleracao.degraus_altos(vels(1.0, 1.09), 0.08, 1.09)), 1)
        self.assertEqual(len(aceleracao.degraus_altos(vels(1.0, 1.09), 0.08)), 1)
        self.assertEqual(len(aceleracao.degraus_altos(vels(1.0, 1.09), 0.08, 1.09, {2})), 1)
        self.assertEqual(len(aceleracao.degraus_altos(vels(1.09, 1.20), 0.08, 1.09, {1})), 1)
        self.assertEqual(len(aceleracao.degraus_altos(vels(1.0, 1.20), 0.08, 1.09, {1})), 1)

    @exige_numpy
    def test_mutante_a_parte_julga_o_degrau_com_o_piso_do_padrao(self):
        from scripts.video.montar import aceleracao
        P = _P(1.0, 1.09, ppms=(190, 100), cenas=(1, 1))
        self.assertEqual(aceleracao.julgar_a_parte(P, aceleracao.velocidades(P)), [])
        P.pd.ritmo.velocidade = 1.0
        self.assertEqual(len(aceleracao.julgar_a_parte(P, aceleracao.velocidades(P))), 1)

    @exige_numpy
    def test_mutante_o_degrau_largo_so_vale_para_o_trecho_que_desceu_com_motivo(self):
        from scripts.video.montar import aceleracao
        P = _P(1.0, 1.09, ppms=(100, 100), cenas=(1, 1))
        achados = aceleracao.julgar_a_parte(P, aceleracao.velocidades(P))
        self.assertEqual(len(achados), 2)
        self.assertTrue(any("abaixo da base 1.09 sem motivo" in x for x in achados))
        self.assertTrue(any("degrau de 0.09, máximo 0.08" in x for x in achados))

    def test_na_troca_de_cena_o_degrau_e_livre(self):
        from scripts.video.montar import aceleracao
        self.assertEqual(aceleracao.degraus_altos([(1, 1, 1.09), (2, 2, 1.3)], 0.08), [])

    def test_os_limites_do_dono_estao_no_padrao(self):
        from scripts.video.montar import aceleracao
        self.assertEqual(aceleracao.limites(_P(1.09)), (1.3, 1.12, 0.08))

    def test_sem_o_campo_vale_a_base_do_padrao(self):
        from scripts.video.montar import aceleracao
        self.assertEqual(aceleracao.velocidades(_P(None, 1.2, base=1.05)), [(1, 1, 1.05), (2, 2, 1.2)])

    def test_trechos_na_base_e_um_acima_dentro_do_teto_passam(self):
        self.assertEqual(self.julgar(1.09, 1.09, 1.09, 1.3), [])
        self.assertEqual(self.julgar(None, None, None, 1.3, 1.25), [])

    def test_mutante_um_trecho_a_1_31_reprova(self):
        achados = self.julgar(1.09, 1.09, 1.31, 1.09)
        self.assertEqual(len(achados), 1)
        self.assertIn("trecho 3 (cena 3): 1.31 vez a gravação, teto 1.30", achados[0])
        self.assertEqual(len(self.julgar(1.3001, 1.09, 1.09)), 1)

    def test_mutante_tudo_a_1_30_reprova_pela_mediana(self):
        from scripts.video.montar import aceleracao
        vels = aceleracao.velocidades(_P(1.3, 1.3, 1.3, 1.3))
        self.assertEqual(aceleracao.acima_do_teto(vels, 1.3), [])
        achados = self.julgar(1.3, 1.3, 1.3, 1.3)
        self.assertEqual(len(achados), 1)
        self.assertIn("mediana dos 4 trechos é 1.30", achados[0])

    def test_mediana_no_limite_passa_e_acima_reprova(self):
        self.assertEqual(self.julgar(1.12, 1.12, 1.12), [])
        self.assertEqual(len(self.julgar(1.13, 1.13, 1.13)), 1)
        self.assertEqual(self.julgar(1.3, 1.3, 1.09, 1.09, 1.09), [])
        self.assertEqual(len(self.julgar(1.3, 1.3, 1.3, 1.09, 1.09)), 1)

    def test_a_mediana_e_dos_trechos_e_nao_do_tempo(self):
        self.assertEqual(self.julgar(1.3, 1.09, 1.09), [])

    def test_resumo_diz_o_que_mediu(self):
        from scripts.video.montar import aceleracao
        self.assertEqual(aceleracao.resumo(aceleracao.velocidades(_P(1.09, 1.3, 1.2))), "3 trechos, de 1.09 a 1.30 vez a gravação, mediana 1.20")
        self.assertEqual(aceleracao.resumo([]), "sem trechos")
        self.assertEqual(aceleracao.mediana_alta([], 1.12), [])


@exige_numpy
class PisoDaVelocidade(unittest.TestCase):
    def julgar(self, velocidade, ppm):
        from scripts.video.montar import aceleracao
        P = _P(velocidade, ppms=(ppm,))
        return aceleracao.julgar_a_parte(P, aceleracao.velocidades(P))

    def test_mutante_a_0_80_e_a_0_95_reprovam_com_a_fala_que_for(self):
        for v in (0.8, 0.95, 0.99):
            for ppm in (100, 175, 190):
                achados = self.julgar(v, ppm)
                self.assertEqual(len(achados), 1, (v, ppm))
                self.assertIn(f"velocidade {v:.2f}, abaixo de 1.00", achados[0])
        self.assertEqual(self.julgar(1.0, 190), [])

    def test_mutante_1_05_sem_motivo_reprova_e_com_motivo_passa(self):
        achados = self.julgar(1.05, 120)
        self.assertEqual(len(achados), 1)
        self.assertIn("abaixo da base 1.09 sem motivo", achados[0])
        self.assertEqual(self.julgar(1.05, 175), [])
        self.assertEqual(self.julgar(1.09, 120), [])
        self.assertEqual(self.julgar(1.12, 120), [])

    def test_mutante_desce_so_o_bastante_para_caber_em_185(self):
        achados = self.julgar(1.04, 175)
        self.assertEqual(len(achados), 1)
        self.assertIn("mais lenta que o necessário", achados[0])
        self.assertIn("o mínimo que faz caber é 1.05", achados[0])
        self.assertEqual(self.julgar(1.05, 175), [])
        self.assertEqual(len(self.julgar(1.09 - 0.0101, 160)), 1)
        self.assertEqual(self.julgar(1.0, 185), [])
        self.assertEqual(self.julgar(1.01, 183), [])
        self.assertEqual(len(self.julgar(1.0, 183)), 1)

    def test_mutante_o_degrau_largo_nao_vale_para_quem_ficou_abaixo_do_minimo(self):
        from scripts.video.montar import aceleracao
        P = _P(1.0, 1.09, ppms=(175, 100), cenas=(1, 1))
        achados = aceleracao.julgar_a_parte(P, aceleracao.velocidades(P))
        self.assertEqual(len(achados), 2)
        self.assertTrue(any("o mínimo que faz caber é 1.05" in x for x in achados))
        self.assertTrue(any("degrau de 0.09, máximo 0.08" in x for x in achados))

    def test_trecho_sem_fala_medida_vale_a_base(self):
        self.assertEqual(len(self.julgar(1.05, None)), 1)
        self.assertEqual(self.julgar(1.09, None), [])

    def test_o_motivo_da_descida_vai_escrito_na_regra_6(self):
        from scripts.video.montar import aceleracao
        P = _P(1.05, 1.09, ppms=(175, 100), cenas=(1, 1))
        achado = aceleracao.regra_aceleracao(P)
        self.assertEqual(achado[0], [])
        self.assertEqual(len(achado[3]), 1)
        txt = "\n".join(aceleracao.texto_da_aceleracao(achado))
        self.assertIn("Abaixo da base, com motivo: trecho 1 (cena 1): 1.05, abaixo da base 1.09: a 1.09 a fala passaria de 185 palavras por minuto (191); desce só o bastante", txt)
        self.assertIn("Nenhuma violação.", txt)


class NaLista(unittest.TestCase):
    def trecho(self, **mais):
        from scripts.video.montar.parte import Parte
        P = Parte.__new__(Parte)
        P.pd, P.cfg, P.telas = _padrao(), {}, {"camera": {"zoom": "quadro"}}
        P.fonte = lambda video: SimpleNamespace(nome="a")
        return P._trecho(0, {"arquivo": "a.mp4", "cena": 1, "inicio": 1.0, "fim": 2.0, "tela": "camera", **mais}, None)

    @exige_numpy
    def test_o_campo_velocidade_do_trecho_e_lido_e_o_padrao_vale_sem_ele(self):
        self.assertEqual(self.trecho()["velocidade"], 1.09)
        self.assertEqual(self.trecho(velocidade=1.25)["velocidade"], 1.25)
        self.assertEqual(self.trecho(velocidade=1)["velocidade"], 1.0)

    @exige_numpy
    def test_velocidade_que_nao_e_numero_positivo_e_recusada(self):
        from scripts.video.montar.base import ErroDeMontagem
        for ruim in (0, -1.0, "1.2", True, None):
            with self.assertRaisesRegex(ErroDeMontagem, "trecho 1: velocidade .* nao e um numero maior que zero"):
                self.trecho(velocidade=ruim)


@exige_numpy
class ParaAMontagem(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    def _tudo(self, P, comando):
        from scripts.video.montar import comando as cm
        from scripts.video.montar import regras
        P.trab = Path(self.tmp.name)
        folga = ({"viol": [], "aviso": [], "sala": [], "curto": [], "recorte": [], "ajuste": [], "dono": []}, [], 0)
        resto = mock.MagicMock()
        trocas = ((regras, "regra_telas", ([], [])), (regras, "frases_prontas", mock.MagicMock()), (regras, "regra_frases", ([], [], [])), (regras, "regra_folga", folga),
                  (regras, "regra_parado", ([], [])), (regras, "regra_pecas", ([], [])),
                  (regras, "regra_ritmo", ([], None, {"trechos": [], "avisos": []})), (regras, "regra_cauda", ([], [], [])), (regras, "regras_da_fala", {"reinicio": [], "ritmo": ([], ""), "frase": [], "troca": [], "fim": ([], "")}))
        with ExitStack() as pilha:
            pilha.enter_context(redirect_stdout(io.StringIO()))
            pilha.enter_context(redirect_stderr(io.StringIO()))
            for modulo, nome, valor in trocas:
                pilha.enter_context(mock.patch.object(modulo, nome, return_value=valor))
            pilha.enter_context(mock.patch.object(cm, "_modulo", side_effect=lambda nome: regras if nome == "regras" else resto))
            saida = cm._despachar(P, comando, [], False)
        return saida, resto

    def _montar(self, *velocidades):
        from scripts.video.montar.base import ErroDeMontagem
        codigo, _ = self._tudo(_P(*velocidades), "regras")
        texto = (Path(self.tmp.name) / "regras.md").read_text(encoding="utf-8")
        try:
            resto = self._tudo(_P(*velocidades), "tudo")[1]
            fim = "gravou" if resto.video.call_count == 1 and resto.final.call_count == 1 else "nao gravou"
        except ErroDeMontagem as erro:
            fim = str(erro).split(":")[0]
        return fim, codigo, next(x for x in texto.split("## Regra ") if x.startswith("6"))

    def test_mutante_aceleracao_acima_do_teto_ou_toda_no_teto_para_a_montagem(self):
        fim, codigo, regra = self._montar(1.09, 1.09, 1.3)
        self.assertEqual((fim, codigo), ("gravou", 0))
        self.assertIn("Nenhuma violação.", regra)
        fim, codigo, regra = self._montar(1.09, 1.09, 1.31)
        self.assertEqual((fim, codigo), (PAROU, 1))
        self.assertIn("VIOLAÇÃO: trecho 3 (cena 3): 1.31 vez a gravação, teto 1.30", regra)
        fim, codigo, regra = self._montar(1.09, 0.8, 1.09)
        self.assertEqual((fim, codigo), (PAROU, 1))
        self.assertIn("VIOLAÇÃO: trecho 2 (cena 2): velocidade 0.80, abaixo de 1.00", regra)
        fim, codigo, regra = self._montar(1.09, 1.05, 1.09)
        self.assertEqual((fim, codigo), (PAROU, 1))
        self.assertIn("velocidade 1.05, abaixo da base 1.09 sem motivo", regra)
        fim, codigo, regra = self._montar(1.3, 1.3, 1.3)
        self.assertEqual((fim, codigo), (PAROU, 1))
        self.assertIn("VIOLAÇÃO: a mediana dos 3 trechos é 1.30", regra)
        self.assertTrue(regra.startswith("6: aceleração por trecho"))
