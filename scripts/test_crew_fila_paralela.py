import json
import os

from scripts.test_crew import minutes_ago, utc_minutes_ago
from scripts.test_crew_fila import FilaCase

GB = 1024


class Cenario(FilaCase):
    def leitura(self, carga, memoria_mb):
        self.recursos()
        caminho = os.path.join(self.state, "_recursos-pc.json")
        with open(caminho, encoding="utf-8") as f:
            leitura = json.load(f)
        leitura.update(cpu=dict(carga_5m=carga), memoria=dict(livre_mb=memoria_mb), at=utc_minutes_ago(0))
        with open(caminho, "w", encoding="utf-8") as f:
            json.dump(leitura, f)

    def abertos_na_rodada(self, carga, memoria_mb, na_fila=5, recentes=0):
        self.recursos(folga=False, motivo="memória")
        for i in range(na_fila):
            self.spawn("job%d" % i)
        for i in range(recentes):
            self.add_worker(name="novo%d" % i, pane="w4:p%d" % (i + 1), started=minutes_ago(1))
        self.leitura(carga, memoria_mb)
        self.crew.module("crew_fila").rodada()
        return len([n for n in self.abertos() if n.startswith("t-job")])


class FilaEmParalelo(Cenario):
    def test_carga_baixa_e_memoria_livre_abrem_tres_na_mesma_rodada(self):
        self.assertEqual(self.abertos_na_rodada(7.9, 7 * GB), 3)

    def test_carga_no_limite_de_8_volta_ao_respiro(self):
        self.assertEqual(self.abertos_na_rodada(8.0, 7 * GB), 1)

    def test_entre_8_e_12_abre_uma_e_o_respiro_segura_as_outras(self):
        self.assertEqual(self.abertos_na_rodada(10.0, 7 * GB), 1)

    def test_entre_8_e_12_com_recem_aberta_espera(self):
        self.assertEqual(self.abertos_na_rodada(10.0, 7 * GB, recentes=1), 0)

    def test_carga_de_12_ainda_abre_uma(self):
        self.assertEqual(self.abertos_na_rodada(12.0, 7 * GB), 1)

    def test_carga_acima_de_12_espera(self):
        self.assertEqual(self.abertos_na_rodada(12.1, 7 * GB), 0)
        self.assertIn("carga alta", self.fila()[0]["espera"])

    def test_memoria_de_6_gb_exatos_nao_basta(self):
        self.assertEqual(self.abertos_na_rodada(5.0, 6 * GB), 1)

    def test_memoria_acima_de_6_gb_basta(self):
        self.assertEqual(self.abertos_na_rodada(5.0, 6 * GB + 1), 3)

    def test_o_teto_de_tres_conta_as_recem_abertas(self):
        self.assertEqual(self.abertos_na_rodada(5.0, 7 * GB, recentes=1), 2)

    def test_com_tres_recem_abertas_a_fila_espera(self):
        self.assertEqual(self.abertos_na_rodada(5.0, 7 * GB, recentes=3), 0)

    def test_sem_leitura_de_carga_vale_o_respiro(self):
        self.recursos(folga=False, motivo="memória")
        for i in range(3):
            self.spawn("job%d" % i)
        self.recursos()
        self.crew.module("crew_fila").rodada()
        self.assertEqual(self.abertos(), ["t-job0"])


class RevisaoEMergeNaoEsperamPelaCarga(Cenario):
    def abertos_do_tipo(self, tipo, carga, recentes=0):
        self.recursos(folga=False, motivo="memória")
        for i in range(3):
            self.spawn("job%d" % i, type=tipo)
        for i in range(recentes):
            self.add_worker(name="novo%d" % i, pane="w4:p%d" % (i + 1), started=minutes_ago(1))
        self.leitura(carga, 7 * GB)
        self.crew.module("crew_fila").rodada()
        return len([n for n in self.abertos() if n.startswith("t-job")])

    def test_com_carga_acima_de_12_review_e_merge_abrem(self):
        self.assertEqual(self.abertos_do_tipo("review", 20.0), 3)

    def test_o_respiro_nao_segura_merge(self):
        self.assertEqual(self.abertos_do_tipo("merge", 10.0, recentes=3), 3)

    def test_implement_com_a_mesma_carga_continua_esperando(self):
        self.assertEqual(self.abertos_do_tipo("implement", 20.0), 0)
        self.assertIn("carga alta", self.fila()[0]["espera"])

    def test_mutante_sem_prioridade_e_pego(self):
        fila = self.crew.module("crew_fila")
        self.addCleanup(setattr, fila, "COM_PRIORIDADE", fila.COM_PRIORIDADE)
        fila.COM_PRIORIDADE = ()
        self.assertNotEqual(self.abertos_do_tipo("review", 20.0), 3)


class MutantesDaFilaEmParalelo(Cenario):
    def mutar(self, nome, valor):
        fila = self.crew.module("crew_fila")
        antigo = getattr(fila, nome)
        setattr(fila, nome, valor)
        self.addCleanup(setattr, fila, nome, antigo)

    def test_mutante_carga_livre_maior_e_pego(self):
        self.mutar("CARGA_LIVRE", 8.1)
        self.assertNotEqual(self.abertos_na_rodada(8.0, 7 * GB), 1)

    def test_mutante_carga_livre_menor_e_pego(self):
        self.mutar("CARGA_LIVRE", 7.0)
        self.assertNotEqual(self.abertos_na_rodada(7.9, 7 * GB), 3)

    def test_mutante_carga_maxima_maior_e_pego(self):
        self.mutar("CARGA_MAXIMA", 13.0)
        self.assertNotEqual(self.abertos_na_rodada(12.1, 7 * GB), 0)

    def test_mutante_carga_maxima_menor_e_pego(self):
        self.mutar("CARGA_MAXIMA", 11.0)
        self.assertNotEqual(self.abertos_na_rodada(12.0, 7 * GB), 1)

    def test_mutante_memoria_menor_e_pego(self):
        self.mutar("MEMORIA_LIVRE_PARALELA_MB", 5 * GB)
        self.assertNotEqual(self.abertos_na_rodada(5.0, 6 * GB), 1)

    def test_mutante_memoria_maior_e_pego(self):
        self.mutar("MEMORIA_LIVRE_PARALELA_MB", 7 * GB)
        self.assertNotEqual(self.abertos_na_rodada(5.0, 6 * GB + 1), 3)

    def test_mutante_teto_de_paralelo_e_pego(self):
        self.mutar("ABERTAS_EM_PARALELO", 4)
        self.assertNotEqual(self.abertos_na_rodada(5.0, 7 * GB), 3)
