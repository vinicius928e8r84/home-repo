import json
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from scripts.video.montar.exige_numpy import NO_CI, TEM_NUMPY, exige_numpy

if TEM_NUMPY or NO_CI:
    import numpy as np

    from scripts.video.conferir import mapa_parado, palavra_chave
    from scripts.video.conferir.base import Relatorio

DADOS = Path(__file__).parent / "dados"


def congelado(nome):
    d = json.loads((DADOS / f"mapa-parado-parte-1-{nome}.json").read_text(encoding="utf-8"))
    return [tuple(x) for x in d["serie"]], d["pecas"], d["inicios"], d["fala"]


def achados(nome, muda=lambda serie: serie):
    serie, pecas, inicios, fala = congelado(nome)
    serie = muda(serie)
    return mapa_parado.parados(serie, pecas, fala), mapa_parado.saltos(serie, pecas, inicios)


def congelar(a, b):
    return lambda serie: [(t, m, 0.0 if a <= t <= b else f) for t, m, f in serie]


def animar(*janelas):
    return lambda serie: [(t, m, 0.03 if any(a <= t <= b for a, b in janelas) else f) for t, m, f in serie]


@exige_numpy
class MapaParadoNosVideos(unittest.TestCase):
    def test_v71c_acusa_os_dois_trechos_que_o_dono_pegou(self):
        parados, saltos = achados("v7.1c")
        self.assertEqual([x[x.index("de 0") :].split(",")[0] for x in parados], ["de 00:33.00 a 00:36.50", "de 03:35.00 a 03:41.00"])
        self.assertEqual(len(saltos), 1)
        self.assertIn("03:35.00", saltos[0])

    def test_mutante_v71c_com_o_mapa_animado_nos_dois_trechos_passa(self):
        self.assertEqual(achados("v7.1c", animar((33.0, 36.5), (215.0, 221.0))), ([], []))

    def test_v7_aprovada_pelo_dono_ainda_da_oito_avisos_e_por_isso_a_checagem_so_avisa(self):
        parados, saltos = achados("v7")
        self.assertEqual((len(parados), len(saltos)), (5, 3))

    def test_movimento_continuo_e_cena_sem_mapa_nao_dao_aviso(self):
        serie, pecas, inicios, fala = congelado("v7.1c")
        continuo = [(t, m, 0.03) for t, m, _ in serie]
        sem_mapa = [(t, False, 0.0) for t, _, _ in serie]
        for s in (continuo, sem_mapa):
            self.assertEqual((mapa_parado.parados(s, pecas, fala), mapa_parado.saltos(s, pecas, inicios)), ([], []))

    def test_mutante_v7_com_um_trecho_congelado_a_mais_acusa_esse_trecho(self):
        meio = congelado("v7")[1][len(congelado("v7")[1]) // 2]
        antes, depois = achados("v7")[0], achados("v7", congelar(meio - 3.0, meio + 3.0))[0]
        self.assertEqual(len(depois), len(antes) + 1)


@exige_numpy
class MapaParadoNaMedida(unittest.TestCase):
    JANELAS = [(0.0, True, (1280, 640, 1920, 1080)), (1.0, False, None)]

    def quadros(self, muda):
        q = np.zeros((1080, 1920), np.uint8)
        saida = [(0, q)]
        for k in (1, 2, 3):
            q = q.copy()
            muda(k, q)
            saida.append((k, q))
        return saida

    def test_mudanca_fora_da_caixa_do_dono_conta_e_dentro_dela_nao(self):
        fora = mapa_parado.medir(self.quadros(lambda k, q: q.__setitem__((slice(100, 300), slice(100, 500)), 200) if k == 1 else None), self.JANELAS)
        dentro = mapa_parado.medir(self.quadros(lambda k, q: q.__setitem__((slice(700, 900), slice(1400, 1800)), 200) if k == 1 else None), self.JANELAS)
        self.assertGreater(fora[0][2], 0.0)
        self.assertEqual([f for _, _, f in dentro], [0.0, 0.0, 0.0])

    def test_so_a_area_de_mapa_entra_e_a_faixa_da_legenda_fica_de_fora(self):
        legenda = mapa_parado.medir(self.quadros(lambda k, q: q.__setitem__((slice(900, 1000), slice(100, 900)), 200) if k == 1 else None), self.JANELAS)
        self.assertEqual([f for _, _, f in legenda], [0.0, 0.0, 0.0])
        self.assertEqual([m for _, m, _ in legenda], [True, False, False])


@exige_numpy
class SemFalaOuSemPeca(unittest.TestCase):
    SERIE = [(t / 2, True, 0.0) for t in range(1, 41)]

    def test_mutante_sem_fala_ou_sem_peca_planejada_nao_acusa(self):
        com = mapa_parado.parados(self.SERIE, [10.0], [1.0] * 40)
        self.assertEqual(len(com), 1)
        self.assertEqual(mapa_parado.parados(self.SERIE, [10.0], [0.0] * 40), [])
        self.assertEqual(mapa_parado.parados(self.SERIE, [], [1.0] * 40), [])
        self.assertEqual(mapa_parado.parados(self.SERIE[:6], [1.5], [1.0] * 40), [])


@exige_numpy
class PalavraChaveNaLegenda(unittest.TestCase):
    ASS = (DADOS / "legendas-v7.1c-excerto.ass").read_text(encoding="utf-8")
    COR = "&H0019C4FC"

    def rodar(self, texto, destaque="rotulos", rotulos=True):
        arq = SimpleNamespace(name="legendas.ass", read_text=lambda encoding: texto)
        c = SimpleNamespace(rel=Relatorio(), parte=SimpleNamespace(pd=SimpleNamespace(legenda=SimpleNamespace(destaque=destaque, cor_forte=self.COR))))
        c.parte.cenas = {1: {}}
        with mock.patch.object(palavra_chave, "rotulos", return_value={"x"} if rotulos else set()):
            palavra_chave.conferir_palavra_chave(c, arq)
        return c.rel.itens[0]

    def test_legenda_real_da_v71c_sem_a_cor_reprova_e_diz_qual_cor(self):
        item = self.rodar(self.ASS)
        self.assertEqual(item["estado"], "falha")
        self.assertIn("#FCC419", item["detalhes"][0])

    def test_mutante_uma_palavra_na_cor_de_destaque_passa(self):
        com = self.ASS.replace("about {\\u1\\1c&H00F7AB4D&\\fscx105\\fscy105}Sourdough", "about {\\1c&H0019C4FC&}Sourdough", 1)
        self.assertNotEqual(com, self.ASS)
        self.assertEqual(self.rodar(com)["estado"], "ok")

    def test_cor_so_no_estilo_nao_conta_e_padrao_sem_rotulos_nao_pede(self):
        self.assertEqual(self.rodar(self.ASS.replace("&H00FFFFFF,&H00A8A8A8", "&H0019C4FC,&H00A8A8A8"))["estado"], "falha")
        self.assertEqual(self.rodar(self.ASS, destaque="lista")["estado"], "ok")

    def test_parte_sem_rotulos_de_mapa_passa_e_com_rotulos_sem_a_cor_reprova(self):
        self.assertEqual(self.rodar(self.ASS, rotulos=False)["estado"], "ok")
        self.assertEqual(self.rodar(self.ASS, rotulos=True)["estado"], "falha")


if __name__ == "__main__":
    unittest.main()
