import copy
import json
import unittest
import unittest.mock
from pathlib import Path
from types import SimpleNamespace

from scripts.video.conferir import uma_fonte
from scripts.video.montar.exige_numpy import NO_CI, TEM_NUMPY, exige_numpy

if TEM_NUMPY or NO_CI:
    from scripts.video.conferir import test_mapa_e_motion
    from scripts.video.conferir.base import FALHA, OK, Relatorio

ASTRA = {"arquivo": "/x/mapas-estilo-astra/astra-v3/mapas-v71.mp4"}
AVISO = [1816, 1040, 1916, 1076]


def motion(cena=2, **muda):
    return {"nome": "rótulos", "cena": cena, "de": {"trecho": 3}, "ate": {"trecho": 4}, "elementos": [{"tipo": "texto", "texto": "oi"}], **muda}


def parte(motions=(), coberturas=(), pintar=None, mapa=ASTRA):
    return {"cenas": {"1": {"nome": "Abertura", "mapa": {"arquivo": "mapas/v5/cena-1.mp4"}}, "2": {"nome": "Mapa", "mapa": mapa}},
            "trechos": [], "motions": list(motions), "coberturas": list(coberturas), "pintar": {"gravacao": pintar or [[0, 0, 130, 46]]}}


TELAS = {"camera": {"zoom": "quadro"}, "mapa": {"zoom": "dono"}, "mapa cheio": {"zoom": "nenhum", "conta_como": "mapa"}, "demo": {"zoom": "quadro", "conta_como": "mapa"}, "terminal": {"zoom": "quadro"}}
EDICAO = Path("/home/factory/edicao-padrao")
DADOS = Path(__file__).parent / "dados"
CONGELADAS = {"parte-1-v7.1c-render-3.json"}


def trecho(i, inicio, fim, tela="terminal", **resto):
    return {"i": i, "cena": 2, "inicio": inicio, "fim": fim, "tela": tela, "texto": "", **resto}


def bruto(t):
    return {"arquivo": "/x/sf.mp4", "cena": t["cena"], "inicio": t["inicio"], "fim": t["fim"], "tela": t["tela"], "texto": t["texto"]}


def com_mapa(ancoras=(), coberturas=()):
    return {**parte(coberturas=coberturas), "telas": TELAS, "cenas": {"2": {"nome": "Mapa", "mapa": {**ASTRA, "ancoras": [list(a) for a in ancoras]}}}}


def cobertura(cena=2):
    return {"cena": cena, "de": "You describe", "imagem": "mapas/v5/cena-2.png"}


