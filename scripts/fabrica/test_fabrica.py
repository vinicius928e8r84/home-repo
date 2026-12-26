import contextlib
import io
import json
import re
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from scripts.fabrica import __main__ as comando
from scripts.fabrica import ensaio, etiqueta, ligar
from scripts.freios.apoio_de_teste import RepositorioTemporario
from scripts.freios.instalar import APP_DO_ACTIONS, RAIZ, Falha, rodar
from scripts.freios.skills import VALIDADOR

SHA = "a" * 40
VELHO = "b" * 40
LIMPO = "✓ comentarios\n\ntudo certo\n"
REPROVADO = "✗ skills: x\n\n1 verificação(ões) falharam: skills\n"
DO_ESLINT = "    ensaio_plantado.js:1: eslint: 1 de no-unused-vars, a main tinha 0: x\n"
BARRADO = f"""✗ comentarios: x (1)
✗ depuracao: x (1)
✗ externos: x (2)
    ensaio_plantado.py:1: ruff: 1 de F401, a main tinha 0: x
{DO_ESLINT}
3 verificação(ões) falharam: comentarios, depuracao, externos
"""


class Ensaio(unittest.TestCase):
    def ensaiar(self, ligado, *rodadas):
        with mock.patch.object(ensaio, "rodar_freios", side_effect=rodadas), mock.patch.object(ensaio, "plantar"):
            return ensaio.ensaiar_repo("fabrica", "clone", "dono/alvo", ligado)

    def test_repo_ligado_que_passa_e_barra_o_erro_plantado(self):
        self.assertEqual(self.ensaiar(True, (0, LIMPO), (1, BARRADO)).problema, "")

    def test_freio_novo_que_barraria_a_main_boa_reprova(self):
        self.assertIn("seria barrada em skills", self.ensaiar(True, (1, REPROVADO)).problema)

    def test_freio_que_deixa_o_erro_passar_reprova(self):
        self.assertIn("eslint", self.ensaiar(True, (0, LIMPO), (1, BARRADO.replace(DO_ESLINT, ""))).problema)
        self.assertIn("comentarios", self.ensaiar(True, (0, LIMPO), (0, LIMPO)).problema)

    def test_freio_que_quebra_reprova_ate_em_repo_desligado(self):
        self.assertIn("KeyError", self.ensaiar(False, (1, "Traceback\nKeyError: 'x'\n")).problema)

    def test_ferramenta_pulada_reprova(self):
        self.assertIn("pulada", self.ensaiar(True, (0, "aviso: ruff: sem configuração, pulado\n")).problema)

    def test_repo_desligado_que_reprova_so_informa(self):
        veredito = self.ensaiar(False, (1, REPROVADO), (1, BARRADO))
        self.assertEqual((veredito.problema, veredito.reprovadas), ("", "skills"))

    def test_lista_vazia_nao_conta_como_ensaio(self):
        with mock.patch.object(ensaio, "preparar_fabrica"):
            self.assertFalse(ensaio.ensaiar(SHA, {}, "/nada", io.StringIO()))


class FabricaDoEnsaio(unittest.TestCase):
    def test_leva_o_validador_dos_skills(self):
        def sem_npm(comando, **opcoes):
            return "" if comando[0] == "npm" else rodar(comando, **opcoes)
        with tempfile.TemporaryDirectory() as pasta:
            fabrica = Path(pasta) / "fabrica"
            ensaio.preparar_fabrica("HEAD", fabrica, sem_npm)
            self.assertTrue((fabrica / VALIDADOR).is_file())


