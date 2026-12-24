import json
import os
import tempfile
import unittest
from types import SimpleNamespace
from unittest import mock

from scripts.video.montar.exige_numpy import NO_CI, TEM_NUMPY, exige_numpy

if TEM_NUMPY or NO_CI:
    from scripts.video.conferir import paralelo, paralelo_exec, paralelo_plano
    from scripts.video.conferir.base import ErroDeConferencia
    from scripts.video.conferir.principal import GRUPOS, Opcoes

    TUDO = GRUPOS


def sistema_folgado():
    return paralelo_exec.Folga(20000, 1.0, 8)


class Falso:
    def __init__(self, job, historico, como):
        self.job, self.historico, self.codigo, self.restam, self.uso = job, historico, como.get("codigos", {}).get(job.nome, 0), como.get("duracao", 2), como.get("uso", 100)
        self.oom = como.get("oom", ())
        self.saida = self.em_curso = self.limite = None

    def faltou_memoria(self):
        return self.job.nome in self.oom

    def poll(self):
        self.restam -= 1
        if self.restam <= 0:
            self.historico.append(("fim", self.job.nome))
            return self.codigo
        return None

    def uso_mb(self):
        return self.uso

    def parar(self):
        self.historico.append(("parou", self.job.nome))

    def ultimas_linhas(self):
        return ["quebrou"]


def rodar(jobs, limite, sistema=sistema_folgado, **como):
    historico, simultaneos = [], []
    ativos = []

    def iniciar(job):
        historico.append(("inicio", job.nome))
        h = Falso(job, historico, como)
        ativos.append(h)
        return h

    def dormir(_):
        simultaneos.append(sum(1 for h in ativos if h.restam > 0))

    feitos = paralelo_exec.executar(jobs, limite, iniciar, paralelo_exec.Ambiente(sistema, dormir))
    return feitos, historico, simultaneos


@exige_numpy
class Plano(unittest.TestCase):
    def test_todo_grupo_pedido_cai_em_algum_job(self):
        jobs = paralelo_plano.planejar(TUDO)
        cobertos = {g for j in jobs for g in j.so}
        self.assertEqual(set(TUDO), cobertos)

    def test_mutante_memoria_da_transcricao(self):
        jobs = paralelo_plano.planejar(TUDO)
        self.assertEqual("ouvido", jobs[0].nome)
        self.assertEqual(["ouvido"], [j.nome for j in jobs if j.mem == "5G"])

    def test_a_parte_de_imagem_de_regras_e_estilo_e_um_job_so_e_espera_a_amostra(self):
        jobs = {j.nome: j for j in paralelo_plano.planejar(TUDO)}
        self.assertEqual(("regras", "estilo"), jobs["telas"].so)
        self.assertEqual(("amostra",), jobs["telas"].deps)
        self.assertNotIn("regras", jobs)
        self.assertNotIn("estilo", jobs)

    def test_mutante_grupo_de_imagem_em_dois_jobs(self):
        for querem in (TUDO, ("regras", "estilo"), ("estilo", "regras", "som")):
            imagem = [g for j in paralelo_plano.planejar(querem) if j.fase == "imagem" for g in j.so if g in ("regras", "estilo")]
            self.assertEqual(sorted(set(imagem)), sorted(imagem))

    def test_regras_sozinha_ou_estilo_sozinho_tambem_vao_para_telas(self):
        for g in ("regras", "estilo"):
            jobs = {j.nome: j for j in paralelo_plano.planejar((g, "som"))}
            self.assertEqual((g,), jobs["telas"].so)
            self.assertEqual((g,), jobs["amostra"].so)

    def test_a_decodificacao_unica_vem_desligada_e_nao_abre_job(self):
        self.assertNotIn("decodificar", [j.nome for j in paralelo_plano.planejar(TUDO)])

    @mock.patch.dict(os.environ, {"CONFERIR_DECODIFICAR_UMA_VEZ": "1"})
    def test_a_decodificacao_unica_abre_um_job_so_quando_dois_grupos_leem_o_cinza(self):
        nomes = lambda *q: [j.nome for j in paralelo_plano.planejar(q)]
        self.assertEqual(nomes("fundo", "dono").count("decodificar"), 1)
        self.assertEqual(nomes("fundo", "revelacao").count("decodificar"), 1)
        for so in (("fundo",), ("dono",), ("revelacao",), ("som", "fala"), ("regras", "estilo")):
            self.assertNotIn("decodificar", nomes(*so))

    @mock.patch.dict(os.environ, {"CONFERIR_DECODIFICAR_UMA_VEZ": "1"})
    def test_mutante_a_decodificacao_unica_nao_espera_ninguem_e_vem_antes_dos_que_leem(self):
        jobs = paralelo_plano.planejar(TUDO)
        nomes = [j.nome for j in jobs]
        self.assertEqual(jobs[nomes.index("decodificar")].deps, ())
        self.assertLess(nomes.index("decodificar"), min(nomes.index(n) for n in ("fundo", "dono", "revelacao")))
        self.assertEqual("decodificar", jobs[nomes.index("decodificar")].fase)

    def test_a_revelacao_espera_o_fundo(self):
        jobs = {j.nome: j for j in paralelo_plano.planejar(TUDO)}
        self.assertEqual(("fundo",), jobs["revelacao"].deps)

    def test_revelacao_sozinha_nao_espera_ninguem(self):
        jobs = {j.nome: j for j in paralelo_plano.planejar(("revelacao", "som"))}
        self.assertEqual((), jobs["revelacao"].deps)

    def test_so_um_grupo_de_imagem_nao_abre_job_de_ouvido(self):
        self.assertEqual(["fundo"], [j.nome for j in paralelo_plano.planejar(("fundo",))])

    def test_cada_job_roda_uma_fase_so(self):
        for j in paralelo_plano.planejar(TUDO):
            self.assertIn(j.fase, ("imagem", "ouvido", "amostra", "decodificar", "mapa_parado", "plano"))

    def test_mapa_parado_nao_espera_a_amostra_e_nao_esta_duplicado(self):
        jobs = {j.nome: j for j in paralelo_plano.planejar(TUDO)}
        self.assertEqual("mapa_parado", jobs["mapa_parado"].fase)
        self.assertEqual(("estilo",), jobs["mapa_parado"].so)
        self.assertEqual((), jobs["mapa_parado"].deps)
        self.assertNotIn("mapa_parado", jobs["telas"].deps)

    def test_com_plano_amostra_e_dono_nao_esperam_o_plano(self):
        jobs = {j.nome: j for j in paralelo_plano.planejar(TUDO, com_plano=True)}
        self.assertEqual("plano", jobs["plano"].fase)
        self.assertEqual((), jobs["plano"].deps)
        self.assertEqual((), jobs["amostra"].deps)
        self.assertEqual((), jobs["dono"].deps)
        self.assertIn("plano", jobs["telas"].deps)
        self.assertIn("plano", jobs["fundo"].deps)
        self.assertIn("plano", jobs["mapa_parado"].deps)
        self.assertIn("plano", jobs["sincronia"].deps)
        self.assertIn("plano", jobs["leves"].deps)


