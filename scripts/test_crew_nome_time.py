import importlib.util
import io
import json
import os
import re
import shutil
import subprocess
import sys
import types
import unittest
from pathlib import Path
from unittest import mock

from scripts.crew_pasta import ambiente_isolado, apagar, pasta_temporaria
from scripts.test_crew_aviso import HARNESS as HARNESS_DO_AVISO
from scripts.test_crew_cota import HARNESS as HARNESS_DA_COTA, PONTE_SO_SEMANA

SCRIPTS = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(SCRIPTS)
EXTENSOES = os.path.join(ROOT, ".pi", "extensions")
NODE = shutil.which("node")
LEITURA = re.compile(r'environ(?:\.get\(|\[)"CREW_([A-Z_]+)"|process\.env\.CREW_([A-Z_]+)|\$\{CREW_([A-Z_]+)')

HARNESS_DO_ESTADO = """
const { pathToFileURL } = await import("node:url");
const handlers = {};
const { default: extension } = await import(pathToFileURL(process.argv[1]).href);
extension({ on: (name, fn) => { handlers[name] = fn; } });
await handlers.session_start({}, { cwd: process.argv[2], sessionManager: { getSessionId: () => "home-x" } });
await handlers.session_shutdown();
"""


def carregar_crew():
    spec = importlib.util.spec_from_file_location("crew_do_time", os.path.join(SCRIPTS, "crew.py"))
    crew = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(crew)
    return crew


def codigo(pastas):
    for pasta, extensoes in pastas:
        for arquivo in sorted(os.listdir(pasta)):
            if arquivo.endswith(extensoes) and not arquivo.startswith("test_"):
                yield arquivo, Path(pasta, arquivo).read_text(encoding="utf-8")


def lidas_no_codigo():
    pastas = [(SCRIPTS, (".py", ".sh")), (EXTENSOES, (".ts",)), (os.path.join(EXTENSOES, "lib"), (".ts",))]
    return {nome for _, texto in codigo(pastas) for achado in LEITURA.findall(texto) for nome in achado if nome}


class AmbienteDoTime(unittest.TestCase):
    def setUp(self):
        self.tmp = pasta_temporaria(self, "crew-time-")
        ambiente_isolado(self)

    def test_o_nome_time_vale_mais_que_o_nome_crew(self):
        os.environ.update(TIME_STATE_DIR=os.path.join(self.tmp, "time"), CREW_STATE_DIR=os.path.join(self.tmp, "crew"))
        crew = carregar_crew()
        self.assertEqual(crew.STATE, os.path.join(self.tmp, "time"))
        self.assertEqual(os.environ["CREW_STATE_DIR"], os.path.join(self.tmp, "time"))

    def test_sem_o_nome_time_vale_o_nome_crew(self):
        os.environ["CREW_STATE_DIR"] = os.path.join(self.tmp, "crew")
        self.assertEqual(carregar_crew().STATE, os.path.join(self.tmp, "crew"))

    def test_cada_variavel_que_o_codigo_le_tem_o_nome_time(self):
        crew = carregar_crew()
        self.assertEqual(lidas_no_codigo() - set(crew.AMBIENTE), set())
        for nome in crew.AMBIENTE:
            os.environ["TIME_" + nome] = "v-" + nome
        crew.ler_o_time(os.environ)
        self.assertEqual({nome: os.environ["CREW_" + nome] for nome in crew.AMBIENTE}, {nome: "v-" + nome for nome in crew.AMBIENTE})

    def test_o_isolamento_dos_testes_tira_tambem_o_nome_time(self):
        os.environ["TIME_STATE_DIR"] = self.tmp
        ambiente_isolado(self)
        self.assertFalse("TIME_STATE_DIR" in os.environ)

    def test_o_drill_nao_herda_o_nome_time(self):
        os.environ["TIME_STATE_DIR"] = self.tmp
        drill = carregar_crew().module("crew_drill").Drill("x/y:low")
        self.addCleanup(apagar, drill.pasta)
        self.assertFalse("TIME_STATE_DIR" in drill.env)


