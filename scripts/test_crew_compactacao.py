import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

from scripts import crew_compactacao as compactacao

SCRIPTS = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(SCRIPTS)
OPUS, SONNET, FABLE = "claude-bridge/claude-opus-5-5", "claude-bridge/claude-sonnet-5-5", "claude-bridge/claude-fable-5-2"
ROTEAMENTO = dict(
    routes=dict(plan=dict(model=OPUS, thinking="medium"), implement=dict(model=SONNET, thinking="high"), review=dict(model=OPUS, thinking="low")),
    on_request=dict(fable=dict(model=FABLE, thinking="medium")),
)


def modelos_do_repo():
    with open(os.path.join(ROOT, "model_routing.json"), encoding="utf-8") as f:
        return compactacao.modelos_do_roteamento(json.load(f))


def settings_com(*modelos, **resto):
    overrides = {modelo: dict(reserveTokens=850000) for modelo in modelos}
    return dict(resto, compaction=dict(modelOverrides=overrides))


class PastaDoPi(unittest.TestCase):
    def setUp(self):
        self.pasta = tempfile.mkdtemp(prefix="compactacao-")
        self.addCleanup(shutil.rmtree, self.pasta, True)

    def escrever(self, dados):
        with open(os.path.join(self.pasta, "settings.json"), "w", encoding="utf-8") as f:
            f.write(dados if isinstance(dados, str) else json.dumps(dados))

    def ler(self):
        with open(os.path.join(self.pasta, "settings.json"), encoding="utf-8") as f:
            return json.load(f)

    def bruto(self):
        with open(os.path.join(self.pasta, "settings.json"), encoding="utf-8") as f:
            return f.read()


class Modelos(unittest.TestCase):
    def test_vem_das_rotas_e_do_on_request_sem_repetir(self):
        self.assertEqual(compactacao.modelos_do_roteamento(ROTEAMENTO), [FABLE, OPUS, SONNET])

    def test_o_roteamento_real_do_repo_so_tem_modelos_com_provedor(self):
        modelos = modelos_do_repo()
        self.assertTrue(modelos)
        self.assertTrue(all("/" in modelo for modelo in modelos))

    def test_a_reserva_e_lida_como_o_painel_le(self):
        from scripts import crew_sessao
        pasta = tempfile.mkdtemp(prefix="compactacao-")
        self.addCleanup(shutil.rmtree, pasta, True)
        compactacao.garantir(pasta, [SONNET])
        provedor, modelo = SONNET.split("/")
        self.assertEqual(crew_sessao.reserva_de(pasta, pasta, provedor, modelo), compactacao.RESERVA)
        self.assertTrue(compactacao.tem_reserva(compactacao.ler_settings(pasta), SONNET))


class Garantir(PastaDoPi):
    def test_cria_o_arquivo_quando_nao_existe(self):
        self.assertEqual(compactacao.garantir(self.pasta, [OPUS]), [OPUS])
        self.assertEqual(self.ler(), settings_com(OPUS))

    def test_guarda_o_resto_do_arquivo(self):
        resto = dict(packages=["npm:pi-claude-bridge"], lastChangelogVersion="1.6.0")
        antes = dict(resto, compaction=dict(reserveTokens=1, modelOverrides={"outro/modelo": dict(reserveTokens=5, extra=True)}))
        self.escrever(antes)
        self.assertEqual(compactacao.garantir(self.pasta, [OPUS, SONNET]), [OPUS, SONNET])
        depois = self.ler()
        self.assertEqual({k: depois[k] for k in resto}, resto)
        self.assertEqual(depois["compaction"]["reserveTokens"], 1)
        self.assertEqual(depois["compaction"]["modelOverrides"]["outro/modelo"], dict(reserveTokens=5, extra=True))
        self.assertEqual(depois["compaction"]["modelOverrides"][OPUS], dict(reserveTokens=850000))

    def test_nao_mexe_em_override_que_ja_tem_reserva(self):
        self.escrever(dict(compaction=dict(modelOverrides={OPUS: dict(reserveTokens=300000, extra=1)})))
        self.assertEqual(compactacao.garantir(self.pasta, [OPUS]), [])
        self.assertEqual(self.ler()["compaction"]["modelOverrides"][OPUS], dict(reserveTokens=300000, extra=1))

    def test_completa_o_override_que_so_tem_outras_chaves(self):
        self.escrever(dict(compaction=dict(modelOverrides={OPUS: dict(extra=1)})))
        self.assertEqual(compactacao.garantir(self.pasta, [OPUS]), [OPUS])
        self.assertEqual(self.ler()["compaction"]["modelOverrides"][OPUS], dict(extra=1, reserveTokens=850000))

    def test_segunda_vez_nao_reescreve_o_arquivo(self):
        compactacao.garantir(self.pasta, [OPUS, SONNET])
        antes = self.bruto()
        self.assertEqual(compactacao.garantir(self.pasta, [OPUS, SONNET]), [])
        self.assertEqual(self.bruto(), antes)

    def test_arquivo_que_nao_e_json_fica_como_esta(self):
        self.escrever("{ isto nao e json")
        with self.assertRaises(ValueError):
            compactacao.garantir(self.pasta, [OPUS])
        self.assertEqual(self.bruto(), "{ isto nao e json")
        self.assertEqual(os.listdir(self.pasta), ["settings.json"])

    def test_json_que_nao_e_objeto_fica_como_esta(self):
        self.escrever("[1, 2]")
        with self.assertRaises(ValueError):
            compactacao.garantir(self.pasta, [OPUS])
        self.assertEqual(self.bruto(), "[1, 2]")