@unittest.skipUnless(shutil.which("ruff") and (RAIZ / "scripts/freios/node_modules").exists(), "sem ruff ou sem ESLint")
class EnsaioComAsTravasDeVerdade(unittest.TestCase):
    def setUp(self):
        self.repo = RepositorioTemporario()
        self.addCleanup(self.repo.limpar)

    def ensaiar(self, texto, fabrica=RAIZ):
        self.repo.adicionar("LEIA.md", texto)
        self.repo.commitar("main do alvo")
        self.repo.git("update-ref", "refs/remotes/origin/HEAD", "HEAD")
        return ensaio.ensaiar_repo(fabrica, self.repo.raiz, "dono/alvo", True)

    def test_reconhece_que_as_travas_barraram_o_erro_plantado(self):
        self.assertEqual(self.ensaiar("alvo\n").problema, "")

    def test_reconhece_qual_trava_barraria_a_main(self):
        self.assertIn("seria barrada em links", self.ensaiar("[some](nao-existe.md)\n").problema)

    def test_reconhece_a_ferramenta_pulada(self):
        with tempfile.TemporaryDirectory() as pasta:
            fabrica = Path(pasta) / "fabrica"
            shutil.copytree(RAIZ / "scripts/freios", fabrica / "scripts/freios", ignore=shutil.ignore_patterns("node_modules"))
            shutil.copytree(RAIZ / "scripts/fabrica", fabrica / "scripts/fabrica")
            self.assertIn("pulada", self.ensaiar("alvo\n", fabrica).problema)


def checks(**conclusoes):
    runs = [{"name": nome, "conclusion": "success"} for nome in etiqueta.CHECKS_DO_HOME]
    runs += [{"name": nome.replace("_", " "), "conclusion": valor} for nome, valor in conclusoes.items()]
    return lambda *_, **__: json.dumps({"check_runs": runs})


class Etiqueta(unittest.TestCase):
    def test_exige_os_checks_verdes_no_commit(self):
        etiqueta.exigir_checks(SHA, checks())
        with self.assertRaisesRegex(Falha, "Freios"):
            etiqueta.exigir_checks(SHA, checks(Freios="failure"))
        with self.assertRaisesRegex(Falha, "Freios"):
            etiqueta.exigir_checks(SHA, lambda *_, **__: '{"check_runs": []}')

    def test_a_oficial_so_aceita_commit_da_main(self):
        def fora(*_, **__):
            raise Falha("não é ancestral")
        with self.assertRaisesRegex(Falha, "não está na main"):
            etiqueta.exigir_main("v0", SHA, fora)
        etiqueta.exigir_main("v0-prova", SHA, fora)

    def test_nao_confunde_etiqueta_de_nome_parecido(self):
        refs = json.dumps([{"ref": "refs/tags/v0-prova", "object": {"sha": SHA}}])
        self.assertIsNone(etiqueta.commit_da_etiqueta("v0", lambda *_, **__: refs))

    def test_nunca_anda_para_tras_nem_para_o_lado(self):
        for situacao in ("behind", "diverged", "identical"):
            with self.subTest(situacao), self.assertRaisesRegex(Falha, "só anda para a frente"):
                etiqueta.exigir_avanco("v0", SHA, VELHO, mock.Mock(return_value=json.dumps({"status": situacao})))
        etiqueta.exigir_avanco("v0", SHA, VELHO, mock.Mock(return_value='{"status": "ahead"}'))
        etiqueta.exigir_avanco("v0", SHA, None, mock.Mock(side_effect=AssertionError))

    def test_move_sem_forca(self):
        rodar = mock.Mock(return_value="")
        etiqueta.mover("v0", SHA, VELHO, rodar)
        self.assertEqual(json.loads(rodar.call_args.kwargs["entrada"]), {"sha": SHA, "force": False})


class RegraDasEtiquetas(unittest.TestCase):
    def proteger(self, existentes, atual=None):
        pedidos = []

        def falso(comando, **_):
            pedidos.append(" ".join(map(str, comando)))
            if any(verbo in comando for verbo in ("POST", "PUT")):
                return ""
            return json.dumps(existentes if "?per_page" in pedidos[-1] else atual)

        return etiqueta.proteger_etiquetas("dono/a", falso), pedidos

    def test_cria_quando_falta(self):
        mudou, pedidos = self.proteger([])
        self.assertTrue(mudou)
        self.assertIn("POST", pedidos[-1])

    def test_nao_mexe_na_certa_e_conserta_a_afrouxada(self):
        existentes = [{"id": 7, "name": etiqueta.REGRA}]
        self.assertFalse(self.proteger(existentes, etiqueta.regra_das_etiquetas())[0])
        for defeito in ({"enforcement": "disabled"}, {"rules": [{"type": "deletion"}]}, {"bypass_actors": [{"actor_id": 5}]}):
            with self.subTest(defeito):
                mudou, pedidos = self.proteger(existentes, {**etiqueta.regra_das_etiquetas(), **defeito})
                self.assertTrue(mudou)
                self.assertIn("PUT", pedidos[-1])


