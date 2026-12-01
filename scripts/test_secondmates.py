import json
import os
import types
import unittest

from scripts import secondmates
from scripts.test_crew import CrewCase
from scripts.test_secondmate_regras import HEAD, pr

PROJETOS = ("cloakbrowser-perfis", "Nova-AI", "PerpetualMiner")


class SecondmatesCase(CrewCase):
    def setUp(self):
        super().setUp()
        repos = {nome: dict(path=self.repo, remote="https://github.com/dono/%s" % nome, short=nome[:2].lower(), branch="pi/{task}", default_branch="main")
                 for nome in PROJETOS}
        caminho = os.path.join(self.tmp, "repos3.json")
        with open(caminho, "w") as f:
            json.dump(repos, f)
        os.environ["CREW_REPOS"] = caminho
        self.original = secondmates.crew
        secondmates.crew = self.crew
        self.addCleanup(setattr, secondmates, "crew", self.original)
        self.chamadas = []
        self.pr = pr()
        self.gh_original = secondmates.gh
        secondmates.gh = self.gh
        self.addCleanup(setattr, secondmates, "gh", self.gh_original)

    def gh(self, *argumentos):
        self.chamadas.append(list(argumentos))
        if argumentos[:2] == ("pr", "view"):
            return json.dumps(self.pr)
        if argumentos[:2] == ("pr", "list"):
            return json.dumps([self.pr])
        return ""


class Mesclar(SecondmatesCase):
    def test_mescla_so_com_o_head_exato_e_sem_admin(self):
        feito = secondmates.cmd_mesclar(types.SimpleNamespace(repo="Nova-AI", numero=12))
        self.assertTrue(feito["mesclada"])
        self.assertEqual(self.chamadas[-1], ["pr", "merge", "12", "--merge", "--match-head-commit", HEAD, "--repo", "dono/Nova-AI"])
        self.assertIn("secondmate_mesclou", [e["kind"] for e in self.events()])

    def test_nao_mescla_o_que_as_regras_barram(self):
        self.pr = pr(revisoes=[])
        feito = secondmates.cmd_mesclar(types.SimpleNamespace(repo="Nova-AI", numero=12))
        self.assertEqual((feito["ok"], feito["mesclada"], feito["passo"]), (False, False, "precisa de revisão"))
        self.assertFalse([c for c in self.chamadas if c[:2] == ["pr", "merge"]])

    def test_nunca_mescla_perpetualminer_637(self):
        self.pr = pr(numero=637)
        feito = secondmates.cmd_mesclar(types.SimpleNamespace(repo="PerpetualMiner", numero=637))
        self.assertFalse(feito["mesclada"])
        self.assertFalse([c for c in self.chamadas if c[:2] == ["pr", "merge"]])


class Prs(SecondmatesCase):
    def test_lote_so_com_o_que_espera_prova_e_sem_worker(self):
        self.pr = pr(atencao="ALTA")
        self.assertEqual(secondmates.cmd_prs(types.SimpleNamespace(repo="Nova-AI"))["lote"], [12])
        self.add_worker("no-prova", repo="Nova-AI", type="review", done_when="Prova publicada na PR #12 no head")
        feito = secondmates.cmd_prs(types.SimpleNamespace(repo="Nova-AI"))
        self.assertEqual(feito["lote"], [])
        self.assertIn("no-prova", feito["prs"][0]["acao"])

    def test_worker_que_ja_escreveu_o_relatorio_nao_segura_a_pr(self):
        self.pr = pr(atencao="ALTA")
        meta = self.add_worker("no-rev", repo="Nova-AI", type="review", done_when="Revisão publicada na PR #12 no head")
        with open(meta["report"], "w") as f:
            f.write("PRONTA PARA MESCLAR #12")
        self.assertEqual(secondmates.cmd_prs(types.SimpleNamespace(repo="Nova-AI"))["lote"], [12])


class Ligar(SecondmatesCase):
    def ligar(self, *repos):
        return secondmates.cmd_ligar(types.SimpleNamespace(repos=list(repos), pedido=None, dry_run=True))

    def test_abre_os_tres_no_pc_na_rota_secondmate(self):
        feito = self.ligar()
        self.assertTrue(feito["ok"])
        self.assertEqual(sorted(feito["secondmates"]), sorted(PROJETOS))
        rota = self.crew.load("model_routing.json")["routes"]["secondmate"]["model"]
        self.assertEqual(rota, "claude-bridge/claude-sonnet-5-5")

    def test_nao_abre_dois_para_o_mesmo_projeto(self):
        self.add_worker("no-secondmate", repo="Nova-AI", type="secondmate", state="idle")
        self.assertEqual(self.ligar("Nova-AI")["secondmates"]["Nova-AI"], dict(ok=True, ja_no_ar="no-secondmate"))

    def test_projeto_sem_secondmate_falha(self):
        with self.assertRaises(self.crew.Fail):
            self.ligar("home-repo")


class Vigiar(SecondmatesCase):
    def test_uma_rodada_so_nao_finge_um_vigia_no_ar(self):
        self.assertTrue(secondmates.cmd_vigiar(types.SimpleNamespace(uma_vez=True, cada=0))["ok"])
        self.assertFalse(secondmates.vigia_vivo())


class Carta(SecondmatesCase):
    def carta(self, repo):
        meta = dict(repo=repo, worktree="W", request="R", name="n", report="X")
        return secondmates.carta(repo).format(home="H", context_block="", **meta)

    def test_cada_projeto_tem_a_sua_prova(self):
        self.assertIn("LIC_OFF=1", self.carta("cloakbrowser-perfis"))
        self.assertIn("lote.js mac", self.carta("Nova-AI"))
        self.assertIn("iphone8-pc.lock", self.carta("Nova-AI"))
        self.assertIn("avise o chief", self.carta("PerpetualMiner"))

    def test_a_carta_nunca_manda_mesclar_a_mao(self):
        texto = self.carta("Nova-AI")
        self.assertIn("secondmates.py\" mesclar", texto)


if __name__ == "__main__":
    unittest.main()