class Problemas(PastaDoPi):
    def test_aponta_cada_modelo_sem_override(self):
        self.escrever(settings_com(OPUS))
        achados = compactacao.problemas([self.pasta], [FABLE, OPUS, SONNET])
        self.assertEqual(len(achados), 2)
        self.assertIn(FABLE, achados[0])
        self.assertIn(SONNET, achados[1])
        self.assertIn(os.path.join(self.pasta, "settings.json"), achados[0])

    def test_sem_arquivo_todos_faltam(self):
        self.assertEqual(len(compactacao.problemas([self.pasta], [OPUS, SONNET])), 2)

    def test_tudo_com_override_nao_acha_nada(self):
        self.escrever(settings_com(OPUS, SONNET, FABLE))
        self.assertEqual(compactacao.problemas([self.pasta], [FABLE, OPUS, SONNET]), [])

    def test_override_sem_reserva_nao_conta(self):
        self.escrever(dict(compaction=dict(modelOverrides={OPUS: dict(extra=1)})))
        self.assertEqual(len(compactacao.problemas([self.pasta], [OPUS])), 1)

    def test_arquivo_ilegivel_reprova(self):
        self.escrever("{")
        achados = compactacao.problemas([self.pasta], [OPUS])
        self.assertEqual(len(achados), 1)
        self.assertIn("não pôde ser lido", achados[0])

    def test_confere_todas_as_pastas(self):
        outra = tempfile.mkdtemp(prefix="compactacao-")
        self.addCleanup(shutil.rmtree, outra, True)
        self.escrever(settings_com(OPUS))
        achados = compactacao.problemas([self.pasta, outra], [OPUS])
        self.assertEqual(len(achados), 1)
        self.assertIn(outra, achados[0])


class PastasDoPi(PastaDoPi):
    def setUp(self):
        super().setUp()
        salvo = dict(os.environ)
        self.addCleanup(lambda: (os.environ.clear(), os.environ.update(salvo)))
        for nome in ("PI_CODING_AGENT_DIR", "CREW_HOME"):
            os.environ.pop(nome, None)
        os.environ.update(HOME=self.pasta, USERPROFILE=self.pasta)

    def test_a_variavel_do_pi_manda(self):
        os.environ["PI_CODING_AGENT_DIR"] = "/qualquer/lugar"
        self.assertEqual(compactacao.pastas_do_pi(), ["/qualquer/lugar"])

    def test_sem_variavel_vale_a_pasta_do_usuario(self):
        self.assertEqual(compactacao.pastas_do_pi(), [os.path.join(self.pasta, ".pi", "agent")])

    def test_com_pasta_do_crew_confere_as_duas(self):
        do_crew = os.path.join(self.pasta, ".local", "share", "crew", "pi-agent")
        os.makedirs(do_crew)
        self.assertEqual(compactacao.pastas_do_pi(), [os.path.join(self.pasta, ".pi", "agent"), do_crew])


