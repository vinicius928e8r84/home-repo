import contextlib
import io
import json
import os
import sys
import threading
import time
import types
import unittest

from scripts.test_crew import minutes_ago
from scripts.test_crew_vigia import VigiaCase

LIMITE = 5
VIVAS, MUDAS = ("pod-a", "pod-b"), ("pod-c", "pod-d")
SSH_FALSO = '''import json, os, sys, time

args = sys.argv[1:]
soltos = [a for i, a in enumerate(args) if a not in ("-o", "-n") and args[i - 1] != "-o"]
host, comando = soltos[0], " ".join(soltos[1:])
pasta = os.path.dirname(os.path.abspath(__file__))
with open(os.path.join(pasta, "ssh.log"), "a", encoding="utf-8") as f:
    f.write(json.dumps([host, comando[:60]]) + "\\n")
with open(os.path.join(pasta, "hosts.json"), encoding="utf-8") as f:
    respostas = json.load(f)
if host not in respostas:
    time.sleep(float(os.environ["FAKE_DEMORA"]))
    sys.exit(255)
if comando.startswith("python3 -"):
    print(json.dumps(respostas[host]))
elif "lavish" in comando:
    print("{}")
'''


class MaquinasFalsas(VigiaCase):
    def setUp(self):
        super().setUp()
        self.pasta_ssh = os.path.join(self.tmp, "ssh")
        os.makedirs(self.pasta_ssh)
        falso = os.path.join(self.pasta_ssh, "ssh_falso.py")
        with open(falso, "w", encoding="utf-8") as f:
            f.write(SSH_FALSO)
        os.environ.update(CREW_SSH=json.dumps([sys.executable, "-I", falso]), CREW_REMOTE_SYNC_TIMEOUT="1", FAKE_DEMORA="6")
        for host in VIVAS + MUDAS:
            self.worker_em(host)
        self.respondem(*VIVAS)

    def worker_em(self, host, numero=1):
        nome = "%s-%d" % (host, numero)
        self.add_worker(nome, "@%s:w1:p%d" % (host, numero), host=host, remote_dir="/estado/" + nome, turns=1)

    def respondem(self, *hosts, relatorio="**Resultado**: feito na maquina\n"):
        respostas = {h: {"/estado/%s-1" % h: dict(state=json.dumps(dict(state="idle", turns=2, at=minutes_ago(0))), report=relatorio)} for h in hosts}
        with open(os.path.join(self.pasta_ssh, "hosts.json"), "w", encoding="utf-8") as f:
            json.dump(respostas, f)

    def chamadas(self):
        caminho = os.path.join(self.pasta_ssh, "ssh.log")
        if not os.path.exists(caminho):
            return []
        with open(caminho, encoding="utf-8") as f:
            return [json.loads(linha) for linha in f]

    def mesa(self, **campos):
        saida = io.StringIO()
        with contextlib.redirect_stdout(saida):
            resultado = self.crew.cmd_mesa(types.SimpleNamespace(**dict(dict(json=False, frente=None, tudo=True), **campos)))
        return resultado or saida.getvalue()

    def linha_das_maquinas(self):
        return next(linha for linha in self.mesa().splitlines() if linha.startswith("Dados das máquinas"))

    def envelhecer(self, host, minutos):
        caminho = self.crew.module("crew_busca").arquivo(host)
        ficha = self.crew.file_state(caminho)
        self.crew.write_text(caminho, json.dumps(dict(ficha, at=minutes_ago(minutos))))


class MesaResponde(MaquinasFalsas):
    def test_cem_consultas_seguidas_com_duas_de_quatro_maquinas_mudas(self):
        self.crew.module("crew_frentes").gh_api = lambda caminho: self.fail("a Mesa foi ao GitHub")
        piores = 0
        for numero in range(100):
            inicio = time.monotonic()
            texto = self.mesa()
            piores = max(piores, time.monotonic() - inicio)
            self.assertLess(piores, LIMITE, "consulta %d" % (numero + 1))
        for host in VIVAS + MUDAS:
            self.assertIn(host, texto)
        self.assertEqual(self.chamadas(), [])

    def test_a_mesa_nao_abre_conexao_nem_para_as_paginas_lavish(self):
        os.environ["CREW_LAVISH_HOSTS"] = "pod-a"
        self.assertIn("pod-a", self.mesa())
        self.assertEqual(self.chamadas(), [])


