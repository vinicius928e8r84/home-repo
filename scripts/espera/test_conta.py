import json
import os
import tempfile
import unittest

from scripts.espera import causas, conta, registros, simulador

LOG = """25/12 05:01:00 pod-1 instalado em 60 s
25/12 05:01:00 prontos em 60 s: pod-1
25/12 05:02:00 tarefa a: aberta 
25/12 05:04:00 tarefa b: aberta 
linha solta de um erro
25/12 05:10:00 tarefa b: falhou: o agente caiu sem relatório
25/12 05:13:00 tarefa b: aberta 
25/12 05:20:00 tarefa a: pronta 
25/12 05:20:30 pod-1: limite sobe para 14 agentes
"""


def corrida(pediu, comeco, fim, agente="x"):
    return dict(maquina="pod-1", agente=agente, pediu=pediu, comeco=comeco, fim=fim, dono=False)


class Conta(unittest.TestCase):
    def setUp(self):
        pasta = tempfile.TemporaryDirectory()
        self.addCleanup(pasta.cleanup)
        self.pasta = pasta.name
        with open(os.path.join(self.pasta, "pods.log"), "w", encoding="utf-8") as f:
            f.write(LOG)
        with open(os.path.join(self.pasta, "pesado-pod-1.jsonl"), "w", encoding="utf-8") as f:
            for espera, duracao in ((600, 60), (100200, 60)):
                f.write(json.dumps(dict(at="2026-12-25T04:20:00+00:00", worker="segredo-x", prioridade="normal", comando="node", espera_s=espera, duracao_s=duracao, rc=0)) + "\n")
        self.eventos = registros.ler_eventos(os.path.join(self.pasta, "pods.log"), 2026, 1)

    def test_espera_inflada_e_descartada_e_contada(self):
        corridas, descartadas = registros.ler_pesado(self.pasta)
        self.assertEqual((len(corridas), descartadas), (1, 1))
        self.assertEqual(corridas[0]["comeco"] - corridas[0]["pediu"], 600)

    def test_o_log_das_maquinas_e_o_da_fila_ficam_no_mesmo_relogio(self):
        corridas, _ = registros.ler_pesado(self.pasta)
        self.assertEqual(next(e["quando"] for e in self.eventos if e["tipo"] == "pronta"), corridas[0]["fim"])

    def test_esperas_juntas_do_mesmo_agente_contam_uma_vez(self):
        juntas = [corrida(0, 100, 110), corrida(50, 150, 160), corrida(0, 100, 110, agente="y")]
        self.assertEqual(causas.fila_pesada(juntas), 250)

    def test_demora_para_abrir_so_conta_ate_a_primeira_abertura(self):
        soma = causas.lugares(self.eventos, causas.tentativas(self.eventos))
        self.assertEqual(soma["com_lugar"] + soma["sem_lugar"], 120 + 240)

    def test_tarefa_sem_maquina_pronta_nao_conta_como_lugar_livre(self):
        soma = causas.lugares(self.eventos, causas.tentativas(self.eventos))
        self.assertEqual(soma["sem_lugar"], 120)

    def test_tentativa_perdida_soma_o_trabalho_e_a_volta(self):
        self.assertEqual(causas.tentativa_perdida(causas.tentativas(self.eventos)), 360 + 180)

    def test_pronta_espera_em_media_meia_rodada(self):
        self.assertEqual(causas.pronta_esperando(self.eventos), 420 / 2)

    def test_vaga_vazia_nao_conta_a_ocupada(self):
        eventos = [dict(tipo="instalado", maquina="pod-1", quando=0), dict(tipo="aberta", tarefa="a", quando=0), dict(tipo="outro", quando=60)]
        self.assertEqual(causas.lugares(eventos, causas.tentativas(eventos))["vazias"], 11 * 60)

    def test_relatorio_so_tem_totais(self):
        texto = conta.relatorio(self.pasta, 2026, 1)
        self.assertIn("1 rodadas pesadas lidas, 1 descartadas", texto)
        self.assertIn("    10  fila pesada", texto)
        self.assertNotIn("segredo", texto)


class Simulador(unittest.TestCase):
    def setUp(self):
        self.longas = [corrida(0, 0, 1000, agente=str(n)) for n in range(4)]

    def test_sem_extra_repete_o_que_aconteceu(self):
        self.assertEqual(simulador.simular([*self.longas, corrida(100, 1000, 1010)], 0), 900)

    def test_com_extra_a_curta_nao_espera_as_longas(self):
        self.assertEqual(simulador.simular([*self.longas, corrida(100, 1000, 1010)], 2), 0)

    def test_extra_so_vale_a_partir_da_hora_dada(self):
        self.assertEqual(simulador.simular([*self.longas, corrida(100, 1000, 1010)], 2, 1.0, 600), 500)

    def test_extra_mais_lenta_segura_a_seguinte(self):
        fila = [*self.longas, corrida(100, 1000, 1010), corrida(100, 1000, 1010)]
        self.assertEqual(simulador.simular(fila, 1, 1.0), 10)
        self.assertEqual(simulador.simular(fila, 1, 3.0), 30)


if __name__ == "__main__":
    unittest.main()
