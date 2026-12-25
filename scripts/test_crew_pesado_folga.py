import json
import os
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock

from scripts import crew_pesado
from scripts import crew_pesado_folga as folga
from scripts.pods import cerca
from scripts.test_crew_pesado import Crew, FakeFail


class Sempre:
    def __init__(self, cabe):
        self.resposta = cabe

    def cabe(self):
        return self.resposta


class FilaComFolga(unittest.TestCase):
    def setUp(self):
        pasta = tempfile.TemporaryDirectory()
        self.addCleanup(pasta.cleanup)
        self.pasta = pasta.name
        os.makedirs(os.path.join(self.pasta, "_pesado"))
        for patch in (mock.patch.object(crew_pesado, "crew", Crew(self.pasta)), mock.patch.object(crew_pesado, "Fail", FakeFail),
                      mock.patch.object(crew_pesado, "SONDA_SEGUNDOS", 0.02), mock.patch.object(crew_pesado, "memoria_livre_gib", lambda: 99),
                      mock.patch.object(crew_pesado, "envolver", lambda cmd, dono: cmd)):
            patch.start()
            self.addCleanup(patch.stop)

    def pela_linha(self, comando, maximo=None):
        with self.assertRaises(SystemExit) as saiu:
            crew_pesado.comando(mock.Mock(comando=["--", *comando], max=maximo, prioridade=None))
        return saiu.exception.code

    def ocupar(self, quantas, **campos):
        for n in range(quantas):
            crew_pesado.gravar(dict(id="r%d%s" % (n, sorted(campos)), pid=os.getpid(), em=n, estado="roda", prioridade="normal", **campos))

    def espera(self, nome="z", em=9):
        ficha = dict(id=nome, pid=os.getpid(), em=em, estado="espera", prioridade="normal")
        crew_pesado.gravar(ficha)
        return ficha

    def test_fila_cheia_com_nucleo_parado_abre_vaga_extra(self):
        self.ocupar(4)
        ficha = self.espera()
        self.assertTrue(crew_pesado.minha_vez(ficha, 4, 5, Sempre(True)))
        self.assertTrue(ficha["extra"])

    def test_sem_folga_medida_continua_esperando(self):
        self.ocupar(4)
        self.assertFalse(crew_pesado.minha_vez(self.espera(), 4, 5, Sempre(False)))

    def test_so_duas_vagas_extras(self):
        self.ocupar(4)
        self.ocupar(2, extra=True)
        self.assertFalse(crew_pesado.minha_vez(self.espera(), 4, 5, Sempre(True)))

    def test_extra_rodando_nao_toma_vaga_normal(self):
        self.ocupar(3)
        self.ocupar(2, extra=True)
        ficha = self.espera()
        self.assertTrue(crew_pesado.minha_vez(ficha, 4, 5, Sempre(False)))
        self.assertNotIn("extra", ficha)

    def test_quem_pediu_limite_proprio_conta_todas_e_nao_usa_extra(self):
        self.ocupar(1, extra=True)
        self.assertFalse(crew_pesado.minha_vez(self.espera(), 1, 5, None))

    def test_a_vaga_extra_respeita_a_ordem_da_fila(self):
        self.ocupar(4)
        self.espera("primeira", 5)
        self.assertFalse(crew_pesado.minha_vez(self.espera("segunda", 6), 4, 5, Sempre(True)))

    def test_o_comando_extra_roda_marcado_e_nos_nucleos_extras(self):
        self.ocupar(1)
        ver = [sys.executable, "-c", "import os,json; print(json.dumps([os.environ.get('CREW_PESADO_EXTRA'), sorted(os.sched_getaffinity(0))]))"]
        saida = os.path.join(self.pasta, "saida")
        ultimo = sorted(os.sched_getaffinity(0))[-1]
        with mock.patch.object(folga, "nucleos_extras", lambda: [ultimo]), mock.patch.object(folga, "Medidor", lambda: Sempre(True)), mock.patch.dict(os.environ, CREW_PESADO_MAX="1"):
            rc = self.pela_linha(["sh", "-c", '"$@" > ' + saida, "x", *ver])
        self.assertEqual(rc, 0)
        with open(saida, encoding="utf-8") as f:
            self.assertEqual(json.load(f), ["1", [ultimo]])
        with open(os.path.join(self.pasta, "_log", "pesado.jsonl"), encoding="utf-8") as f:
            self.assertTrue(json.loads(f.read())["extra"])

    def test_max_dado_na_linha_desliga_as_extras(self):
        for maximo, tem_medidor in ((None, True), (1, False)):
            with mock.patch.object(crew_pesado, "minha_vez", return_value=True) as vez:
                self.assertEqual(self.pela_linha(["true"], maximo), 0)
            self.assertEqual(vez.call_args.args[3] is not None, tem_medidor)