@exige_numpy
class Fusao(unittest.TestCase):
    def item(self, grupo, nome):
        return {"grupo": grupo, "nome": nome, "estado": "ok", "texto": "", "detalhes": []}

    def test_mutante_ordem_da_fusao(self):
        jobs = paralelo_plano.planejar(("som", "regras", "fala", "fundo"))
        por_job = {"leves": [self.item("som", "s1"), self.item("fala", "f-corte")], "telas": [self.item("regras", "r-imagem")], "fundo": [self.item("fundo", "u")], "amostra": [], "decodificar": [], "mapa_parado": [], "plano": [], "ouvido": [self.item("regras", "r-fala"), self.item("fala", "f-fala")]}
        nomes = [i["nome"] for i in paralelo_plano.fundir(jobs, por_job, TUDO)]
        self.assertEqual(["s1", "r-imagem", "r-fala", "f-corte", "f-fala", "u"], nomes)

    def test_mutante_grupo_perdido_na_fusao(self):
        jobs = paralelo_plano.planejar(TUDO)
        por_job = {j.nome: [self.item(j.so[0], f"{j.nome}-{n}") for n in range(3)] for j in jobs}
        junto = paralelo_plano.fundir(jobs, por_job, TUDO)
        self.assertEqual(3 * len(jobs), len(junto))
        self.assertEqual(sorted(i["nome"] for v in por_job.values() for i in v), sorted(i["nome"] for i in junto))

    def test_mutante_ordem_instavel_dentro_do_grupo(self):
        itens = [self.item("som", "b"), self.item("compressao", "a"), self.item("som", "a")]
        self.assertEqual(["a", "b", "a"], [i["nome"] for i in paralelo_plano.ordenar(itens, TUDO)])