class Cuidar(PastaDoPi):
    def test_corrige_so_o_que_falta(self):
        resultado = compactacao.cuidar([self.pasta], OPUS, True)
        self.assertEqual(resultado, dict(corrigidos=[self.pasta], faltam=[], erros=[]))
        self.assertEqual(compactacao.cuidar([self.pasta], OPUS, True), dict(corrigidos=[], faltam=[], erros=[]))

    def test_so_avisa_quando_nao_corrige(self):
        resultado = compactacao.cuidar([self.pasta], OPUS, False)
        self.assertEqual(resultado["faltam"], [self.pasta])
        self.assertFalse(os.path.exists(os.path.join(self.pasta, "settings.json")))

    def test_erro_vira_resultado_e_nao_excecao(self):
        self.escrever("{")
        resultado = compactacao.cuidar([self.pasta], OPUS, True)
        self.assertEqual(len(resultado["erros"]), 1)
        self.assertEqual(self.bruto(), "{")

    def test_mensagem_so_existe_quando_ha_o_que_dizer(self):
        self.assertIsNone(compactacao.mensagem(dict(corrigidos=[], faltam=[], erros=[]), OPUS))
        self.assertIn("gravei", compactacao.mensagem(compactacao.cuidar([self.pasta], OPUS, True), OPUS))
        self.assertIn("não tem override", compactacao.mensagem(compactacao.cuidar([self.pasta], SONNET, False), SONNET))


class LinhaDeComando(PastaDoPi):
    def rodar(self, *argumentos, entrada=None):
        return subprocess.run([sys.executable, "-I", *argumentos], input=entrada, capture_output=True, text=True, encoding="utf-8")

    def test_grava_o_roteamento_inteiro(self):
        roteamento = os.path.join(self.pasta, "model_routing.json")
        with open(roteamento, "w", encoding="utf-8") as f:
            json.dump(ROTEAMENTO, f)
        saida = self.rodar(os.path.join(SCRIPTS, "crew_compactacao.py"), self.pasta, "--roteamento", roteamento)
        self.assertEqual(saida.returncode, 0, saida.stderr)
        self.assertEqual(self.ler(), settings_com(FABLE, OPUS, SONNET))

    def test_le_o_script_da_entrada_padrao_como_o_vps_setup_faz(self):
        with open(os.path.join(SCRIPTS, "crew_compactacao.py"), encoding="utf-8") as f:
            codigo = f.read()
        saida = self.rodar("-", self.pasta, OPUS, entrada=codigo)
        self.assertEqual(saida.returncode, 0, saida.stderr)
        self.assertEqual(self.ler(), settings_com(OPUS))

    def test_modo_cuidar_responde_em_json(self):
        saida = self.rodar(os.path.join(SCRIPTS, "crew_compactacao.py"), "--cuidar", self.pasta, OPUS, "0")
        self.assertEqual(json.loads(saida.stdout), dict(corrigidos=[], faltam=[self.pasta], erros=[]))

    def test_arquivo_ruim_sai_com_erro_e_nao_apaga_nada(self):
        self.escrever("{")
        saida = self.rodar(os.path.join(SCRIPTS, "crew_compactacao.py"), self.pasta, OPUS)
        self.assertEqual(saida.returncode, 1)
        self.assertIn("erro:", saida.stderr)
        self.assertEqual(self.bruto(), "{")

    def test_sem_argumentos_mostra_o_uso(self):
        saida = self.rodar(os.path.join(SCRIPTS, "crew_compactacao.py"))
        self.assertEqual(saida.returncode, 2)
        self.assertIn("Uso:", saida.stdout)