class Medida(unittest.TestCase):
    def setUp(self):
        pasta = tempfile.TemporaryDirectory()
        self.addCleanup(pasta.cleanup)
        self.pasta = pasta.name
        self.relogio = 100.0
        for patch in (mock.patch.object(folga, "CGROUP", self.pasta), mock.patch.object(folga, "todos_os_nucleos", lambda: list(range(16))),
                      mock.patch.object(folga.time, "time", lambda: self.relogio)):
            patch.start()
            self.addCleanup(patch.stop)

    def medida(self, nucleos, livre_gib, limite="32000000000"):
        medidor = folga.Medidor()
        respostas = []
        for passo in (0, 1):
            self.relogio = 100.0 + 5 * passo
            for nome, texto in (("memory.max", limite), ("memory.stat", "anon %d\nfile 1\n" % (32000000000 - livre_gib * 2 ** 30)),
                                ("cpu.stat", "usage_usec %d\nuser_usec 1\n" % (nucleos * 5e6 * passo))):
                with open(os.path.join(self.pasta, nome), "w", encoding="utf-8") as f:
                    f.write(texto)
            respostas.append(medidor.cabe())
        return respostas

    def test_so_cabe_depois_de_duas_leituras_com_nucleo_e_memoria(self):
        self.assertEqual(self.medida(9, 15), [False, True])

    def test_processador_cheio_ou_pouca_memoria_nao_cabe(self):
        self.assertEqual(self.medida(12.5, 15), [False, False])
        self.assertEqual(self.medida(9, 9), [False, False])

    def test_fora_de_um_pod_nada_muda(self):
        self.assertEqual(self.medida(1, 15, "max"), [False, False])
        os.remove(os.path.join(self.pasta, "memory.max"))
        self.assertFalse(folga.Medidor().cabe())

    def test_as_extras_ficam_fora_da_metade_das_pesadas(self):
        self.assertEqual(folga.nucleos_extras(), [12, 13, 14, 15])
        self.assertEqual(folga.nos_extras(["x"]), ["taskset", "-c", "12,13,14,15", "x"])


class CercaPoupaAsExtras(unittest.TestCase):
    def test_processo_de_vaga_extra_e_os_filhos_dele_ficam_fora_da_cerca(self):
        def abrir(**marcas):
            p = subprocess.Popen(["sh", "-c", "env -u CREW_PESADO_EXTRA sleep 20 & wait"], env={**os.environ, "CREW_AGENT_NAME": "teste-cerca", **marcas}, start_new_session=True)
            self.addCleanup(p.wait)
            self.addCleanup(os.killpg, p.pid, 9)
            return str(p.pid)
        normal, extra = abrir(), abrir(CREW_PESADO_EXTRA="1")
        for _ in range(100):
            if all(cerca.arvore([p]) - {p} for p in (normal,)) and len(filhos_de(extra)) == 1 and filhos_de(normal):
                break
            time.sleep(0.05)
        presos = cerca.arvore([normal, extra])
        self.assertTrue({normal, *filhos_de(normal)} <= presos)
        self.assertFalse({extra, *filhos_de(extra)} & presos)


def filhos_de(pid):
    return subprocess.run(["pgrep", "-P", pid], capture_output=True, text=True, check=False).stdout.split()


class ExtraDeVerdade(unittest.TestCase):
    def test_a_quinta_rodada_comeca_antes_de_as_quatro_acabarem(self):
        with tempfile.TemporaryDirectory() as pasta, mock.patch.object(crew_pesado, "crew", Crew(pasta)), mock.patch.object(crew_pesado, "SONDA_SEGUNDOS", 0.02), \
                mock.patch.object(crew_pesado, "memoria_livre_gib", lambda: 99), mock.patch.object(crew_pesado, "envolver", lambda cmd, dono: cmd), \
                mock.patch.object(folga, "Medidor", lambda: Sempre(True)), mock.patch.object(folga, "nos_extras", lambda cmd: cmd):
            longas = [threading.Thread(target=crew_pesado.rodar, args=(["sleep", "3"], "normal", 4, 5)) for _ in range(4)]
            for t in longas:
                t.start()
            time.sleep(0.8)
            crew_pesado.rodar_na_vez(["true"], "normal", lambda ficha: crew_pesado.minha_vez(ficha, 4, 5, folga.Medidor()))
            self.assertTrue(all(t.is_alive() for t in longas))
            for t in longas:
                t.join()
