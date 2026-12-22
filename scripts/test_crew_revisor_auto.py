import json
import os
from pathlib import Path

from scripts.test_crew import CrewCase
from scripts.test_crew_vigia import verde_sem_registro


class RevisorAuto(CrewCase):
    def setUp(self):
        super().setUp()
        c = self.crew
        self.auto = c.module("crew_revisor_auto")
        self.uma = c.module("crew_uma_revisao")
        self.prs = c.module("crew_prs")
        self.pr = verde_sem_registro()
        self.lista = [self.pr]
        self.prs.buscar = lambda _: self.lista
        self.uma.chamar_gh = lambda _: json.dumps(dict(head=dict(sha=self.pr["headRefOid"]), body="Atenção: PR #45", draft=False, state="open"))
        self.uma.head_da_pr = lambda *_: self.pr["headRefOid"]
        self.uma.revisao_no_github = lambda *_: None
        self.abertos = []
        c.module("crew_agy").subir = self.subir
        repo = dict(short="home", path=self.repo, remote="https://github.com/x/home-repo")
        c.write_text(os.environ["CREW_REPOS"], json.dumps({"home-repo": repo}))
        self.autor = self.add_worker(repo="home-repo", state="idle", model="openai-codex/gpt-6.3-astra")
        self.chave = Path(self.state, "revisor-auto.ligado")
        self.chave.touch()
        self.rodada(0)

    def subir(self, meta, contexto, espera):
        self.abertos.append(meta)
        self.crew.write_text(meta["state_file"], '{"state":"working"}')

    def rodada(self, segundos=300):
        self.clock.sleep(segundos)
        self.auto.concluir()
        self.prs.refresh()

    def avisos(self):
        return self.crew.module("crew_vigia").agrupar(self.events(), set(), {})

    def test_unica_reserva_e_aviso_so_com_veredito(self):
        self.rodada()
        self.rodada()
        meta, = self.abertos
        self.assertEqual((meta["model"], meta["type"]), ("agy/gemini-4-neon-medium", "review"))
        self.assertIn(self.pr["headRefOid"], meta["request"])
        self.assertEqual(list(self.uma.ler_livro()), ["x/home-repo#12"])
        self.assertFalse(self.avisos())
        self.crew.write_text(meta["report"], "Veredito: ACHADOS")
        self.rodada()
        self.rodada()
        self.assertIn("ACHADOS", self.avisos()[0])
        self.assertTrue(self.uma.ler_livro())

    def test_autor_helium_abre_e_autor_neon_nao(self):
        meta = self.crew.file_state(self.crew.meta_path(self.autor["name"]))
        for modelo, abertos in (("agy/gemini-4-neon-medium", 0), ("agy/gemini-helium-medium", 1)):
            self.crew.write_text(self.crew.meta_path(self.autor["name"]), json.dumps(dict(meta, model=modelo)))
            self.rodada()
            self.assertEqual(len(self.abertos), abertos, modelo)

    def test_anterior(self):
        self.uma.revisao_no_github = lambda *_: "outro"
        self.rodada()
        self.assertFalse(self.abertos or self.avisos())

    def test_rascunho_e_freios_pulado_nao_abrem(self):
        self.pr["isDraft"] = True
        self.rodada()
        self.pr["isDraft"] = False
        self.pr["statusCheckRollup"][0]["conclusion"] = "SKIPPED"
        self.rodada()
        self.assertFalse(self.abertos or self.uma.ler_livro())

    def test_fix_avisa_mesmo_com_revisor_anterior_aberto(self):
        self.rodada()
        self.crew.write_text(self.abertos[0]["report"], "Veredito: ACHADOS")
        self.pr["headRefOid"] = "c" * 40
        self.rodada()
        self.rodada()
        self.assertEqual(len(self.abertos), 1)
        self.assertEqual([e["head"] for e in self.events() if e["kind"] == "pr_ready_review"], ["c" * 40])

    def test_trava_ocupada_deixa_para_proxima_passada(self):
        with open(self.auto.arquivo() + ".lock", "a+b") as trava:
            self.assertTrue(self.crew.module("crew_fila").tentar_travar(trava))
            self.rodada()
            self.assertFalse(self.abertos or self.uma.ler_livro())
        self.rodada()
        self.assertEqual(len(self.abertos), 1)

    def test_erro_ao_concluir_e_abrir_avisa_uma_vez_por_motivo(self):
        self.rodada()
        self.crew.write_text(self.abertos[0]["report"], "erro")
        self.crew.write_text(self.uma.caminho_do_livro(), "{corrupt")
        self.crew.write_text(os.environ["CREW_REPOS"], '{"home-repo": {}}')
        self.rodada()
        self.rodada()
        self.assertEqual(len([e for e in self.events() if e["kind"] == "revisao_auto"]), 2)
        self.assertEqual(self.crew.file_state(self.prs.arquivo())["t"], self.clock.time())

    def test_head_mudou(self):
        self.pr["headRefOid"] = "b" * 40
        self.rodada()
        self.rodada(180)
        self.assertFalse(self.abertos)
        self.rodada(120)
        self.assertEqual(len(self.abertos), 1)

    def test_folga_autor_e_chave(self):
        self.chave.unlink()
        self.rodada()
        self.chave.touch()
        self.rodada()
        recursos = self.crew.module("crew_recursos")
        recursos.ler_arquivo = lambda _: {"folga": False}
        self.rodada()
        recursos.ler_arquivo = lambda _: {"folga": True}
        self.crew.write_text(self.autor["state_file"], '{"state":"working"}')
        self.rodada()
        self.assertFalse(self.abertos or self.uma.ler_livro())
        self.crew.write_text(self.autor["state_file"], '{"state":"idle"}')
        self.rodada()
        self.assertEqual(len(self.abertos), 1)

    def test_teto_sem_reservar_a_terceira(self):
        self.lista.extend(dict(self.pr, number=n) for n in (13, 14))
        for _ in range(3):
            self.rodada()
        self.assertEqual(len(self.abertos), 2)
        self.assertEqual(len(self.uma.ler_livro()), 2)
        self.crew.write_text(self.abertos[0]["report"], "Veredito: CLEAN")
        self.rodada()
        self.assertEqual(len(self.abertos), 3)

    def conferir_falha(self, motivo):
        self.rodada()
        self.rodada()
        self.assertFalse(self.uma.ler_livro())
        self.assertEqual(len(self.abertos), 1)
        self.assertEqual(len([e for e in self.events() if e["kind"] == "revisao_auto"]), 1)
        aviso, = self.avisos()
        self.assertIn(motivo, aviso)

    def test_sem_veredito(self):
        self.rodada()
        self.crew.write_text(self.abertos[0]["report"], "cota Gemini")
        self.conferir_falha("cota Gemini")

    def test_nao_abriu(self):
        def falhar(*args):
            self.subir(*args)
            raise self.crew.Fail("agent", "Neon indisponível")
        self.crew.module("crew_agy").subir = falhar
        self.rodada()
        self.conferir_falha("Neon indisponível")