@exige_numpy
class Agenda(unittest.TestCase):
    def test_mutante_limite_de_processos_ignorado(self):
        _, _, simultaneos = rodar(paralelo_plano.planejar(TUDO), 3)
        self.assertLessEqual(max(simultaneos), 3)
        self.assertEqual(3, max(simultaneos))

    def test_a_transcricao_comeca_antes_de_todos(self):
        _, historico, _ = rodar(paralelo_plano.planejar(TUDO), 3)
        self.assertEqual(("inicio", "ouvido"), historico[0])

    def test_mutante_dependencia_ignorada(self):
        _, historico, _ = rodar(paralelo_plano.planejar(TUDO), 9)
        for filho, pai in (("telas", "amostra"), ("revelacao", "fundo")):
            self.assertLess(historico.index(("fim", pai)), historico.index(("inicio", filho)))

    def test_todo_job_roda_uma_vez(self):
        jobs = paralelo_plano.planejar(TUDO)
        feitos, historico, _ = rodar(jobs, 2)
        self.assertEqual(sorted(j.nome for j in jobs), sorted(feitos))
        self.assertEqual(len(jobs), len([h for h in historico if h[0] == "inicio"]))

    def test_com_limite_1_roda_um_por_vez(self):
        _, _, simultaneos = rodar(paralelo_plano.planejar(TUDO), 1)
        self.assertLessEqual(max(simultaneos), 1)

    def test_mutante_memoria_livre_ignorada(self):
        _, _, simultaneos = rodar(paralelo_plano.planejar(TUDO), 3, sistema=lambda: paralelo_exec.Folga(4500, 1.0, 8), uso=0)
        self.assertEqual(1, max(simultaneos))

    def test_mutante_carga_ignorada(self):
        _, _, simultaneos = rodar(paralelo_plano.planejar(TUDO), 3, sistema=lambda: paralelo_exec.Folga(20000, 40.0, 8))
        self.assertEqual(1, max(simultaneos))

    def test_mutante_job_que_quebra_engolido(self):
        with self.assertRaises(ErroDeConferencia) as erro:
            rodar(paralelo_plano.planejar(TUDO), 3, codigos={"fundo": 2}, duracao=3)
        self.assertIn("fundo", str(erro.exception))

    def test_codigo_1_e_so_reprovacao_e_nao_quebra(self):
        feitos, _, _ = rodar(paralelo_plano.planejar(TUDO), 3, codigos={"leves": 1})
        self.assertIn("leves", feitos)

    def test_dependencia_que_nunca_chega_nao_trava_para_sempre(self):
        orfao = paralelo_plano.Job("x", ("som",), "imagem", deps=("nao-existe",))
        with self.assertRaises(ErroDeConferencia):
            rodar([orfao], 3)


