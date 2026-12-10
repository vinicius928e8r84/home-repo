import json
import os
import types
import unittest

from scripts.test_crew import CrewCase
from scripts.test_crew_recursos import pc, vps

VERSAO_DO_PI = "1.6.0"
VERSAO_DO_LAVISH = "0.1.99"


class DoctorCase(CrewCase):
    def setUp(self):
        super().setUp()
        self.doctor = self.crew.module("time_doctor")
        self.recursos = self.crew.module("time_recursos")
        self.maquina = "vps"
        self.leituras = dict(pc=pc(8000, 10, 1, 100), vps=vps())
        self.recursos.aqui = lambda: self.maquina
        self.recursos.ler = lambda maquina: self.leituras[maquina]
        self.fora = set()
        self.chamadas = []
        self.crew.module("time_remote").ssh = self.ssh
        self.config = os.path.join(self.tmp, "herdr.toml")
        self.escrever(self.config, "[session]\nresume_agents_on_restore = false\n")
        os.environ["HERDR_CONFIG_PATH"] = self.config
        self.ponte = os.path.join(self.tmp, "npm", "node_modules", "pi-claude-bridge")
        self.escrever(os.path.join(self.ponte, "package.json"), json.dumps(dict(name="pi-claude-bridge", version="0.13.3")))
        self.bin = self.pasta_com("bin", "lavish-axi", "pi")
        os.environ["PATH"] = self.bin
        self.versoes = {"lavish-axi": VERSAO_DO_LAVISH, "pi": VERSAO_DO_PI}
        self.pacotes = "User packages:\n  npm:pi-claude-bridge\n    %s\n" % self.ponte
        self.doctor.rodar = self.rodar

    def escrever(self, caminho, texto):
        os.makedirs(os.path.dirname(caminho), exist_ok=True)
        with open(caminho, "w", encoding="utf-8") as f:
            f.write(texto)

    def pasta_com(self, nome, *programas):
        pasta = os.path.join(self.tmp, nome)
        for programa in programas:
            caminho = os.path.join(pasta, programa + (".cmd" if os.name == "nt" else ""))
            self.escrever(caminho, "")
            os.chmod(caminho, 0o755)
        return pasta

    def ssh(self, host, comando, step="remote", stdin=None):
        self.chamadas.append((host, comando))
        alvo = comando.split()[-2] if comando.startswith("ssh ") else host
        if alvo in self.fora:
            raise self.crew.Fail("ssh", "cannot reach %s: ssh exit 255" % alvo)
        return ""

    def rodar(self, argv):
        programa = os.path.splitext(os.path.basename(argv[0]))[0]
        if argv[1:] == ["list"]:
            return self.pacotes
        return "aviso qualquer\n%s\n" % self.versoes[programa]

    def rodar_doctor(self):
        return self.doctor.comando(types.SimpleNamespace())

    def verificacao(self, coisa):
        return next(v for v in self.rodar_doctor()["verificacoes"] if v["coisa"] == coisa)

    def assertFalha(self, coisa, no_estado, no_conserto):
        achada = self.verificacao(coisa)
        self.assertFalse(achada["ok"], achada)
        self.assertIn(no_estado, achada["estado"])
        self.assertIn(no_conserto, achada["conserto"])


class TudoCerto(DoctorCase):
    def test_uma_linha_por_coisa_e_todas_certas(self):
        resposta = self.rodar_doctor()
        self.assertTrue(resposta["ok"], resposta["linhas"])
        coisas = [v["coisa"] for v in resposta["verificacoes"]]
        self.assertEqual(coisas, ["disco", "memória", "VPS", "Mac", "Vigia", "Herdr", "lavish-axi", "Pi", "bridge"])
        self.assertEqual(len(resposta["linhas"]), len(coisas))
        self.assertTrue(all(linha.startswith("ok ") for linha in resposta["linhas"]))
        self.assertIn("ok    bridge: pi-claude-bridge 0.13.3", resposta["linhas"])

    def test_do_pc_o_mac_se_alcanca_pela_vps(self):
        self.maquina = "pc"
        self.assertTrue(self.rodar_doctor()["ok"])
        self.assertIn(("vps", "true"), self.chamadas)
        self.assertIn(("vps", "ssh -o BatchMode=yes -o ConnectTimeout=10 fm-mac true"), self.chamadas)


class CadaFalha(DoctorCase):
    def test_disco_abaixo_do_minimo(self):
        self.leituras["vps"] = vps(disco_gb=4)
        self.assertFalha("disco", "4,0 GB livres (mínimo 10)", "time_cli.py close")

    def test_memoria_abaixo_do_minimo(self):
        self.leituras["vps"] = vps(livre_kb=2 * 1024 * 1024)
        self.assertFalha("memória", "2,0 GB livres (mínimo 3)", "time_cli.py close")

    def test_leitura_da_maquina_que_falha_aparece_no_disco_e_na_memoria(self):
        self.leituras["vps"] = "lixo"
        resposta = self.rodar_doctor()
        for coisa in ("disco", "memória"):
            achada = next(v for v in resposta["verificacoes"] if v["coisa"] == coisa)
            self.assertFalse(achada["ok"])
            self.assertIn("time_cli.py recursos", achada["conserto"])

    def test_vps_fora_de_alcance(self):
        self.maquina = "pc"
        self.fora.add("vps")
        self.assertFalha("VPS", "fora de alcance: cannot reach vps", "ssh vps true")

    def test_mac_fora_de_alcance(self):
        self.fora.add("fm-mac")
        self.assertFalha("Mac", "fora de alcance: cannot reach fm-mac", "ssh fm-mac true")

    def test_vigia_parado_com_worker_aberto(self):
        self.crew.watcher_alive = lambda: False
        self.crew.workers = lambda include_closed=False: [dict(name="home-t1")]
        self.assertFalha("Vigia", "home-t1", "time_cli.py guard")

    def test_herdr_com_o_restore_de_agentes_ligado(self):
        self.escrever(self.config, "[session]\nresume_agents_on_restore = true\n")
        self.assertFalha("Herdr", "restore de agentes ligado", "resume_agents_on_restore = false")

    def test_herdr_sem_a_chave_na_secao_session_fica_com_o_restore_ligado(self):
        self.escrever(self.config, "[ui]\nresume_agents_on_restore = false\n")
        self.assertFalha("Herdr", "restore de agentes ligado", "herdr server reload-config")

    def test_dois_lavish_axi_no_path(self):
        os.environ["PATH"] = os.pathsep.join([self.bin, self.pasta_com("velho", "lavish-axi")])
        self.assertFalha("lavish-axi", "2 no PATH", "deixe só um")

    def test_lavish_axi_em_outra_versao(self):
        self.versoes["lavish-axi"] = "0.1.85"
        self.assertFalha("lavish-axi", "versão 0.1.85; a Mesa pede %s" % VERSAO_DO_LAVISH, "npm install -g lavish-axi@%s" % VERSAO_DO_LAVISH)

    def test_pi_em_outra_versao(self):
        self.versoes["pi"] = "1.5.2"
        self.assertFalha("Pi", "versão 1.5.2; o `scripts/vps-setup.sh` fixa %s" % VERSAO_DO_PI, "pi-coding-agent@%s" % VERSAO_DO_PI)

    def test_bridge_fora_do_pi(self):
        self.pacotes = "No packages installed.\n"
        self.assertFalha("bridge", "pi-claude-bridge não está instalado", "pi install npm:pi-claude-bridge")


if __name__ == "__main__":
    unittest.main()
