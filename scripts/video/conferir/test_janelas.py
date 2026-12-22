import unittest
from unittest import mock

from scripts.video.conferir import cinza, janelas
from scripts.video.conferir.base import FALHA, OK, SEM
from scripts.video.conferir.medicao import RelatorioMedido

SELO = "selo-do-codigo"


def checagem(c):
    problemas = [f"{m}: som {d}" for m, t, d in (("00:10.00", 10.0, "atrasado 200 ms"), ("00:50.00", 50.0, "atrasado 200 ms")) if janelas.mede(c, t, t) and c.atraso_em(t)]
    c.rel.trava("som", "sincronia", problemas, "tudo em sincronia")


class Contexto:
    def __init__(self, mudadas, anterior, atrasado=()):
        self.rel, self.atrasos = RelatorioMedido(), atrasado
        self.janelas = janelas.Janelas(mudadas, anterior) if mudadas is not None else None

    def atraso_em(self, t):
        return t in self.atrasos


def anterior(estado, detalhes=()):
    texto = f"{len(detalhes)} problema(s)" if detalhes else "tudo em sincronia"
    return [{"grupo": "som", "nome": "sincronia", "estado": estado, "texto": texto, "detalhes": list(detalhes), "check": "test_janelas.checagem", "selo": SELO}]


def rodar(c):
    with mock.patch.object(janelas, "selo_de", return_value=SELO):
        janelas.reusar(checagem)(c)
    return c.rel.itens[0]


class ReReCheck(unittest.TestCase):
    def test_atraso_de_200_ms_num_bloco_de_video_igual_reprova(self):
        c = Contexto([(9.5, 10.5)], anterior(OK), atrasado=(10.0,))
        item = rodar(c)
        self.assertEqual(item["estado"], FALHA)
        self.assertIn("00:10.00", item["detalhes"][0])

    def test_fora_das_janelas_traz_o_resultado_da_versao_anterior(self):
        c = Contexto([(9.5, 10.5)], anterior(FALHA, ["00:50.00: som atrasado 200 ms"]), atrasado=())
        item = rodar(c)
        self.assertEqual((item["estado"], item["texto"], item["detalhes"]), (FALHA, "1 problema(s)", ["00:50.00: som atrasado 200 ms"]))

    def test_o_que_a_janela_mediu_vale_mais_que_o_resultado_antigo(self):
        c = Contexto([(49.5, 50.5)], anterior(FALHA, ["00:50.00: som atrasado 200 ms"]), atrasado=())
        self.assertEqual(rodar(c)["estado"], OK)

    def test_sem_janelas_mudadas_nada_e_medido_e_o_antigo_vale(self):
        c = Contexto([], anterior(OK), atrasado=(10.0, 50.0))
        self.assertEqual(rodar(c)["estado"], OK)

    def test_selo_diferente_ou_nao_medido_roda_inteira(self):
        for velho in (anterior(OK)[0] | {"selo": "outro"}, anterior(OK)[0] | {"estado": SEM}):
            c = Contexto([], [velho], atrasado=(50.0,))
            self.assertEqual(rodar(c)["estado"], FALHA)
            self.assertIsNotNone(c.janelas)

    def test_sem_re_check_roda_como_sempre(self):
        self.assertEqual(rodar(Contexto(None, [], atrasado=(10.0,)))["estado"], FALHA)

    def test_a_margem_de_1_s_vale_nos_dois_lados(self):
        j = janelas.Janelas([(10.0, 20.0)], [])
        self.assertEqual([j.toca(t, t) for t in (8.9, 9.1, 20.9, 21.1)], [False, True, True, False])

    def test_trecho_medido_inteiro_nao_traz_o_resultado_antigo_de_dentro_dele(self):
        j = janelas.Janelas([(10.0, 11.0)], [])
        j.medidos.append((5.0, 30.0))
        self.assertEqual([j.fora(t, t) for t in (20.0, 40.0)], [False, True])

    def test_pedido_incompleto_ou_de_outro_video_e_recusado(self):
        com = lambda **kw: mock.Mock(antes=None, antes_saida=None, janelas=None, **kw)
        self.assertIsNone(janelas.erro_do_pedido(com()))
        self.assertIn("andam juntos", janelas.erro_do_pedido(mock.Mock(antes="a.mp4", antes_saida=None, janelas="j.json")))
        with mock.patch.object(janelas, "ler_anterior", return_value={"sha": "x"}), mock.patch.object(janelas.cache, "resumo_dos_bytes", return_value="y"):
            self.assertIn("não é a conferência", janelas.erro_do_pedido(mock.Mock(antes="a.mp4", antes_saida="a.json", janelas="j.json")))

    def test_faixas_juntam_as_janelas_com_margem_e_sem_re_check_nao_ha_faixa(self):
        c = Contexto([(10.0, 12.0), (13.0, 14.0), (40.0, 41.0)], [])
        self.assertEqual(janelas.faixas(c), [(9.0, 15.0), (39.0, 42.0)])
        self.assertEqual(janelas.faixas(c, [(5.0, 6.0), (0.0, 5.0)]), [(0.0, 6.0)])
        self.assertIsNone(janelas.faixas(Contexto(None, [])))

    def test_decodifica_so_a_faixa_e_numera_os_quadros_como_no_video_inteiro(self):
        quadros = lambda video, taxa, inicio, duracao: iter([(0, "a"), (1, "b")])
        c = mock.Mock(video="v.mp4")
        c.duracao.return_value = 100.0
        with mock.patch.object(cinza, "decodificar", side_effect=quadros) as dec:
            achados = list(cinza.quadros_do(c, 10, faixas=[(5.04, 5.5), (120.0, 130.0)]))
        self.assertEqual(achados, [(50, "a"), (51, "b")])
        dec.assert_called_once_with("v.mp4", 10, 5.0, 5.5 - 5.0)

    def test_tempo_do_detalhe(self):
        self.assertEqual(janelas.segundos_de("trecho 3 (fim em 01:05.50): x"), 65.5)
        self.assertIsNone(janelas.segundos_de("sem tempo"))


if __name__ == "__main__":
    unittest.main()
