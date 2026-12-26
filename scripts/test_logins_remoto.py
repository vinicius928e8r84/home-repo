import datetime
import json
import os
import subprocess
import sys
import time
import unittest

from scripts import test_crew_remote
from scripts.crew_pasta import ambiente_isolado, pasta_temporaria

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CREW = os.path.join(RAIZ, "scripts", "crew.py")
SSH_GRAVADOR = """#!/bin/sh
dir="$(dirname "$0")"
n=$(ls "$dir"/chamada-*.stdin 2>/dev/null | wc -l)
echo "$@" > "$dir/chamada-$n.args"
cat > "$dir/chamada-$n.stdin"
if [ -f "$dir/fora" ]; then echo "ssh: Connection timed out" >&2; exit 255; fi
echo '{"ok": true}'
"""
GH_QUE_FALHA = "#!/bin/sh\nexit 1\n"
JA_EXISTE = "já existe: "
HERDR_DO_CHIEF = """#!/bin/sh
echo '{"result": {"pane": {"pane_id": "w1:p1"}}}'
"""
VIGIA_ATE_A_BUSCA = """
import importlib.util, sys, types

spec = importlib.util.spec_from_file_location("crew", sys.argv[1])
crew = importlib.util.module_from_spec(spec)
spec.loader.exec_module(crew)


class Buscou(BaseException):
    pass


batidas = []


def bater(_):
    batidas.append(1)
    if len(batidas) == 2:
        raise Buscou


try:
    crew.watch_loop(types.SimpleNamespace(chief="w1:p1", every=0, stall=20, unstarted=10, rounds=1), bater, lambda: None)
except Buscou:
    sys.exit(0)
sys.exit("o Vigia saiu antes de buscar nas máquinas")
"""


def gravar_estado_de_logins(pasta):
    with open(os.path.join(RAIZ, "config", "logins.json"), encoding="utf-8") as f:
        itens = json.load(f)["itens"]
    achados = {}
    for item in itens:
        chave = "sessao:" + item["dominio"] if item["tipo"] == "sessao" else "segredo:%s/%s/%s" % (item["repo"], item["environment"], item["nome"])
        rotulo = item.get("dominio") or item["nome"]
        achados[chave] = dict(estado="ok", rotulo=rotulo, onde="%s no cofre de teste" % rotulo)
    os.makedirs(pasta, exist_ok=True)
    with open(os.path.join(pasta, "_logins.json"), "w", encoding="utf-8") as f:
        json.dump(dict(em=datetime.datetime.now().astimezone().isoformat(timespec="seconds"), itens=achados), f)
    with open(os.path.join(pasta, "_atraso.json"), "w", encoding="utf-8") as f:
        json.dump(dict(t=time.time(), abertas=[], avisadas=[]), f)


def gravar_executavel(pasta, nome, texto):
    caminho = os.path.join(pasta, nome)
    with open(caminho, "w", encoding="utf-8", newline="\n") as f:
        f.write(texto)
    os.chmod(caminho, 0o755)