class UmaFontePorCena(unittest.TestCase):
    def test_cena_com_camada_do_astra_conta_como_astra_sem_precisar_de_mapa(self):
        self.assertTrue(uma_fonte.cena_do_astra({"camada": {"render": "p2/render.py"}}))
        self.assertFalse(uma_fonte.cena_do_astra({"camada": {}}))
        self.assertFalse(uma_fonte.cena_do_astra({"mapa": {"arquivo": "mapas/v5/cena-1.mp4"}}))
        self.assertEqual(list(uma_fonte.cenas_do_astra({"cenas": {"2": {"camada": {"render": "r"}}, "3": {}}})), [2])

    def test_motion_que_desenha_numa_cena_do_astra_reprova_e_diz_cena_e_nome(self):
        achados = uma_fonte.achados_de_uma_fonte(parte([motion()]))
        self.assertEqual(len(achados), 1)
        self.assertIn("cena 2 (Mapa)", achados[0])
        self.assertIn("“rótulos” desenha texto", achados[0])
        self.assertIn("de 3 a 4", achados[0])

    def test_mutante_motion_so_de_video_ou_em_cena_sem_astra_passa(self):
        video = motion(elementos=[{"tipo": "video", "arquivo": "logo.mov"}])
        self.assertEqual(uma_fonte.achados_de_uma_fonte(parte([video])), [])
        self.assertEqual(uma_fonte.achados_de_uma_fonte(parte([motion(cena=1)])), [])
        self.assertEqual(uma_fonte.achados_de_uma_fonte(parte([motion()], mapa={"arquivo": "mapas/v5/cena-2.mp4"})), [])

    def test_motion_de_video_com_imagem_do_mapa_antigo_reprova(self):
        achados = uma_fonte.achados_de_uma_fonte(parte([motion(elementos=[], imagem={"arquivo": "mapas/v5/cena-2.png"})]))
        self.assertIn("imagem do mapa antigo", achados[0])

    def test_mutante_cobertura_do_tldraw_na_cena_do_astra_reprova_e_na_outra_passa(self):
        self.assertEqual(len(uma_fonte.achados_de_uma_fonte(parte(coberturas=[cobertura()]))), 1)
        self.assertEqual(uma_fonte.achados_de_uma_fonte(parte(coberturas=[cobertura(1)])), [])

    def test_cobertura_que_toca_o_video_do_mapa_pronto_da_cena_passa_sem_imagem(self):
        do_mapa = {k: v for k, v in cobertura().items() if k != "imagem"} | {"do_mapa": True}
        self.assertEqual(uma_fonte.achados_de_uma_fonte(parte(coberturas=[do_mapa])), [])

    def test_cobertura_com_imagem_do_mapa_do_astra_da_propria_cena_passa_e_a_de_outra_pasta_reprova(self):
        propria = {**cobertura(), "imagem": "/x/mapas-estilo-astra/astra-v3/coberturas/cena-2.png"}
        self.assertEqual(uma_fonte.achados_de_uma_fonte(parte(coberturas=[propria])), [])
        for imagem in ("/x/mapas-estilo-astra/astra-v2/cena-2.png", "/x/mapas-estilo-astra/astra-v3-velho/cena-2.png", "mapas/v5/cena-2.png"):
            self.assertEqual(len(uma_fonte.achados_de_uma_fonte(parte(coberturas=[{**propria, "imagem": imagem}]))), 1, imagem)

    def test_cobertura_em_cena_so_com_camada_reprova_sem_quebrar(self):
        self.assertFalse(uma_fonte.imagem_do_astra_da_cena(cobertura(), {"camada": {"render": "p2/render.py"}}))

    def test_a_v71_limpa_nao_da_falso_alarme(self):
        limpa = parte([motion(elementos=[{"tipo": "video"}])], pintar=[AVISO])
        self.assertEqual(uma_fonte.achados_de_uma_fonte(limpa) + uma_fonte.achados_do_aviso(limpa, AVISO), [])


class AvisoDoTldraw(unittest.TestCase):
    def test_astra_sem_caixa_sobre_o_aviso_reprova_e_lista_as_cenas(self):
        achados = uma_fonte.achados_do_aviso(parte(), AVISO)
        self.assertEqual(len(achados), 1)
        self.assertIn("as cenas 2 são do Astra", achados[0])

    def test_mutante_caixa_que_cobre_o_aviso_passa_e_a_que_deixa_um_pixel_de_fora_reprova(self):
        self.assertEqual(uma_fonte.achados_do_aviso(parte(pintar=[[1800, 1030, 1920, 1080]]), AVISO), [])
        self.assertEqual(len(uma_fonte.achados_do_aviso(parte(pintar=[[1817, 1030, 1920, 1080]]), AVISO)), 1)
        self.assertEqual(len(uma_fonte.achados_do_aviso(parte(pintar=[[1800, 1030, 1915, 1080]]), AVISO)), 1)
        self.assertEqual(len(uma_fonte.achados_do_aviso(parte(pintar=[[1800, 1030, 1920, 1075]]), AVISO)), 1)
        self.assertEqual(len(uma_fonte.achados_do_aviso(parte(pintar=[[1800, 1041, 1920, 1080]]), AVISO)), 1)

    def test_sem_cena_do_astra_o_aviso_pode_ficar(self):
        self.assertEqual(uma_fonte.achados_do_aviso(parte(mapa={"arquivo": "mapas/v5/cena-2.mp4"}), AVISO), [])

    def test_a_caixa_do_aviso_vem_do_estilo_do_mapa(self):
        self.assertEqual(uma_fonte.aviso_do_tldraw(), AVISO)


