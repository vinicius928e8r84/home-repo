import json
import os
import tempfile
import unittest
from unittest import mock

from scripts import crew_fila, crew_pesado


class Crew:
    def __init__(self, estado):
        self.STATE = estado

    def module(self, nome):
        assert nome == "crew_fila"
        return crew_fila


class VezTest(unittest.TestCase):
    def setUp(self):
        pasta = tempfile.TemporaryDirectory()
        self.addCleanup(pasta.cleanup)
        for patch in (mock.patch.object(crew_pesado, "crew", Crew(pasta.name)), mock.patch.object(crew_pesado, "memoria_livre_gib", lambda: 99)):
            patch.start()
            self.addCleanup(patch.stop)
        os.makedirs(crew_pesado.pasta())

    def ficha(self, nome, em, estado="espera", **extra):
        nova = dict(id=nome, pid=os.getpid(), em=em, estado=estado, prioridade="normal", comando="x", worker="w", **extra)
        crew_pesado.gravar(nova)
        return nova

    def rodando(self, quantas):
        for n in range(quantas):
            self.ficha("roda%d" % n, n, "roda", limite=4)

    def terminar(self, nome):
        os.remove(os.path.join(crew_pesado.pasta(), nome + ".json"))

    def test_limite_menor_na_frente_nao_trava_quem_tem_vaga(self):
        self.rodando(3)
        primeira = self.ficha("primeira", 10, limite=3)
        segunda = self.ficha("segunda", 11, limite=4)
        self.assertFalse(crew_pesado.minha_vez(primeira, 3, 5))
        self.assertTrue(crew_pesado.minha_vez(segunda, 4, 5))

    def test_quem_cabe_no_proprio_limite_nao_e_ultrapassado(self):
        self.rodando(2)
        primeira = self.ficha("primeira", 10, limite=3)
        segunda = self.ficha("segunda", 11, limite=4)
        self.assertFalse(crew_pesado.minha_vez(segunda, 4, 5))
        self.assertTrue(crew_pesado.minha_vez(primeira, 3, 5))

    def test_limite_menor_nao_e_ultrapassado_para_sempre(self):
        self.rodando(3)
        primeira = self.ficha("primeira", 10, limite=3)
        passaram = 0
        for n in range(20):
            nome = "outra%02d" % n
            if not crew_pesado.minha_vez(self.ficha(nome, 11 + n, limite=4), 4, 5):
                break
            passaram += 1
            self.terminar(nome)
        self.assertEqual(passaram, 3)
        self.assertFalse(crew_pesado.minha_vez(primeira, 3, 5))
        self.terminar("roda0")
        self.assertFalse(crew_pesado.minha_vez(self.ficha("ultima", 99, limite=4), 4, 5))
        self.assertTrue(crew_pesado.minha_vez(primeira, 3, 5))

    def test_ficha_antiga_sem_limite_guarda_o_lugar_e_entra(self):
        self.ficha("roda-antiga", 0, "roda")
        antiga = self.ficha("antiga", 10)
        nova = self.ficha("nova", 11, limite=4)
        self.assertFalse(crew_pesado.minha_vez(nova, 4, 5))
        self.assertTrue(crew_pesado.minha_vez(antiga, 2, 5))
        self.assertTrue(crew_pesado.minha_vez(nova, 4, 5))

    def test_rodar_grava_o_limite_na_ficha(self):
        gravadas = []
        with mock.patch.object(crew_pesado, "gravar", lambda ficha: gravadas.append(dict(ficha))), \
                mock.patch.object(crew_pesado, "minha_vez", side_effect=InterruptedError):
            self.assertRaises(InterruptedError, crew_pesado.rodar, ["x"], "normal", 3, 5)
        self.assertEqual(gravadas[0]["limite"], 3)

    def test_normal_nao_passa_o_dono(self):
        self.rodando(3)
        dono = self.ficha("dono", 10, limite=3)
        crew_pesado.gravar({**dono, "prioridade": "dono"})
        self.assertFalse(crew_pesado.minha_vez(self.ficha("normal", 11, limite=4), 4, 5))

    def test_dono_que_cabe_passa_outro_dono_que_nao_cabe(self):
        self.rodando(3)
        primeira = self.ficha("primeira", 10, limite=3)
        segunda = {**self.ficha("segunda", 11, limite=4), "prioridade": "dono"}
        crew_pesado.gravar({**primeira, "prioridade": "dono"})
        crew_pesado.gravar(segunda)
        self.assertTrue(crew_pesado.minha_vez(segunda, 4, 5))

    def ultrapassada(self, nome):
        with open(os.path.join(crew_pesado.pasta(), nome + ".json"), encoding="utf-8") as f:
            return json.load(f).get("ultrapassada", 0)

    def test_sonda_em_vao_nao_gasta_passagem(self):
        self.rodando(4)
        self.ficha("primeira", 10, limite=3)
        segunda = self.ficha("segunda", 11, limite=4)
        for _ in range(3):
            self.assertFalse(crew_pesado.minha_vez(segunda, 4, 5))
        self.assertEqual(self.ultrapassada("primeira"), 0)
        self.terminar("roda0")
        self.assertTrue(crew_pesado.minha_vez(segunda, 4, 5))

    def test_a_passagem_conta_para_todos_os_da_frente(self):
        self.rodando(3)
        self.ficha("a", 10, limite=3)
        self.ficha("b", 11, limite=2)
        self.assertTrue(crew_pesado.minha_vez(self.ficha("c", 12, limite=4), 4, 5))
        self.assertEqual([self.ultrapassada("a"), self.ultrapassada("b")], [1, 1])

    def test_olha_e_entra_com_a_trava_na_mao(self):
        ficha = self.ficha("a", 10, limite=1)
        passos = []

        def trancado(nome, original):
            def passo(*args):
                with open(os.path.join(crew_pesado.pasta(), "vez.json.lock"), "a+b") as outra:
                    self.assertFalse(crew_fila.tentar_travar(outra), nome)
                passos.append(nome)
                return original(*args)
            return mock.patch.object(crew_pesado, nome, passo)
        with trancado("fichas", crew_pesado.fichas), trancado("gravar", crew_pesado.gravar):
            self.assertTrue(crew_pesado.minha_vez(ficha, 1, 5))
        self.assertEqual(passos, ["fichas", "gravar"])


if __name__ == "__main__":
    unittest.main()