@unittest.skipIf(os.name == "nt", "os falsos são scripts de shell")
class ComoOWorkerDeOutraMaquinaPergunta(unittest.TestCase):
    montar_o_host, crew, spawn, herdr_log = (test_crew_remote.RemoteCrewTest.__dict__[nome] for nome in ("setUp", "crew", "spawn", "herdr_log"))

    def setUp(self):
        self.montar_o_host()
        self.falsos = os.path.join(self.tmp, "falsos")
        os.makedirs(self.falsos)
        gravar_executavel(self.falsos, "gh", GH_QUE_FALHA)
        gravar_executavel(self.falsos, "herdr", HERDR_DO_CHIEF)
        self.env["PATH"] = self.falsos + os.pathsep + self.env["PATH"]
        gravar_estado_de_logins(self.state)
        self.spawn()
        self.remoto = self.vps + "/crew-state/home-toy"

    def perguntar_pelo_ask_py(self, pergunta, *extra, para="dono"):
        return subprocess.run([sys.executable, self.remoto + "/ask.py", pergunta, "--recommend", "sim", "--para", para, *extra],
                              capture_output=True, text=True, encoding="utf-8", env=dict(self.env, CREW_STATE_FILE=self.remoto + "/state.json"))

    def volta_do_vigia(self):
        saida = subprocess.run([sys.executable, "-c", VIGIA_ATE_A_BUSCA, CREW], env=dict(self.env, HERDR_ENV="1"),
                               capture_output=True, text=True, encoding="utf-8", timeout=120)
        self.assertEqual(saida.returncode, 0, saida.stdout + saida.stderr)

    def sincronizar(self):
        self.volta_do_vigia()
        board, saida = self.crew("board", "--json")
        self.assertEqual(saida.returncode, 0, saida.stderr)
        self.assertFalse(os.path.exists(self.state + "/_logins.lock"), "o board abriu a conferência de verdade")
        return board

    def recusas_enviadas_ao_worker(self):
        return [e[3] for e in self.herdr_log() if e[:2] == ["pane", "send-text"] and "recusado" in e[3]]

    def test_pergunta_de_login_que_ja_existe_nao_vira_decisao_e_o_worker_e_avisado(self):
        pronto = self.perguntar_pelo_ask_py("Preciso do login do Cloudflare")
        self.assertEqual(json.loads(pronto.stdout)["ok"], True, pronto)
        board = self.sincronizar()
        self.assertEqual(board["decisions"], [])
        avisos = self.recusas_enviadas_ao_worker()
        self.assertEqual(len(avisos), 1, avisos)
        self.assertIn("Pedido recusado (Preciso do login do Cloudflare): " + JA_EXISTE, avisos[0])
        self.assertIn("--login-mudou", avisos[0])
        self.sincronizar()
        self.assertEqual(len(self.recusas_enviadas_ao_worker()), 1)

    def test_a_pergunta_de_outra_maquina_chega_pela_volta_do_vigia_e_nao_pelo_board(self):
        self.perguntar_pelo_ask_py("Qual banco usamos?")
        antes, _ = self.crew("board", "--json")
        self.assertEqual(antes["decisions"], [])
        self.assertEqual([d["question"] for d in self.sincronizar()["decisions"]], ["Qual banco usamos?"])

    def test_ask_py_aceita_login_mudou_e_o_motivo_chega_na_decisao(self):
        pronto = self.perguntar_pelo_ask_py("Preciso do login do Cloudflare", "--login-mudou", "o dono trocou a senha ontem")
        self.assertEqual(json.loads(pronto.stdout)["ok"], True, pronto)
        board = self.sincronizar()
        self.assertEqual([(d["question"], d["login_mudou"]) for d in board["decisions"]], [("Preciso do login do Cloudflare", "o dono trocou a senha ontem")])
        self.assertEqual(self.recusas_enviadas_ao_worker(), [])

    def test_ask_py_recusa_login_mudou_sem_motivo_ou_fora_do_para_dono(self):
        for extra in (("--login-mudou", ""), ("--login-mudou", "   ")):
            pronto = self.perguntar_pelo_ask_py("Preciso do login do Cloudflare", *extra)
            self.assertNotEqual(pronto.returncode, 0)
            self.assertIn("--login-mudou needs --para dono and the reason", pronto.stderr)
        pronto = self.perguntar_pelo_ask_py("qual?", "--login-mudou", "x", para="chief")
        self.assertNotEqual(pronto.returncode, 0)
        self.assertFalse(os.path.exists(self.remoto + "/asks.jsonl"))

    def test_pergunta_sem_login_e_pergunta_ao_chief_passam_pelo_ask_py(self):
        self.perguntar_pelo_ask_py("Posso publicar no Cloudflare agora?")
        self.perguntar_pelo_ask_py("Me passe o login do Cloudflare?", para="chief")
        board = self.sincronizar()
        self.assertEqual([d["question"] for d in board["decisions"]], ["Posso publicar no Cloudflare agora?"])
        self.assertEqual([q["question"] for q in board["questions"]], ["Me passe o login do Cloudflare?"])
        self.assertEqual(self.recusas_enviadas_ao_worker(), [])

    def test_a_pergunta_barrada_nao_trava_a_seguinte_do_mesmo_worker(self):
        self.perguntar_pelo_ask_py("Me passe a senha do AnkiWeb")
        self.perguntar_pelo_ask_py("Qual banco usamos?")
        board = self.sincronizar()
        self.assertEqual([d["question"] for d in board["decisions"]], ["Qual banco usamos?"])
        with open(self.state + "/home-toy/asks.seen", encoding="utf-8") as f:
            self.assertEqual(f.read(), "2")