class SuiteNoPainelDeUmWorkerNovo(unittest.TestCase):
    def test_os_testes_que_abrem_processos_ignoram_as_time_do_painel(self):
        alvo = pasta_temporaria(self, "crew-time-alvo-")
        herdado = {"TIME_" + nome: os.path.join(alvo, nome) for nome in ("STATE_FILE", "STATE_DIR", "REPOS", "HERDR_BIN", "CHIEF_DIR", "HOME")}
        herdado.update(TIME_AGENT_NAME="alvo", TIME_CHIEF_EM="alvo", TIME_CHIEF_CREW="false", TIME_HERDR_SESSION="alvo")
        modulos = ["scripts." + nome for nome in ("test_crew_aviso", "test_crew_chief_estado", "test_crew_cota", "test_crew_painel", "test_crew_sinais",
                                                  "test_crew_frentes", "test_crew_retomada")]
        feito = subprocess.run([sys.executable, "-m", "unittest", *modulos], cwd=ROOT, env=dict(os.environ, **herdado), capture_output=True, text=True,
                               encoding="utf-8", timeout=600)
        self.assertEqual(feito.returncode, 0, feito.stderr[-3000:])
        self.assertEqual(os.listdir(alvo), [])


class PassaOsDois(unittest.TestCase):
    def setUp(self):
        self.tmp = pasta_temporaria(self, "crew-time-")
        ambiente_isolado(self)
        os.environ.update(CREW_STATE_DIR=os.path.join(self.tmp, "state"), CREW_REPOS=os.path.join(self.tmp, "repos.json"))
        os.makedirs(os.environ["CREW_STATE_DIR"])
        self.crew = carregar_crew()

    def ambiente_passado(self, args):
        return dict(args[i + 1].split("=", 1) for i, v in enumerate(args) if v == "--env")

    def test_o_ambiente_repassado_leva_os_dois_nomes(self):
        passado = self.ambiente_passado(self.crew.passthrough())
        for nome in ("STATE_DIR", "REPOS"):
            self.assertEqual(passado["TIME_" + nome], passado["CREW_" + nome])

    def test_o_painel_do_worker_recebe_os_dois_nomes(self):
        chamadas = []
        self.crew.herdr = lambda *args: chamadas.append(args) or {"result": {"pane": {"pane_id": "w9:p1"}}}
        self.crew.crew_workspace = lambda: "w9"
        arquivo = os.path.join(self.tmp, "home-x", "state.json")
        os.makedirs(os.path.join(self.crew.STATE, "home-x"))
        meta = dict(name="home-x", worktree=self.tmp, state_file=arquivo)
        self.crew.module("crew_retomada").abrir_painel(meta, "pi")
        passado = self.ambiente_passado(chamadas[0])
        self.assertEqual((passado["TIME_STATE_FILE"], passado["TIME_AGENT_NAME"]), (arquivo, "home-x"))
        self.assertEqual((passado["CREW_STATE_FILE"], passado["CREW_AGENT_NAME"]), (arquivo, "home-x"))

    def test_o_pedido_que_vem_da_vps_roda_com_os_dois_nomes(self):
        frota, vistos = self.crew.module("crew_frota"), {}

        def rodar(argv, env=None, **_):
            vistos.update(env=env)
            return subprocess.CompletedProcess(argv, 0, '{"ok": true}', "")
        with mock.patch("sys.stdin", io.StringIO(json.dumps({"argv": ["tell", "pc-job", "oi"]}))), mock.patch.object(frota.subprocess, "run", rodar):
            frota.pela_vps(types.SimpleNamespace())
        for nome, valor in (("CHIEF_EM", "vps"), ("HERDR_SESSION", "crew")):
            self.assertEqual((vistos["env"]["TIME_" + nome], vistos["env"]["CREW_" + nome]), (valor, valor))

    def test_a_pergunta_do_worker_remoto_acha_o_arquivo_pelo_nome_time(self):
        arquivo = os.path.join(self.tmp, "w", "state.json")
        os.makedirs(os.path.dirname(arquivo))
        script = os.path.join(self.tmp, "ask.py")
        with open(script, "w", encoding="utf-8") as f:
            f.write(self.crew.module("crew_remote").ASK_SCRIPT)
        env = {k: v for k, v in os.environ.items() if not k.startswith("CREW_")}
        feito = subprocess.run([sys.executable, "-I", script, "pergunta", "--recommend", "r"], env=dict(env, TIME_STATE_FILE=arquivo),
                               capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(feito.returncode, 0, feito.stdout + feito.stderr)
        self.assertTrue(os.path.exists(os.path.join(self.tmp, "w", "asks.jsonl")))


@unittest.skipUnless(NODE, "node não está instalado")
class ExtensoesComONomeTime(unittest.TestCase):
    def setUp(self):
        self.tmp = pasta_temporaria(self, "crew-time-")
        self.env = {k: v for k, v in os.environ.items() if not k.startswith(("CREW_", "TIME_", "HERDR_"))}

    def node(self, codigo, args, env):
        feito = subprocess.run([NODE, "--input-type=module", "-e", codigo, *args], env=env, capture_output=True, text=True, encoding="utf-8", timeout=60, cwd=self.tmp)
        self.assertEqual(feito.returncode, 0, feito.stderr)
        return feito.stdout

    def test_o_worker_grava_o_estado_no_arquivo_do_nome_time(self):
        arquivo = os.path.join(self.tmp, "state.json")
        self.node(HARNESS_DO_ESTADO, [os.path.join(EXTENSOES, "crew-state.ts"), self.tmp], dict(self.env, TIME_STATE_FILE=arquivo, TIME_AGENT_NAME="home-x"))
        with open(arquivo, encoding="utf-8") as f:
            self.assertEqual(json.load(f)["state"], "gone")

    def aviso(self, linhas, **env):
        caixa = os.path.join(self.tmp, "time", "_chief", "chief.inbox")
        args = [os.path.join(EXTENSOES, "crew-aviso.ts"), caixa, json.dumps(linhas), "0", "600", ROOT, "chief", ""]
        env = dict(self.env, HERDR_ENV="1", HERDR_PANE_ID="w3:p3", TIME_STATE_DIR=os.path.join(self.tmp, "time"), CREW_STATE_DIR=os.path.join(self.tmp, "crew"),
                   TIME_AVISO_MS="30", **env)
        return json.loads(self.node(HARNESS_DO_AVISO, args, env).strip().splitlines()[-1])

    def test_o_chief_le_a_caixa_da_pasta_do_nome_time_e_o_aviso_tem_o_tipo_time(self):
        saida = self.aviso(["[time] erro: a"])
        self.assertEqual(saida["sent"][0][0], dict(customType="time", display=False, content="[time] erro: a"))

    def test_o_worker_com_o_nome_time_nao_le_a_caixa_do_chief(self):
        saida = self.aviso(["[time] erro: a"], TIME_STATE_FILE=os.path.join(self.tmp, "state.json"))
        self.assertEqual((saida["sent"], saida["left"]), ([], "[time] erro: a\n"))

    def test_a_cota_vai_para_a_pasta_do_nome_time(self):
        env = dict(self.env, EXTENSION=os.path.join(EXTENSOES, "crew-cota.ts"), PI_CWD=self.tmp, TIME_STATE_DIR=os.path.join(self.tmp, "time"),
                   RESPOSTAS=json.dumps([PONTE_SO_SEMANA]))
        self.node(HARNESS_DA_COTA, [], env)
        self.assertTrue(os.path.exists(os.path.join(self.tmp, "time", "_cota.json")))


class MensagensDoTime(unittest.TestCase):
    def setUp(self):
        self.tmp = pasta_temporaria(self, "crew-time-")
        ambiente_isolado(self)
        os.environ["CREW_STATE_DIR"] = self.tmp
        self.crew = carregar_crew()

    def test_o_drill_do_chief_reconhece_a_resposta_nas_duas_formas(self):
        chief = self.crew.module("crew_drill_chief")
        ensaio = chief.Prova.__new__(chief.Prova)
        linhas = [dict(type="custom_message", customType=tipo, content="[%s] marca %s\n[%s] outro" % (tipo, chief.PERGUNTA, tipo)) for tipo in ("crew", "time")]
        ensaio.conversa = lambda: "\n".join(json.dumps(linha) for linha in linhas)
        self.assertEqual(ensaio.chegou("marca"), ["marca %s" % chief.PERGUNTA] * 2)

    def test_o_aviso_automatico_do_vigia_vem_com_o_prefixo_time(self):
        ditos = []
        self.crew.tell_chief = lambda painel, texto, chefe="chief": ditos.append(texto)
        self.crew.module("crew_vigia").avisar("w3:p3", ["erro: a"])
        self.assertTrue(ditos[0].startswith("[time] aviso automático"), ditos)

    def test_o_aviso_do_worker_ao_chief_vem_com_o_prefixo_time(self):
        conversa, ditos = self.crew.module("crew_conversa"), []
        conversa.chief_pane = lambda: "w3:p3"
        conversa.wake = lambda texto, chefe="chief": ditos.append(texto) or True
        conversa.notice("home-x", "terminei")
        self.assertEqual(ditos, ["[time] home-x avisa o chief: terminei"])

    def test_a_volta_do_chief_vem_com_o_prefixo_time(self):
        self.assertTrue(self.crew.module("crew_chief").mensagem_de_volta({}, "disco").startswith("[time] Retomada: "))

    def test_nenhum_aviso_sai_mais_com_o_prefixo_crew(self):
        pastas = [(SCRIPTS, (".py",)), (EXTENSOES, (".ts",))]
        antigos = [arquivo for arquivo, texto in codigo(pastas) if arquivo != "crew_drill_chief.py" and re.search(r'["`]\[crew\] ', texto)]
        self.assertEqual(antigos, [])
