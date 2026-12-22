import json
import os
import subprocess
import sys
import threading
import unittest

from scripts.test_crew_dono import CREW, DonoCase

JUNTOS = 10


class IdsDeChamadasSimultaneas(DonoCase):
    def rodar_juntos(self, args):
        processos = [subprocess.Popen([sys.executable, "-I", CREW, *args(i)], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8")
                     for i in range(JUNTOS)]
        saidas = [p.communicate(timeout=60) + (p.returncode,) for p in processos]
        for _, erro, codigo in saidas:
            self.assertEqual(codigo, 0, erro)
        return [json.loads(saida)["id"] for saida, _, _ in saidas]

    def ids_gravados(self, nome):
        with open(os.path.join(self.state, nome), encoding="utf-8") as f:
            return [json.loads(linha)["id"] for linha in f if linha.strip()]

    def test_dez_ask_juntos_dao_dez_ids_e_a_mesa_mostra_as_dez_perguntas(self):
        ids = self.rodar_juntos(lambda i: ["ask", "pergunta %d" % i, "--recommend", "r", "--worker", "t-job"])
        self.assertEqual(len(set(ids)), JUNTOS)
        self.assertEqual(sorted(self.ids_gravados("decisions.jsonl")), sorted(ids))
        self.assertIn("## Perguntas ao chief (%d)" % JUNTOS, self.texto())

    def test_dez_dono_add_juntos_dao_dez_ids_e_a_mesa_mostra_os_dez_itens(self):
        ids = self.rodar_juntos(lambda i: ["dono", "add", "item %d" % i])
        self.assertEqual(len(set(ids)), JUNTOS)
        self.assertEqual(sorted(self.ids_gravados("dono.jsonl")), sorted(ids))
        self.assertIn("mais 5 (crew.py mesa --tudo)", self.secao())
        completa = subprocess.check_output([sys.executable, "-I", CREW, "mesa", "--tudo"], text=True, encoding="utf-8")
        for i in range(JUNTOS):
            self.assertIn("item %d." % i, completa)
        self.assertEqual(sorted("L%d" % n for n in range(1, JUNTOS + 1)), sorted(ids))


class TravaPresa(DonoCase):
    def segurar(self, caminho):
        fila = self.crew.module("crew_fila")
        fila.ESPERA_DA_TRAVA_SEGUNDOS = 0.3
        pronta, solta = threading.Event(), threading.Event()

        def segurar():
            with fila.trancar(caminho, "teste", "presa"):
                pronta.set()
                solta.wait(5)

        dono = threading.Thread(target=segurar)
        dono.start()
        self.addCleanup(dono.join)
        self.addCleanup(solta.set)
        self.assertTrue(pronta.wait(5))

    def test_ask_desiste_com_erro_claro_quando_a_trava_nao_solta(self):
        self.segurar(self.crew.DECISIONS)
        with self.assertRaises(self.crew.Fail) as erro:
            self.decisao()
        self.assertEqual(erro.exception.step, "ask")
        self.assertIn("tente de novo", erro.exception.error)

    def test_dono_add_desiste_com_erro_claro_quando_a_trava_nao_solta(self):
        self.segurar(os.path.join(self.state, "dono.jsonl"))
        with self.assertRaises(self.crew.Fail) as erro:
            self.dono("add", "rodar algo")
        self.assertEqual(erro.exception.step, "dono")
        self.assertIn("tente de novo", erro.exception.error)


if __name__ == "__main__":
    unittest.main()