class SetupDoVps(PastaDoPi):
    def passo(self):
        with open(os.path.join(SCRIPTS, "vps-setup.sh"), encoding="utf-8") as f:
            linhas = f.read().splitlines()
        inicio = next(i for i, linha in enumerate(linhas) if linha.startswith('step "compaction override'))
        fim = next(i for i in range(inicio + 1, len(linhas)) if linhas[i].startswith("step "))
        return "\n".join(linhas[inicio + 1:fim])

    def clone_com_a_main(self):
        casa = os.path.join(self.pasta, "casa")
        repo = os.path.join(casa, "home-repo")
        os.makedirs(os.path.join(repo, "scripts"))
        shutil.copy(os.path.join(ROOT, "model_routing.json"), repo)
        shutil.copy(os.path.join(SCRIPTS, "crew_compactacao.py"), os.path.join(repo, "scripts"))
        ambiente = dict(os.environ, GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@t", GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@t")
        for argv in (["init", "-q"], ["add", "-A"], ["commit", "-q", "-m", "main"], ["update-ref", "refs/remotes/origin/main", "HEAD"]):
            subprocess.run(["git", "-C", repo, *argv], env=ambiente, check=True, capture_output=True)
        return casa

    def rodar_o_passo(self, casa, destino):
        script = "set -euo pipefail\nstep() { :; }\nPI_AGENT_DIR=%s\n%s\n" % (json.dumps(destino.replace("\\", "/")), self.passo())
        return subprocess.run(["bash", "-c", script], env=dict(os.environ, HOME=casa.replace("\\", "/")), capture_output=True, text=True, encoding="utf-8")

    @unittest.skipUnless(shutil.which("bash") and shutil.which("git"), "bash e git são necessários")
    def test_grava_o_override_de_cada_modelo_do_roteamento_e_guarda_o_resto(self):
        casa = self.clone_com_a_main()
        destino = os.path.join(self.pasta, "pi-agent")
        os.makedirs(destino)
        with open(os.path.join(destino, "settings.json"), "w", encoding="utf-8") as f:
            json.dump(dict(packages=["npm:pi-claude-bridge"], lastChangelogVersion="1.6.0"), f)
        saida = self.rodar_o_passo(casa, destino)
        self.assertEqual(saida.returncode, 0, saida.stderr)
        modelos = modelos_do_repo()
        with open(os.path.join(destino, "settings.json"), encoding="utf-8") as f:
            settings = json.load(f)
        self.assertEqual(settings["packages"], ["npm:pi-claude-bridge"])
        self.assertEqual(settings["compaction"]["modelOverrides"], {modelo: dict(reserveTokens=850000) for modelo in modelos})
        self.assertEqual(self.rodar_o_passo(casa, destino).returncode, 0)
        self.assertEqual(os.listdir(casa), ["home-repo"])

    @unittest.skipUnless(shutil.which("bash"), "bash é necessário")
    def test_o_passo_roda_depois_do_clone_e_do_pi_claude_bridge(self):
        with open(os.path.join(SCRIPTS, "vps-setup.sh"), encoding="utf-8") as f:
            texto = f.read()
        passo = texto.index('step "compaction override')
        self.assertGreater(passo, texto.index('"$PI" install npm:pi-claude-bridge'))
        self.assertGreater(passo, texto.index('clone_or_fetch "$HOME/PerpetualMiner"'))


class ConferenciaDoRoteamento(PastaDoPi):
    LISTA = "provider model context max-out thinking images\n" + "".join(
        "%s %s 1M 64K yes yes\n" % tuple(modelo.split("/")) for modelo in modelos_do_repo())

    def setUp(self):
        super().setUp()
        self.bin = os.path.join(self.pasta, "bin")
        os.makedirs(self.bin)
        with open(os.path.join(self.bin, "fake_pi.py"), "w", encoding="utf-8", newline="\n") as f:
            f.write("import sys\nsys.stdout.write(%r)\n" % self.LISTA)
        python = sys.executable.replace("\\", "/")
        if os.name == "nt":
            lancador, conteudo = "pi.cmd", '@"%s" "%%~dp0fake_pi.py" %%*\r\n' % python
        else:
            lancador, conteudo = "pi", '#!/bin/sh\nexec "%s" "$(dirname "$0")/fake_pi.py" "$@"\n' % python
        with open(os.path.join(self.bin, lancador), "w", encoding="utf-8", newline="") as f:
            f.write(conteudo)
        os.chmod(os.path.join(self.bin, lancador), 0o755)
        self.pi = os.path.join(self.pasta, "pi-agent")
        os.makedirs(self.pi)

    def conferir(self):
        ambiente = dict(os.environ, PATH=self.bin + os.pathsep + os.environ["PATH"], PI_CODING_AGENT_DIR=self.pi)
        return subprocess.run([sys.executable, "-I", os.path.join(SCRIPTS, "check_routing.py")], env=ambiente, capture_output=True, text=True, encoding="utf-8")

    def test_reprova_quando_um_modelo_de_rota_nao_tem_override(self):
        modelos = modelos_do_repo()
        with open(os.path.join(self.pi, "settings.json"), "w", encoding="utf-8") as f:
            json.dump(settings_com(*modelos[1:]), f)
        saida = self.conferir()
        self.assertEqual(saida.returncode, 1, saida.stdout)
        self.assertIn("FAIL", saida.stdout)
        self.assertIn("override de compactação para " + modelos[0], saida.stdout)
        self.assertEqual(saida.stdout.count("override de compactação para"), 1)

    def test_reprova_quando_nao_ha_settings_no_pi_dos_workers(self):
        saida = self.conferir()
        self.assertEqual(saida.returncode, 1, saida.stdout)
        self.assertEqual(saida.stdout.count("override de compactação para"), len(modelos_do_repo()))

    def test_passa_quando_todos_tem_override(self):
        with open(os.path.join(self.pi, "settings.json"), "w", encoding="utf-8") as f:
            json.dump(settings_com(*modelos_do_repo()), f)
        saida = self.conferir()
        self.assertEqual(saida.returncode, 0, saida.stdout)
        self.assertNotIn("FAIL", saida.stdout)


if __name__ == "__main__":
    unittest.main()
