import json
import os
import types
import unittest
from unittest import mock

from scripts import secondmates
from scripts.test_crew import CrewCase
from scripts.test_secondmate_regras import HEAD, check, com_registro_velho, pr, registro_em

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
        self.prs = []
        self.tentativas = {}
        self.sono_original = secondmates.dormir
        secondmates.dormir = lambda segundos: None
        self.addCleanup(setattr, secondmates, "dormir", self.sono_original)
        self.gh_original = secondmates.gh
        secondmates.gh = self.gh
        self.addCleanup(setattr, secondmates, "gh", self.gh_original)

    def gh(self, *argumentos):
        self.chamadas.append(list(argumentos))
        if argumentos[:2] == ("pr", "view"):
            if self.prs:
                self.pr = self.prs.pop(0)
            return json.dumps(self.pr)
        if argumentos[:2] == ("run", "view"):
            return json.dumps(dict(attempt=self.tentativas.get(argumentos[2], 1), status="completed"))
        if argumentos[:2] == ("run", "rerun"):
            self.tentativas[argumentos[2]] = self.tentativas.get(argumentos[2], 1) + 1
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


class RerunDoRegistro(SecondmatesCase):
    def mesclar(self):
        return secondmates.cmd_mesclar(types.SimpleNamespace(repo="cloakbrowser-perfis", numero=12))

    def comandos(self, *inicio):
        return [c for c in self.chamadas if tuple(c[:len(inicio)]) == inicio]

    def limpo(self):
        return pr(checks=[check("Testes"), registro_em("SUCCESS", "2026-12-01T18:28:52Z", 103)])

    def test_roda_de_novo_so_o_vermelho_mais_recente_espera_e_mescla(self):
        self.prs = [pr(checks=com_registro_velho()), self.limpo()]
        self.assertTrue(self.mesclar()["mesclada"])
        self.assertEqual(self.comandos("run", "rerun"), [["run", "rerun", "102", "--repo", "dono/cloakbrowser-perfis"]])
        self.assertEqual(len(self.comandos("pr", "merge")), 1)
        self.assertIn("secondmate_rerun", [e["kind"] for e in self.events()])

    def test_nunca_dois_reruns_juntos(self):
        self.prs = [pr(checks=com_registro_velho()), pr(checks=com_registro_velho()), self.limpo()]
        self.mesclar()
        reruns = [i for i, c in enumerate(self.chamadas) if c[:2] == ["run", "rerun"]]
        self.assertEqual(len(reruns), 2)
        self.assertIn(["run", "view", "102", "--repo", "dono/cloakbrowser-perfis", "--json", "attempt,status"], self.chamadas[reruns[0] + 1:reruns[1]])

    def test_desiste_depois_de_poucas_voltas_sem_mesclar(self):
        self.prs = [pr(checks=com_registro_velho()) for _ in range(10)]
        feito = self.mesclar()
        self.assertEqual((feito["mesclada"], feito["passo"]), (False, "Registro velho"))
        self.assertEqual(len(self.comandos("run", "rerun")), secondmates.VOLTAS_DO_RERUN)
        self.assertFalse(self.comandos("pr", "merge"))

    def test_run_que_nao_termina_falha_sem_mesclar(self):
        self.prs = [pr(checks=com_registro_velho()) for _ in range(3)]
        falso = self.gh
        secondmates.gh = lambda *a: json.dumps(dict(attempt=2, status="in_progress")) if a[:2] == ("run", "view") else falso(*a)
        with self.assertRaises(self.crew.Fail):
            self.mesclar()
        self.assertFalse(self.comandos("pr", "merge"))

    def test_outro_mesclar_com_rerun_em_curso_na_mesma_pr_nao_roda_outro(self):
        self.prs = [pr(checks=com_registro_velho())]
        os.makedirs(secondmates.pasta(), exist_ok=True)
        with open(secondmates.trava_do_rerun("cloakbrowser-perfis", 12), "a+b") as trava:
            self.assertTrue(self.crew.module("crew_fila").tentar_travar(trava))
            with self.assertRaises(self.crew.Fail):
                self.mesclar()
        self.assertFalse(self.comandos("run", "rerun"))

    def test_pode_mesclar_nao_roda_nada(self):
        self.pr = pr(checks=com_registro_velho())
        feito = secondmates.cmd_pode(types.SimpleNamespace(repo="cloakbrowser-perfis", numero=12))
        self.assertEqual((feito["passo"], feito["rerun"]), ("Registro velho", "102"))
        self.assertFalse(self.comandos("run", "rerun"))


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
        self.assertEqual(rota, "claude-bridge/claude-sonnet-5-6")

    def test_nao_abre_dois_para_o_mesmo_projeto(self):
        self.add_worker("no-secondmate", repo="Nova-AI", type="secondmate", state="idle")
        self.assertEqual(self.ligar("Nova-AI")["secondmates"]["Nova-AI"], dict(ok=True, ja_no_ar="no-secondmate"))

    def test_projeto_sem_secondmate_falha(self):
        with self.assertRaises(self.crew.Fail):
            self.ligar("home-repo")


class Desligar(SecondmatesCase):
    def test_quem_tem_pergunta_ao_dono_nao_impede_os_outros_de_fechar(self):
        regras = types.SimpleNamespace(PROJETOS=("a", "b"), de_cada_projeto=lambda: {r: dict(name="s-" + r) for r in ("a", "b") if r not in fechados})
        fechados = []

        def fechar(pedido):
            if pedido.name == "s-a":
                raise self.crew.Fail("close", "s-a tem pergunta ao dono sem resposta (D9)")
            fechados.append("b")
            return dict(ok=True)

        self.crew.cmd_close = fechar
        with mock.patch.object(secondmates, "vigia", lambda: regras):
            saida = secondmates.cmd_desligar(types.SimpleNamespace(repos=[]))
        self.assertEqual(list(saida["fechados"]), ["b"])
        self.assertIn("D9", saida["falhas"]["a"])
        self.assertFalse(saida["ok"])
        self.assertFalse(saida["vigia"]["parado"])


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
