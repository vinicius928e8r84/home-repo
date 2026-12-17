import os
import tempfile
import unittest
from datetime import datetime, timedelta, timezone

from scripts.video.observa import dono, exemplo

UTC = timezone.utc


def em(minutos):
    return datetime(2026, 12, 15, 10, 0, tzinfo=UTC) + timedelta(minutes=minutos)


class Intervalos(unittest.TestCase):
    def test_pontos_proximos_viram_uma_sessao_com_a_cauda(self):
        achados = dono.intervalos_de_pontos([em(10), em(0), em(20)])
        self.assertEqual(achados, [(em(0), em(20) + timedelta(seconds=90))])

    def test_pausa_maior_que_meia_hora_separa_as_sessoes(self):
        achados = dono.intervalos_de_pontos([em(0), em(30), em(61)])
        self.assertEqual(len(achados), 2)
        self.assertEqual(achados[0], (em(0), em(30) + timedelta(seconds=90)))
        self.assertEqual(achados[1][0], em(61))

    def test_sem_pontos_sem_sessao(self):
        self.assertEqual(dono.intervalos_de_pontos([]), [])

    def test_horario_sem_fuso_ou_quebrado_nao_conta(self):
        self.assertIsNone(dono.instante("2026-12-15T10:00:00"))
        self.assertIsNone(dono.instante("quando"))
        self.assertEqual(dono.instante("2026-12-15T10:00:00+01:00").utcoffset(), timedelta(hours=1))

    def test_gravacao_conta_do_nome_do_arquivo_pela_duracao(self):
        originais = {"sessoes": [{"arquivos": [{"arquivo": "pasta/sf-v3 2026-12-12 19-48-55.mp4", "duracao_s": 180.0}, {"arquivo": "sem-data.mp4", "duracao_s": 5},
                                               {"arquivo": "x 2026-12-12 20-00-00.mp4", "duracao_s": 0}]}]}
        (inicio, fim), = dono.intervalos_de_originais(originais, -3)
        self.assertEqual(inicio.isoformat(), "2026-12-12T19:48:55-03:00")
        self.assertEqual((fim - inicio).total_seconds(), 180)


class Gravar(unittest.TestCase):
    def test_grava_uma_linha_de_presenca_por_sessao_e_nao_repete(self):
        with tempfile.TemporaryDirectory() as raiz:
            pasta = os.path.join(raiz, "serie", "parte-2")
            intervalos = [(em(0), em(60))]
            self.assertEqual(dono.gravar(pasta, "ensaio", "e.jsonl", intervalos), {"gravadas": 1, "repetidas": 0, "erros": []})
            self.assertEqual(dono.gravar(pasta, "ensaio", "e.jsonl", intervalos), {"gravadas": 0, "repetidas": 1, "erros": []})
            linhas = dono.sessoes.ler_jsonl(os.path.join(pasta, "registro.jsonl"))
            self.assertEqual((linhas[0]["horas"], linhas[0]["quem"], linhas[0]["parte"], linhas[0]["etapa"]), (1.0, "dono", 2, "ensaio"))

    def test_pasta_que_nao_e_parte_e_recusada(self):
        with tempfile.TemporaryDirectory() as raiz:
            achado = dono.gravar(os.path.join(raiz, "qualquer"), "ensaio", "e", [(em(0), em(1))])
            self.assertEqual((achado["gravadas"], len(achado["erros"])), (0, 1))

    def test_horas_do_dono_somam_por_etapa_e_ignoram_o_agente(self):
        linhas = [exemplo.presenca(1, "ensaio", 1.5), exemplo.presenca(1, "ensaio", 2.0), exemplo.presenca(1, "gravacao", 1.0), exemplo.sessao(horas=9.0)]
        linhas.append({**exemplo.presenca(1, "gravacao", 7.0), "quem": "agente"})
        self.assertEqual(dono.horas_por_etapa(linhas), {"ensaio": 3.5, "gravacao": 1.0})


if __name__ == "__main__":
    unittest.main()