class IdadeDoDado(MaquinasFalsas):
    def test_diz_a_idade_de_cada_maquina_e_quem_nao_respondeu(self):
        self.watch()
        self.envelhecer("pod-b", 12)
        linha = self.linha_das_maquinas()
        self.assertRegex(linha, r"pod-a lida há \d+ s")
        self.assertIn("pod-b lida há 12 min", linha)
        self.assertIn("pod-c sem resposta, nunca lida", linha)

    def test_maquina_que_emudece_guarda_o_ultimo_dado_e_a_idade_dele(self):
        self.watch()
        self.envelhecer("pod-a", 7)
        self.respondem("pod-b")
        self.watch()
        self.assertIn("pod-a sem resposta, dado de há 7 min", self.linha_das_maquinas())
        self.assertIn("feito na maquina", self.mesa())

    def test_o_json_traz_a_idade_e_o_erro(self):
        self.watch()
        maquinas = {m["host"]: m for m in self.mesa(json=True)["maquinas"]}
        self.assertLess(maquinas["pod-a"]["idade_s"], 60)
        self.assertIsNone(maquinas["pod-a"]["erro"])
        self.assertIsNone(maquinas["pod-c"]["idade_s"])
        self.assertIn("cannot reach pod-c: no answer in 1 s", maquinas["pod-c"]["erro"])

    def test_sem_maquina_alugada_nao_ha_linha(self):
        for host in VIVAS + MUDAS:
            os.remove(self.crew.meta_path("%s-1" % host))
        self.assertNotIn("Dados das máquinas", self.mesa())


class VigiaBusca(MaquinasFalsas):
    def test_a_busca_e_em_paralelo_e_tem_prazo(self):
        self.respondem()
        inicio = time.monotonic()
        self.crew.sync_remote()
        self.assertLess(time.monotonic() - inicio, 3)
        self.assertEqual({host for host, _ in self.chamadas()}, set(VIVAS + MUDAS))

    def test_quem_responde_e_gravado_sem_esperar_o_prazo_das_mudas(self):
        os.environ["CREW_REMOTE_SYNC_TIMEOUT"] = "3"
        relatorio = os.path.join(self.state, "pod-a-1", "report.md")
        busca = threading.Thread(target=self.crew.sync_remote)
        busca.start()
        self.addCleanup(busca.join)
        limite = time.monotonic() + 2
        while not os.path.exists(relatorio) and time.monotonic() < limite:
            time.sleep(0.05)
        self.assertTrue(os.path.exists(relatorio))
        self.assertTrue(busca.is_alive())

    def test_maquina_muda_nao_impede_o_dado_das_outras(self):
        self.watch()
        self.assertTrue(os.path.exists(os.path.join(self.state, "pod-a-1", "report.md")))
        revisar = {w["name"]: w["result"] for w in self.mesa(json=True)["review"]}
        self.assertEqual(revisar, {"pod-a-1": "feito na maquina", "pod-b-1": "feito na maquina"})

    def test_o_painel_que_o_vigia_viu_fechado_continua_fechado_na_mesa(self):
        self.crew.write_text(os.path.join(self.state, "pod-c-1", "watch.json"), json.dumps(dict(state="gone", turns=1)))
        self.assertIn("pod-c-1", [w["name"] for w in self.mesa(json=True)["trouble"]])

    def test_o_vigia_guarda_as_paginas_lavish_que_a_mesa_mostra(self):
        os.environ["CREW_LAVISH_HOSTS"] = "pod-a,pod-c"
        self.watch()
        self.assertIn("lavish", " ".join(comando for host, comando in self.chamadas() if host == "pod-a"))
        texto = self.mesa()
        self.assertNotIn("lavish de pod-a", texto)
        self.assertIn("não consegui ler as páginas lavish de pod-c", texto)


if __name__ == "__main__":
    unittest.main()