@unittest.skipIf(os.name == "nt", "os falsos são scripts de shell")
class ComoAMaquinaEmpurraPedidos(unittest.TestCase):
    def setUp(self):
        ambiente_isolado(self)
        self.tmp = pasta_temporaria(self, "logins-pedidos-")
        self.estado = os.path.join(self.tmp, "estado")
        self.falsos = os.path.join(self.tmp, "falsos")
        os.makedirs(self.falsos)
        gravar_executavel(self.falsos, "ssh", SSH_GRAVADOR)
        gravar_executavel(self.falsos, "gh", GH_QUE_FALHA)
        gravar_estado_de_logins(self.estado)
        self.env = dict(os.environ, CREW_STATE_DIR=self.estado, CREW_CHIEF_AQUI="1", PATH=self.falsos + os.pathsep + os.environ["PATH"],
                        CREW_FROTA=json.dumps(dict(pc=dict(ssh="pc-falso", crew="crew-falso"))))

    def pedido(self, id, question, **extra):
        return dict(dict(id=id, para="dono", worker="pc-job", repo="home", question=question, recommend="sim", status="open"), **extra)

    def empurrar(self, *pedidos):
        pacote = dict(maquina="pc", desde=0, total=0, eventos=[], abertos=[], workers={}, pedidos=list(pedidos))
        feito = subprocess.run([sys.executable, "-I", CREW, "receber", "pc"], input=json.dumps(pacote), env=self.env, capture_output=True, text=True, encoding="utf-8", timeout=120)
        self.assertEqual(json.loads(feito.stdout)["ok"], True, feito)

    def decisoes(self):
        caminho = os.path.join(self.estado, "decisions.jsonl")
        if not os.path.exists(caminho):
            return []
        with open(caminho, encoding="utf-8") as f:
            return [json.loads(linha) for linha in f]

    def chamadas(self):
        saida = []
        for nome in sorted(n for n in os.listdir(self.falsos) if n.endswith(".stdin")):
            with open(os.path.join(self.falsos, nome), encoding="utf-8") as f:
                saida.append(json.load(f)["argv"])
        return saida

    def mapa(self):
        with open(os.path.join(self.estado, "_maquinas", "pc", "pedidos.json"), encoding="utf-8") as f:
            return json.load(f)

    def perguntar_aqui(self, pergunta, *extra):
        feito = subprocess.run([sys.executable, "-I", CREW, "ask", pergunta, "--recommend", "sim", "--para", "dono", "--repo", "home", *extra],
                               env=self.env, capture_output=True, text=True, encoding="utf-8", timeout=120)
        return json.loads(feito.stdout), feito

    def test_ask_do_proprio_chief_barra_e_aceita_login_mudou(self):
        resposta, feito = self.perguntar_aqui("Preciso do login do Cloudflare")
        self.assertEqual((feito.returncode, resposta["ok"]), (1, False), feito)
        self.assertTrue(resposta["error"].startswith(JA_EXISTE), resposta)
        self.assertEqual(self.decisoes(), [])
        resposta, feito = self.perguntar_aqui("Preciso do login do Cloudflare", "--login-mudou", "o dono trocou a senha ontem")
        self.assertEqual((feito.returncode, resposta["ok"]), (0, True), feito)
        self.assertEqual([d["login_mudou"] for d in self.decisoes()], ["o dono trocou a senha ontem"])
        resposta, feito = self.perguntar_aqui("Preciso do login do Cloudflare", "--login-mudou", " ")
        self.assertEqual((feito.returncode, resposta["ok"]), (1, False), feito)
        self.assertIn("--login-mudou pede o motivo", resposta["error"])

    def test_ask_do_chief_pega_o_segredo_pelo_nome_e_o_token_por_favor_e_deixa_passar_o_consumo_de_tokens(self):
        for texto in ("Me passe o segredo CLOUDFLARE_API_TOKEN", "Preciso do token por favor: o do Cloudflare"):
            resposta, feito = self.perguntar_aqui(texto)
            self.assertEqual((feito.returncode, resposta["ok"]), (1, False), (texto, feito))
            self.assertTrue(resposta["error"].startswith(JA_EXISTE), resposta)
        for texto in ("Quantos tokens o Nova AI gasta por pergunta?", "O Anki aceita chaves duplicadas no deck?"):
            resposta, feito = self.perguntar_aqui(texto)
            self.assertEqual((feito.returncode, resposta["ok"]), (0, True), (texto, feito))
        self.assertEqual(len(self.decisoes()), 2)

    def test_pedido_de_login_que_ja_existe_nao_vira_decisao_e_a_maquina_recebe_a_recusa(self):
        self.empurrar(self.pedido("D4", "Preciso do login do Cloudflare"))
        self.assertEqual(self.decisoes(), [])
        (argv,) = self.chamadas()
        self.assertEqual(argv[:3], ["answer", "--", "D4"])
        self.assertTrue(argv[3].startswith("Pedido recusado: " + JA_EXISTE), argv)
        self.assertIn("--login-mudou", argv[3])
        self.assertEqual(self.mapa(), dict(D4="recusado"))
        with open(os.path.join(self.falsos, "chamada-0.args"), encoding="utf-8") as f:
            argumentos = f.read()
        self.assertIn("pc-falso", argumentos)
        self.assertNotIn("windows-pc", argumentos)

    def test_o_mesmo_pedido_barrado_nao_repete_a_recusa(self):
        for _ in range(3):
            self.empurrar(self.pedido("D4", "Preciso do login do Cloudflare"))
        self.assertEqual(len(self.chamadas()), 1)
        self.assertEqual(self.decisoes(), [])

    def test_pedido_com_login_mudou_entra_com_o_motivo(self):
        self.empurrar(self.pedido("D4", "Preciso do login do Cloudflare", login_mudou="o dono trocou a senha ontem"))
        (decisao,) = self.decisoes()
        self.assertEqual((decisao["question"], decisao["login_mudou"]), ("[pc] Preciso do login do Cloudflare", "o dono trocou a senha ontem"))
        self.assertEqual(self.chamadas(), [])

    def test_pedido_comum_e_pergunta_ao_chief_entram_sem_recusa(self):
        self.empurrar(self.pedido("D4", "Posso publicar no Cloudflare agora?"), self.pedido("P1", "Me passe o login do Cloudflare?", para="chief"))
        self.assertEqual(sorted(d["question"] for d in self.decisoes()), ["[pc] Me passe o login do Cloudflare?", "[pc] Posso publicar no Cloudflare agora?"])
        self.assertEqual(self.chamadas(), [])

    def test_pedido_barrado_nao_atrapalha_o_seguinte_no_mesmo_pacote(self):
        self.empurrar(self.pedido("D4", "Me passe a senha do AnkiWeb"), self.pedido("D5", "Qual banco usamos?"))
        self.assertEqual([d["question"] for d in self.decisoes()], ["[pc] Qual banco usamos?"])
        self.assertEqual(len(self.chamadas()), 1)

    def test_maquina_fora_do_ar_nao_perde_a_recusa_e_tenta_no_pacote_seguinte(self):
        with open(os.path.join(self.falsos, "fora"), "w"):
            pass
        self.empurrar(self.pedido("D4", "Preciso do login do Cloudflare"))
        self.assertEqual(self.decisoes(), [])
        self.assertEqual(len(self.chamadas()), 1)
        os.remove(os.path.join(self.falsos, "fora"))
        self.empurrar(self.pedido("D4", "Preciso do login do Cloudflare"))
        self.assertEqual(len(self.chamadas()), 2)
        self.assertEqual(self.mapa(), dict(D4="recusado"))
        self.assertEqual(self.decisoes(), [])

    def test_pedido_com_texto_ou_motivo_fora_do_formato_nao_derruba_o_pacote(self):
        self.empurrar(self.pedido("D4", 42, login_mudou=7), self.pedido("D5", "Qual banco usamos?"))
        self.assertEqual(len(self.decisoes()), 2)


if __name__ == "__main__":
    unittest.main()