class MapaCobreTodoTrecho(unittest.TestCase):
    def achar(self, cfg, *trechos):
        return uma_fonte.achados_de_cobertura_do_mapa(cfg, list(trechos))

    def test_trecho_de_terminal_fora_de_cobertura_reprova_com_cena_e_tempos(self):
        achados = self.achar(com_mapa([(10, 12, 5, 1.0)]), trecho(0, 20.0, 26.5))
        self.assertEqual(len(achados), 1)
        self.assertTrue(achados[0].startswith("cena 2: de 0:20.00 a 0:26.50 a tela gravada (terminal/navegador) aparece crua"))

    def test_ancora_nao_da_credito_tela_de_mapa_passa_e_terminal_demo_e_mapa_cheio_reprovam(self):
        self.assertEqual(self.achar(com_mapa([(19, 21, 5, 1.0)]), trecho(0, 20.0, 26.5, "mapa")), [])
        self.assertEqual(len(self.achar(com_mapa([(19, 21, 5, 1.0)]), trecho(0, 20.0, 26.5, "terminal"))), 1)
        self.assertEqual(len(self.achar(com_mapa([(19, 21, 5, 1.0)]), trecho(0, 20.0, 26.5, "demo"))), 1)
        self.assertEqual(len(self.achar(com_mapa([(19, 21, 5, 1.0)]), trecho(0, 20.0, 26.5, "mapa cheio"))), 1)

    def test_cobertura_do_mapa_pronto_sem_imagem_tapa_o_trecho_como_a_de_imagem(self):
        lista = [trecho(0, 20, 26, texto="you describe it"), trecho(1, 40, 46, texto="the end")]
        com_imagem = [{"cena": 2, "de": "You describe", "imagem": "m.png", "ate": "describe it"}]
        do_mapa = [{"cena": 2, "de": "You describe", "do_mapa": True, "ate": "describe it"}]
        self.assertEqual(self.achar(com_mapa(coberturas=com_imagem), *lista), self.achar(com_mapa(coberturas=do_mapa), *lista))
        self.assertEqual(len(self.achar(com_mapa(coberturas=do_mapa), *lista)), 1)

    def test_cobertura_so_vale_por_inteiro_vez_e_palavra_inteira(self):
        lista = [trecho(0, 20, 26, texto="you describe it"), trecho(1, 30, 36, texto="so you describe it again"), trecho(2, 40, 46, texto="then merged now"), trecho(3, 50, 56, texto="the end")]

        def crus(**cob):
            achados = self.achar(com_mapa(coberturas=[{"cena": 2, "de": "You describe", "imagem": "m.png", **cob}]), *lista)
            return sorted(int(a.split("(trecho ")[1].split(",")[0]) for a in achados)

        self.assertEqual(crus(), [])
        self.assertEqual(crus(vez=2), [1, 2])
        self.assertEqual(crus(vez=3), [1, 2, 3, 4])
        self.assertEqual(crus(de="describe it again"), [1, 2])
        self.assertEqual(crus(de="described"), [1, 2, 3, 4])
        self.assertEqual(crus(ate="then merged"), [3, 4])
        self.assertEqual(crus(ate="merged now"), [4])
        self.assertEqual(crus(ate="nunca dito"), [2, 3, 4])
        outra = self.achar(com_mapa(coberturas=[{"cena": 3, "de": "You describe", "imagem": "m.png"}]), *lista)
        self.assertEqual(len(outra), 4)

    def test_mutante_rosto_tela_de_mapa_cena_sem_astra_e_trecho_curto_passam(self):
        cfg = com_mapa([(19, 27, 5, 1.0)])
        self.assertEqual(self.achar(cfg, trecho(0, 20, 26, "camera")), [])
        self.assertEqual(self.achar(cfg, trecho(0, 20, 26, "mapa"), trecho(1, 30, 36, "camera")), [])
        cfg["telas"] = {**TELAS, "rosto2": {"zoom": "quadro", "conta_como": "camera"}}
        self.assertEqual(self.achar(cfg, trecho(0, 20, 26, "rosto2")), [])
        self.assertEqual(self.achar(cfg, trecho(0, 20, 20.1)), [])
        self.assertEqual(len(self.achar(cfg, trecho(0, 20, 20.11))), 1)
        cfg["cenas"]["2"]["mapa"]["arquivo"] = "mapas/v5/cena-2.mp4"
        self.assertEqual(self.achar(cfg, trecho(0, 20, 26)), [])

    def test_trechos_da_lista_aplicam_ajustes_e_tela_de(self):
        cfg = {**com_mapa(), "tela_padrao": "camera", "tela_de": [{"arquivo": "sf", "de": 10, "ate": 30, "tela": "terminal"}],
               "trechos": [{"cena": 2, "inicio": 20, "fim": 26, "arquivo": "/x/sf.mp4", "texto": "a"}, {"cena": 2, "inicio": 1, "fim": 2, "arquivo": "/x/sf.mp4", "usar": False}, {"cena": 2, "inicio": 50, "fim": 56, "arquivo": "/x/sf.mp4"}],
               "ajustes": [{"trecho": 2, "inicio": 50, "muda": {"fim": 58}}]}
        lista = uma_fonte.trechos_da_lista(cfg, "/x")
        self.assertEqual([(t["tela"], t["fim"]) for t in lista], [("terminal", 26.0), ("camera", 58.0)])

    def dado_real(self, nome, sem_coberturas=False, terminal_nos=()):
        arq = DADOS / nome if nome in CONGELADAS else EDICAO / "partes" / nome
        if not arq.is_file():
            self.skipTest("a edição do dono não está nesta máquina")
        cfg = json.loads(arq.read_text(encoding="utf-8"))
        cfg["coberturas"] = [] if sem_coberturas else cfg["coberturas"]
        for aj in cfg["ajustes"]:
            if aj["trecho"] in terminal_nos:
                aj["muda"]["tela"] = "terminal"
        return [a.split(" a tela")[0] for a in uma_fonte.achados_de_cobertura_do_mapa(cfg, uma_fonte.trechos_da_lista(cfg, EDICAO))]

    def test_dado_real_v71_sem_a_cobertura_reprova_a_cena_2_e_com_ela_passa(self):
        sem = [a for a in self.dado_real("parte-1-v7.1.json", sem_coberturas=True) if a.startswith("cena 2:")]
        self.assertEqual(sem, ["cena 2: de 13:30.95 a 13:36.45", "cena 2: de 14:09.19 a 14:17.46"])
        self.assertEqual(self.dado_real("parte-1-v7.1.json"), [])
        self.assertEqual(self.dado_real("parte-1-v7.1-mapas-antigos.json"), [])

    def test_terminal_posto_em_tela_de_mapa_continua_cru_mas_rosto_e_mapa_de_origem_nao(self):
        cfg = com_mapa()
        cfg["trechos"] = [{"arquivo": "/x/sf.mp4", "cena": 2, "inicio": 20, "fim": 26, "tela": "terminal", "texto": "a"},
                          {"arquivo": "/x/sf.mp4", "cena": 2, "inicio": 30, "fim": 36, "tela": "mapa", "texto": "b"},
                          {"arquivo": "/x/sf.mp4", "cena": 2, "inicio": 40, "fim": 46, "tela": "camera", "texto": "c"},
                          {"arquivo": "/x/sf.mp4", "cena": 2, "inicio": 50, "fim": 56, "tela": "terminal", "texto": "d"}]
        cfg["ajustes"] = [{"trecho": n, "inicio": i, "muda": {"tela": "mapa"}} for n, i in ((1, 20), (3, 40), (4, 50))]
        achados = uma_fonte.achados_de_cobertura_do_mapa(cfg, uma_fonte.trechos_da_lista(cfg, "/x"))
        self.assertEqual([a.split(" a tela")[0] for a in achados], ["cena 2: de 0:20.00 a 0:26.00", "cena 2: de 0:50.00 a 0:56.00"])
        cfg["coberturas"] = [{"cena": 2, "de": "d", "imagem": "m.png"}]
        achados = uma_fonte.achados_de_cobertura_do_mapa(cfg, uma_fonte.trechos_da_lista(cfg, "/x"))
        self.assertEqual(len(achados), 1)

    def test_dado_real_v71c_render_3_reprova_os_trechos_8_e_9_postos_em_tela_de_mapa(self):
        esperado = ["cena 2: de 13:30.95 a 13:36.45", "cena 2: de 14:09.19 a 14:17.46"]
        self.assertEqual(self.dado_real("parte-1-v7.1c-render-3.json"), esperado)

    def test_mutante_dado_real_v71c_com_os_trechos_8_e_9_de_volta_a_terminal_reprova(self):
        achados = self.dado_real("parte-1-v7.1c-render-3.json", terminal_nos=(8, 9))
        self.assertEqual(achados, ["cena 2: de 13:30.95 a 13:36.45", "cena 2: de 14:09.19 a 14:17.46"])


