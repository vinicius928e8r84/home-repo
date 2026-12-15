import subprocess
import types
import unittest
from unittest import mock

from scripts.test_logins import LoginsCase


class LeituraReal(LoginsCase):
    def gh_devolve(self, codigos):
        chamadas = []

        def gh(argv):
            chamadas.append(argv)
            return codigos(argv)

        modulo = self.cru()
        modulo.gh = gh
        return modulo, chamadas

    def test_gh_pede_so_nomes_com_limite_de_tempo(self):
        with mock.patch.object(subprocess, "run", return_value=types.SimpleNamespace(returncode=0, stdout="A\n", stderr="")) as run:
            self.assertEqual(self.cru().gh(["repos/x"]), (0, "A\n", ""))
        self.assertEqual(run.call_args.kwargs["timeout"], 40)

    def test_gh_travado_ou_ausente_e_indisponivel(self):
        modulo = self.cru()
        for erro in (subprocess.TimeoutExpired("gh", 40), FileNotFoundError("gh")):
            with mock.patch.object(subprocess, "run", side_effect=erro):
                with self.assertRaises(modulo.Indisponivel):
                    modulo.gh(["repos/x"])

    def test_segredos_lidos_do_environment(self):
        modulo, chamadas = self.gh_devolve(lambda argv: (0, "A\nB\n", ""))
        self.assertEqual(modulo.nomes_dos_segredos("Test", "release"), ["A", "B"])
        self.assertIn("environments/release/secrets", chamadas[0][0])

    def test_erro_do_gh_e_indisponivel_e_nunca_lista_vazia(self):
        modulo, _ = self.gh_devolve(lambda argv: (1, "", "HTTP 502"))
        with self.assertRaises(modulo.Indisponivel) as e:
            modulo.nomes_dos_segredos("Test", "release")
        self.assertIn("HTTP 502", str(e.exception))

    def test_environment_inexistente_com_repo_existente_e_lista_vazia(self):
        modulo, chamadas = self.gh_devolve(lambda argv: (0, "x/y", "") if "environments" not in argv[0] else (1, "", "HTTP 404"))
        self.assertEqual(modulo.nomes_dos_segredos("Test", "release"), [])
        self.assertEqual(len(chamadas), 2)

    def test_404_com_repo_que_tambem_falha_e_indisponivel(self):
        modulo, _ = self.gh_devolve(lambda argv: (1, "", "HTTP 404"))
        with self.assertRaises(modulo.Indisponivel):
            modulo.nomes_dos_segredos("Test", "release")

    def test_repo_fora_do_repos_json_e_indisponivel(self):
        modulo = self.cru()
        with self.assertRaises(modulo.Indisponivel):
            modulo.slug_do_repo("NaoExiste")

    def pc_responde(self, texto):
        modulo = self.cru()
        remoto = self.crew.module("crew_remote")
        return modulo, mock.patch.object(remoto, "ssh", lambda *a, **k: texto)

    def test_resposta_do_pc_vira_o_dicionario_lido(self):
        modulo, ssh = self.pc_responde('aviso\n{"arquivo": true, "dominios": {}}\n')
        with ssh:
            self.assertEqual(modulo.cookies_do_pc("windows-pc", "x", ["a.com"]), dict(arquivo=True, dominios={}))

    def test_resposta_ilegivel_vazia_ou_nao_objeto_e_indisponivel(self):
        for texto in ("", "nao e json", "[]", "5", '"x"', "null"):
            modulo, ssh = self.pc_responde(texto)
            with ssh, self.assertRaises(modulo.Indisponivel, msg=texto):
                modulo.cookies_do_pc("windows-pc", "x", ["a.com"])

    def test_erro_relatado_pelo_pc_e_indisponivel(self):
        modulo, ssh = self.pc_responde('{"erro": "OperationalError"}')
        with ssh, self.assertRaises(modulo.Indisponivel) as e:
            modulo.cookies_do_pc("windows-pc", "x", ["a.com"])
        self.assertIn("OperationalError", str(e.exception))

    def test_ssh_que_falha_e_indisponivel(self):
        modulo = self.cru()

        def cai(*a, **k):
            raise self.crew.Fail("ssh", "cannot reach windows-pc")

        with mock.patch.object(self.crew.module("crew_remote"), "ssh", cai), self.assertRaises(modulo.Indisponivel):
            modulo.cookies_do_pc("windows-pc", "x", ["a.com"])

    def test_pc_que_devolve_json_nao_objeto_vira_nao_conferido_no_estado(self):
        modulo = self.cru()
        self.logins.cookies_do_pc, self.logins.Indisponivel = modulo.cookies_do_pc, modulo.Indisponivel
        with mock.patch.object(self.crew.module("crew_remote"), "ssh", lambda *a, **k: "[]"):
            self.assertEqual({v for k, v in self.estados().items() if k.startswith("sessao")}, {"não conferido"})


if __name__ == "__main__":
    unittest.main()