@exige_numpy
class Orquestra(unittest.TestCase):
    def setUp(self):
        self.args = SimpleNamespace(video="v.mp4", parte=None, raiz=".", comando_montar=None, prosodia=None, soltas=None, aprovado=None, legendas=None, ouvido="o.json", trechos="t", threads=2, pedacos=None, tempos=None)
        self.lancados = []

    def fabrica(self, quebrar=None, sem_arquivo=None):
        itens = {"ouvido": [("regras", "frase")], "leves": [("som", "volume"), ("fala", "altura")], "fundo": [("fundo", "x")], "amostra": [], "decodificar": [], "mapa_parado": [("estilo", "mp")], "plano": [], "dono": [("dono", "d")], "telas": [("regras", "borda"), ("estilo", "e")], "sincronia": [("sincronia", "s")], "revelacao": [("revelacao", "r")], "tudo": [("fundo", "x")], "piscada": [("piscada", "p")]}

        def criar(job, prefixo, app, pasta):
            self.lancados.append((job, prefixo, app))
            h = Falso(job, [], {"codigos": {quebrar: 2}})
            h.saida = os.path.join(pasta, f"{job.nome}.json")
            h.resumo = lambda: {"job": job.nome, "grupos": list(job.so), "fase": job.fase, "segundos": 1.0, "pico_rss_mb": 1, "pico_cgroup_mb": 1}
            if job.nome != sem_arquivo:
                with open(h.saida, "w", encoding="utf-8") as f:
                    json.dump({"itens": [{"grupo": g, "nome": n, "estado": "ok", "texto": "", "detalhes": []} for g, n in itens[job.nome]]}, f)
            return h

        return criar

    def correr(self, op=None, **como):
        op = op or Opcoes(cache="")
        return paralelo.conferir("v.mp4", op, self.args, paralelo.Sessao(TUDO, 3, None, self.fabrica(**como), lambda _: None))

    def test_mutante_relatorio_junto_perde_ou_troca_grupo(self):
        rel = self.correr()
        self.assertEqual(["som", "regras", "regras", "sincronia", "estilo", "estilo", "fala", "fundo", "revelacao", "dono", "piscada"], [i["grupo"] for i in rel.itens])

    def test_mutante_job_sem_relatorio_vira_grupo_a_menos(self):
        with self.assertRaises(ErroDeConferencia) as erro:
            self.correr(sem_arquivo="sincronia")
        self.assertIn("sincronia", str(erro.exception))

    def test_cada_job_leva_a_rodada_das_experimentais_so_quando_pedida(self):
        for pedida in (False, True):
            self.lancados.clear()
            self.args.experimentais = pedida
            self.correr()
            self.assertEqual([("--experimentais" in app) for _, _, app in self.lancados], [pedida] * len(self.lancados))

    def test_job_que_sai_com_erro_e_erro(self):
        with self.assertRaises(ErroDeConferencia):
            self.correr(quebrar="telas")

    def test_cada_job_recebe_so_a_fase_e_a_memoria_dele(self):
        self.correr()
        por = {j.nome: (j, app) for j, _, app in self.lancados}
        app = por["ouvido"][1]
        self.assertEqual("ouvido", app[app.index("--fase") + 1])
        self.assertIn("--ouvido", app)
        self.assertEqual("1", app[app.index("--paralelo") + 1])
        self.assertNotIn("--ouvido", por["fundo"][1])
        self.assertEqual("4", por["fundo"][1][por["fundo"][1].index("--pedacos") + 1])
        self.args.pedacos = 3
        self.lancados.clear()
        self.correr()
        fundo = [app for j, _, app in self.lancados if j.nome == "fundo"][0]
        self.assertEqual("3", fundo[fundo.index("--pedacos") + 1])
        self.assertIn("--sem-mapa-parado", por["telas"][1])
        self.assertEqual("mapa_parado", por["mapa_parado"][1][por["mapa_parado"][1].index("--fase") + 1])

    def test_sem_cache_os_processos_dividem_uma_pasta_temporaria(self):
        self.correr()
        caches = {app[app.index("--cache") + 1] for _, _, app in self.lancados}
        self.assertEqual(1, len(caches))
        self.assertTrue(caches.pop())

    def test_com_cache_a_pasta_do_dono_e_repassada(self):
        self.correr(Opcoes(cache="/c"))
        self.assertEqual({"/c"}, {app[app.index("--cache") + 1] for _, _, app in self.lancados})

    def test_um_grupo_so_roda_num_unico_processo_supervisionado(self):
        rel = paralelo.conferir("v.mp4", Opcoes(so=("fundo",)), self.args, paralelo.Sessao(TUDO, 3, None, self.fabrica(), lambda _: None))
        self.assertEqual(["tudo"], [j.nome for j, _, _ in self.lancados])
        (_, _, app) = self.lancados[0]
        self.assertEqual(["fundo", ""], [app[app.index("--so") + 1], app[app.index("--fase") + 1]])
        self.assertEqual(["fundo"], [i["grupo"] for i in rel.itens])

    def test_todo_scope_leva_um_nome_so_dele_para_o_pai_perguntar_ao_systemd_depois(self):
        from unittest import mock

        with mock.patch.object(paralelo_exec, "com_systemd", return_value=True):
            self.correr()
            paralelo.conferir("v.mp4", Opcoes(), self.args, paralelo.Sessao(TUDO, 1, None, self.fabrica(), lambda _: None))
        unidades = [a for _, prefixo, _ in self.lancados for a in prefixo if a.startswith("--unit=conferir-")]
        self.assertEqual(len(unidades), len(self.lancados))
        self.assertEqual(len(set(unidades)), len(unidades))

    def test_paralelo_1_tambem_roda_num_unico_processo_supervisionado(self):
        paralelo.conferir("v.mp4", Opcoes(), self.args, paralelo.Sessao(TUDO, 1, None, self.fabrica(), lambda _: None))
        self.assertEqual(["tudo"], [j.nome for j, _, _ in self.lancados])

    def test_os_tempos_vao_para_o_arquivo(self):
        with tempfile.TemporaryDirectory() as pasta:
            self.args.tempos = os.path.join(pasta, "t.json")
            self.correr()
            with open(self.args.tempos, encoding="utf-8") as f:
                dado = json.load(f)
        self.assertEqual(10, len(dado["jobs"]))
        self.assertEqual(3, dado["paralelo"])

    def test_transcricao_vai_para_o_relatorio_e_json(self):
        from scripts.video.conferir import principal
        rel = self.correr()
        rel.transcricao = "pc (windows-pc, cuda-float16)"
        self.assertIn("Transcrição: pc (windows-pc, cuda-float16).", principal.texto_do_relatorio(rel, "v.mp4"))
        with tempfile.TemporaryDirectory() as pasta:
            video = os.path.join(pasta, "v.mp4")
            saida = os.path.join(pasta, "r.json")
            with open(video, "wb") as f:
                f.write(b"x")
            principal.gravar(rel, video, saida)
            with open(saida, encoding="utf-8") as arq:
                self.assertEqual(json.load(arq)["transcricao"], "pc (windows-pc, cuda-float16)")


if __name__ == "__main__":
    unittest.main()