@exige_numpy
class Conferir(unittest.TestCase):
    def rodar(self, cfg, trechos=()):
        c = SimpleNamespace(rel=Relatorio(), parte=SimpleNamespace(cfg={**copy.deepcopy(cfg), "trechos": [bruto(t) for t in trechos]}, raiz="."))
        uma_fonte.conferir_uma_fonte(c)
        return [i["estado"] for i in c.rel.itens]

    def test_trava_de_verdade_nas_duas_checagens(self):
        self.assertEqual(self.rodar(parte([motion()])), [FALHA, FALHA, OK])
        self.assertEqual(self.rodar(parte(pintar=[AVISO])), [OK, OK, OK])

    def test_v71_limpa_passa_em_14_15_e_16(self):
        limpa = parte([motion(elementos=[{"tipo": "video"}])], pintar=[AVISO])
        sem_movimento = test_mapa_e_motion.cena(revelacao=0, motions=(), astra=uma_fonte.cena_do_astra(limpa["cenas"]["2"]))
        self.assertEqual(test_mapa_e_motion.avaliar({2: sem_movimento})[0], [])
        self.assertEqual(self.rodar(limpa), [OK, OK, OK])

    def test_a_terceira_trava_reprova_o_trecho_cru_e_passa_em_tela_de_mapa(self):
        cfg = com_mapa([(19, 21, 5, 1.0)])
        cfg["pintar"] = {"gravacao": [AVISO]}
        self.assertEqual(self.rodar(cfg, [trecho(0, 20, 26, "mapa")])[-1], OK)
        self.assertEqual(self.rodar(cfg, [trecho(0, 50, 56)])[-1], FALHA)

    def test_a_linha_de_comando_sai_com_1_na_v71_suja_e_0_na_limpa(self):
        pasta = Path(__import__("tempfile").mkdtemp())
        sujo, limpo = pasta / "suja.json", pasta / "limpa.json"
        sujo.write_text(json.dumps(parte([motion()])), encoding="utf-8")
        limpo.write_text(json.dumps(parte(pintar=[AVISO])), encoding="utf-8")
        with unittest.mock.patch("builtins.print"):
            self.assertEqual((uma_fonte.main(sujo), uma_fonte.main(limpo)), (1, 0))


if __name__ == "__main__":
    unittest.main()
