import time
import unittest
from unittest import mock

from apoio_de_teste import TAREFA, Caso
import api
import base
import trabalho
import vigia


class Vigia(Caso):
    def setUp(self):
        super().setUp()
        self.agora = 1000.0
        self.ditos, self.mortos = [], []
        pod = dict(id="p1", criado=0, preco=0.48, instalado=1, vagas=12)
        with base.mudar() as estado:
            estado.update(pods={"pod-1": pod}, fim=99999, agentes=18, tarefas=[dict(TAREFA, estado="aberta", pod="pod-1", worker="w", desde=0)])
        trocas = [mock.patch.object(time, "time", lambda: self.agora), mock.patch.object(trabalho, "crew", lambda *a, **_: self.ditos.append(a)),
                  mock.patch.object(base, "no_pod", lambda nome, comando, *_: self.mortos.append(comando)),
                  mock.patch.object(vigia, "perguntar", lambda nome: self.resposta)]
        for troca in trocas:
            troca.start()
            self.addCleanup(troca.stop)

    def olhar(self, segundos=15, **worker):
        self.agora += segundos
        self.resposta = dict(workers={"w": dict(dict(estado="working", relatorio="", cpu=5.0, sessao=1, na_fila=False, comandos=[77]), **worker)}) if worker.get("estado") != "sem ssh" else None
        vigia.vigiar()

    def tarefa(self):
        return base.ler()["tarefas"][0]

    def test_terminou_traz_o_relatorio_na_mesma_olhada(self):
        self.olhar()
        self.olhar(estado="idle", relatorio="feito")
        self.assertTrue(trabalho.relatorio_na_vps("w"))

    def test_caiu_volta_para_a_fila_uma_vez(self):
        self.olhar()
        self.olhar(estado="caiu")
        self.olhar(estado="caiu")
        self.assertEqual((self.tarefa()["estado"], self.tarefa()["repetida"]), ("espera", 1))

    def test_caiu_com_relatorio_nao_repete(self):
        self.olhar()
        self.olhar(estado="caiu", relatorio="feito")
        self.assertEqual(self.tarefa()["estado"], "aberta")
        self.assertTrue(trabalho.relatorio_na_vps("w"))

    def test_travado_recebe_recado_e_depois_perde_so_o_comando(self):
        for _ in range(22):
            self.olhar()
        self.assertEqual([d[:2] for d in self.ditos], [("tell", "w")])
        self.assertEqual(self.mortos, [])
        for _ in range(22):
            self.olhar()
        self.assertEqual(self.mortos, ["kill -TERM -77"])
        self.assertEqual(self.tarefa()["estado"], "aberta")

    def test_quem_gasta_cpu_ou_espera_a_vez_nao_e_travado(self):
        for n in range(50):
            self.olhar(cpu=5.0 + n * 5)
        for _ in range(50):
            self.olhar(na_fila=True)
        self.assertEqual((self.ditos, self.mortos), ([], []))

    def test_maquina_que_sumiu_devolve_as_tarefas(self):
        self.olhar()
        with mock.patch.object(api, "ler", return_value=None):
            for _ in range(3):
                self.olhar(estado="sem ssh")
        self.assertEqual(self.tarefa()["estado"], "espera")
        self.assertEqual(base.vivos(base.ler()), {})

    def test_rede_ruim_com_a_maquina_viva_nao_mexe_em_nada(self):
        self.olhar()
        with mock.patch.object(api, "ler", return_value=dict(status="RUNNING")):
            for _ in range(6):
                self.olhar(estado="sem ssh")
        self.assertEqual(self.tarefa()["estado"], "aberta")
        self.assertIn("pod-1", base.vivos(base.ler()))

    def test_vaga_com_fila_avisa_uma_vez_depois_de_dez_minutos(self):
        with base.mudar() as estado:
            estado["tarefas"].append(dict(TAREFA, tarefa="outra", estado="espera"))
        with mock.patch.object(base, "avisar") as avisar:
            for n in range(50):
                self.olhar(cpu=5.0 + n * 5)
        self.assertEqual(avisar.call_count, 1)


if __name__ == "__main__":
    unittest.main()