class Andar(unittest.TestCase):
    def andar(self, atual, passa=True):
        trocas = {"exigir_main": None, "exigir_avanco": None, "exigir_checks": None, "commit_da_etiqueta": atual, "ensaio_passa": passa,
                  "proteger_etiquetas": False}
        with contextlib.ExitStack() as pilha:
            for nome, valor in trocas.items():
                pilha.enter_context(mock.patch.object(comando, nome, return_value=valor))
            mover = pilha.enter_context(mock.patch.object(comando, "mover"))
            pilha.enter_context(contextlib.redirect_stdout(io.StringIO()))
            return comando.andar("v0", SHA), mover.call_count

    def test_so_anda_se_o_ensaio_passa(self):
        self.assertEqual(self.andar(VELHO), (0, 1))
        self.assertEqual(self.andar(VELHO, passa=False), (1, 0))

    def test_segunda_rodada_nao_mexe_na_etiqueta(self):
        self.assertEqual(self.andar(SHA), (0, 0))


class Ligar(unittest.TestCase):
    def test_avisa_das_prs_ja_abertas(self):
        self.assertIn("3, 9", ligar.aviso_das_abertas("dono/a", lambda *_, **__: '[{"number": 3}, {"number": 9}]'))
        self.assertEqual(ligar.aviso_das_abertas("dono/a", lambda *_, **__: "[]"), "")

    def test_repo_desligado_ou_fora_da_lista_nao_liga(self):
        lista = {"repos": {"dono/a": {"ligado": False}}}
        for slug in ("dono/a", "dono/b"):
            with self.subTest(slug=slug), self.assertRaises(Falha):
                ligar.exigir_ligado(slug, lista)

    def test_a_chamada_usa_a_etiqueta_pedida(self):
        self.assertIn("/fabrica.yml@v0\n", ligar.texto_da_chamada("v0"))
        self.assertIn("/fabrica.yml@v1\n", ligar.texto_da_chamada("v1"))

    def test_envio_novo_na_pr_cancela_a_execucao_velha_mas_a_main_nunca(self):
        chamada = ligar.texto_da_chamada("v0")
        self.assertIn("cancel-in-progress: ${{ github.event_name == 'pull_request' }}", chamada)
        self.assertIn("group: fabrica-${{ github.event_name == 'pull_request' && github.ref || github.sha }}", chamada)

    def test_os_nomes_protegidos_sao_os_que_os_workflows_produzem(self):
        nome = re.compile(r"(?m)^    name: (.+)$")
        de_quem_chama = nome.findall(ligar.texto_da_chamada("v0"))
        chamados = nome.findall((RAIZ / ".github/workflows/fabrica.yml").read_text(encoding="utf-8"))
        self.assertEqual(list(ligar.CHECKS), [f"{a} / {b}" for a in de_quem_chama for b in chamados])

    def test_nada_falta_quando_a_protecao_ja_esta_certa(self):
        exigidos = [{"context": c, "app_id": APP_DO_ACTIONS} for c in ligar.CHECKS]
        protecao = {"required_status_checks": {"checks": exigidos}, "enforce_admins": {"enabled": True}}
        ligada = {"status": "enabled"}
        repo = {"security_and_analysis": {"secret_scanning": ligada, "secret_scanning_push_protection": ligada}}

        def certo(pedido, **_):
            return json.dumps(protecao if pedido[2].endswith("/protection") else repo)

        self.assertEqual(ligar.protecao_que_falta("dono/a", "main", certo), [])
        protecao["enforce_admins"]["enabled"] = False
        self.assertEqual(len(ligar.protecao_que_falta("dono/a", "main", certo)), 1)


if __name__ == "__main__":
    unittest.main()
