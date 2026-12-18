import copy
import json
import os
import tempfile
import unittest

from scripts.video import pronto_cenas, pronto_mapa, pronto_pc

PONTO = {
    "titulo": "Onde você está", "ideia": "Mostre a tela.", "precisa": [{"mostra": "VS Code", "ouvir": ["code"]}],
    "modelo": ["Okay, so I'm back in VS Code."], "ponte": None, "exata": False,
    "tela": "VS Code", "aponte": "a árvore", "marque": "livre",
    "en": {"idea": "Show the screen.", "screen": "VS Code, PerpetualMiner", "point": "the file tree", "mark": "free", "img": "vs"},
}
def novo(**mudancas):
    return {**copy.deepcopy(PONTO), **mudancas}


MAPA = [
    {"cena": 0, "titulo": "Warm-up", "tela": "", "bloco": "A", "pontos": [{"titulo": "callers", "ideia": "x", "precisa": [], "modelo": ["x"]}]},
    {"cena": 1, "titulo": "Hook", "tela": "VS Code", "bloco": "A", "img_padrao": "vs", "pontos": [
        novo(exata=True),
        novo(titulo="Plan", ponte="And now, the map."),
    ]},
    {"cena": 2, "titulo": "Recap", "tela": "Map, frame 1", "bloco": "B", "img_padrao": "q1", "pontos": [
        novo(en={**PONTO["en"], "img": "q1", "screen": "Map, frame 1/9"}, tela="mapa, quadro 1/9"),
        novo(titulo="Fecho: seam", exata=True, tela="mapa, quadro 1/9", en={**PONTO["en"], "img": "q1"}),
    ]},
]


def pasta_com_imagens(pasta, chaves=("vs", "q1")):
    os.makedirs(os.path.join(pasta, "img"))
    imagens = {chave: [f"{chave}.jpg", "legenda"] for chave in chaves}
    with open(os.path.join(pasta, "img.json"), "w", encoding="utf-8") as arquivo:
        json.dump(imagens, arquivo)
    for chave in chaves:
        with open(os.path.join(pasta, "img", f"{chave}.jpg"), "wb") as arquivo:
            arquivo.write(b"x")


def variante(mudar):
    mapa = copy.deepcopy(MAPA)
    mudar(mapa)
    return mapa


def regras_de(achados):
    return {(a.onde, a.regra) for a in achados}


class MutantesDoMapa(unittest.TestCase):
    def setUp(self):
        self.pasta = tempfile.TemporaryDirectory()
        self.addCleanup(self.pasta.cleanup)
        pasta_com_imagens(self.pasta.name)

    def conferir(self, mapa):
        return pronto_mapa.conferir(mapa, self.pasta.name)

    def test_a_base_limpa_passa(self):
        self.assertEqual(self.conferir(MAPA), [])

    def test_mutante_tirar_a_ponte_de_um_ponto_reprova_e_diz_o_ponto(self):
        achados = self.conferir(variante(lambda m: m[1]["pontos"][1].pop("ponte")))
        self.assertEqual(regras_de(achados), {("c1-p2", "mapa-de-fala-completo")})
        self.assertIn("ponte", achados[0].detalhe)

    def test_mutante_ponto_sem_ideia_ou_sem_o_que_aparece_reprova(self):
        sem_ideia = self.conferir(variante(lambda m: m[1]["pontos"][1]["en"].update(idea="")))
        sem_precisa = self.conferir(variante(lambda m: m[2]["pontos"][0].update(precisa=[])))
        self.assertEqual(regras_de(sem_ideia), {("c1-p2", "mapa-de-fala-completo")})
        self.assertEqual(regras_de(sem_precisa), {("c2-p1", "mapa-de-fala-completo")})

    def test_mutante_frase_exata_fora_da_abertura_e_dos_fechos_reprova(self):
        achados = self.conferir(variante(lambda m: m[1]["pontos"][1].update(exata=True)))
        self.assertEqual(regras_de(achados), {("c1-p2", "mapa-de-fala-completo")})
        self.assertIn("frase exata", achados[0].detalhe)

    def test_a_abertura_e_o_fecho_podem_ser_exatos_e_a_cena_zero_fica_de_fora(self):
        self.assertEqual(self.conferir(MAPA), [])

    def test_mutante_tirar_o_aponte_de_um_ponto_reprova_e_diz_o_ponto(self):
        achados = self.conferir(variante(lambda m: m[1]["pontos"][0]["en"].pop("point")))
        self.assertEqual(regras_de(achados), {("c1-p1", "ponto-com-tela-aponte-marque")})
        self.assertIn("aponte", achados[0].detalhe)

    def test_mutante_ponto_sem_tela_ou_sem_marque_reprova(self):
        sem_tela = self.conferir(variante(lambda m: m[2]["pontos"][0]["en"].update(screen=" ")))
        sem_marque = self.conferir(variante(lambda m: m[2]["pontos"][1]["en"].pop("mark")))
        self.assertEqual(regras_de(sem_tela), {("c2-p1", "ponto-com-tela-aponte-marque")})
        self.assertEqual(regras_de(sem_marque), {("c2-p2", "ponto-com-tela-aponte-marque")})

    def test_mutante_imagem_da_tela_que_nao_existe_no_disco_reprova(self):
        os.remove(os.path.join(self.pasta.name, "img", "q1.jpg"))
        achados = self.conferir(MAPA)
        self.assertEqual(regras_de(achados), {("c2-p1", "ponto-com-tela-aponte-marque"), ("c2-p2", "ponto-com-tela-aponte-marque")})
        self.assertIn("não existe no disco", achados[0].detalhe)

    def test_mutante_ponto_sem_nenhuma_imagem_reprova(self):
        achados = self.conferir(variante(lambda m: (m[1].pop("img_padrao"), m[1]["pontos"][0]["en"].pop("img"))))
        self.assertEqual(regras_de(achados), {("c1-p1", "ponto-com-tela-aponte-marque")})

    def test_mutante_sem_o_img_json_reprova_todo_ponto(self):
        os.remove(os.path.join(self.pasta.name, "img.json"))
        self.assertEqual(len(self.conferir(MAPA)), 4)

    def test_mutante_tela_do_mapa_em_portugues_reprova(self):
        achados = self.conferir(variante(lambda m: m[2]["pontos"][0]["en"].update(screen="Mapa, quadro 1")))
        self.assertEqual(regras_de(achados), {("c2-p1", "mapa-em-ingles")})
        achados = self.conferir(variante(lambda m: m[1]["pontos"][1]["en"].update(point="a árvore de arquivos")))
        self.assertEqual(regras_de(achados), {("c1-p2", "mapa-em-ingles")})

    def test_mutante_titulo_da_cena_em_portugues_reprova(self):
        achados = self.conferir(variante(lambda m: m[1].update(titulo="Não é um mapa, é uma cena")))
        self.assertEqual(regras_de(achados), {("c1", "mapa-em-ingles")})


FONTES = {"mapa de fala": {9, 10, 11, 12}, "treino": {9, 10, 11, 12}, "mapa de prosódia": {9, 10, 11, 12}, "faixa": {9, 10, 11, 12}}


class MutantesDasCenas(unittest.TestCase):
    def conferir(self, **mudancas):
        fontes = {**copy.deepcopy(FONTES), **mudancas}
        return pronto_cenas.conferir({9, 10, 11, 12}, fontes, iguais=("mapa em português",))

    def test_a_base_igual_passa(self):
        self.assertEqual(self.conferir(), [])

    def test_mutante_tirar_a_cena_12_do_treino_reprova_e_diz_treino(self):
        achados = self.conferir(treino={9, 10, 11})
        self.assertEqual(len(achados), 1)
        self.assertEqual(achados[0].onde, "c12")
        self.assertIn("treino", achados[0].detalhe)

    def test_mutante_cena_que_falta_na_faixa_ou_no_mapa_de_prosodia_diz_onde(self):
        self.assertIn("faixa", self.conferir(faixa={9, 10, 11})[0].detalhe)
        self.assertIn("mapa de prosódia", self.conferir(**{"mapa de prosódia": {10, 11, 12}})[0].detalhe)

    def test_mutante_mapa_em_portugues_com_cena_a_mais_ou_a_menos_reprova(self):
        faltando = self.conferir(**{"mapa em português": {9, 10, 11}})
        sobrando = self.conferir(**{"mapa em português": {9, 10, 11, 12, 13}})
        self.assertEqual([a.onde for a in faltando], ["c12"])
        self.assertIn("sobra a cena 13", sobrando[0].detalhe)

    def test_a_prosodia_conta_a_cena_so_quando_toda_frase_dela_tem_entrada(self):
        mapa = [{"cena": 1, "titulo": "A", "pontos": [{"modelo": ["One thing."], "ponte": None}, {"modelo": ["Two things."], "ponte": None}]}]
        todas = [{"frase": "One thing."}, {"frase": "Two things."}]
        self.assertEqual(pronto_cenas.da_prosodia(mapa, todas), {1})
        self.assertEqual(pronto_cenas.da_prosodia(mapa, todas[:1]), set())

    def test_o_intervalo_de_cenas_le_faixa_e_lista(self):
        self.assertEqual(pronto_cenas.intervalo("9-12"), {9, 10, 11, 12})
        self.assertEqual(pronto_cenas.intervalo("1,3-4"), {1, 3, 4})


JANELAS = {"blocos": {
    "A": {"cenas": [1], "janelas": [{"app": "VS Code", "pasta": "C:\\repo", "estado": "Explorer à esquerda"}]},
    "B": {"cenas": [2], "janelas": [{"app": "Chrome de gravação", "abas": [{"aba": 2, "arquivo": "mapa.tldr no tldraw", "url": "https://www.tldraw.com/", "estado": "quadro 1/9"}]}]},
}}


class MutantesDoAbrirNoPc(unittest.TestCase):
    def conferir(self, mudar=lambda a: None):
        abrir = copy.deepcopy(JANELAS)
        mudar(abrir)
        return pronto_pc.conferir(abrir, MAPA)

    def test_a_base_com_janela_para_cada_tela_passa(self):
        self.assertEqual(self.conferir(), [])

    def test_mutante_tirar_a_janela_de_uma_tela_do_mapa_reprova(self):
        achados = self.conferir(lambda a: a["blocos"]["B"]["janelas"].clear())
        self.assertEqual([a.onde for a in achados], ["c2-p1"])
        self.assertIn("não tem janela", achados[0].detalhe)

    def test_mutante_janela_sem_estado_ou_sem_endereco_reprova(self):
        sem_estado = self.conferir(lambda a: a["blocos"]["A"]["janelas"][0].pop("estado"))
        sem_endereco = self.conferir(lambda a: a["blocos"]["B"]["janelas"][0]["abas"][0].update(url="https://example.com", arquivo=""))
        self.assertEqual({a.onde for a in sem_estado}, {"c1-p1"})
        self.assertEqual({a.onde for a in sem_endereco}, {"c2-p1"})

    def test_mutante_bloco_que_falta_ou_que_nao_lista_a_cena_reprova(self):
        sem_bloco = self.conferir(lambda a: a["blocos"].pop("B"))
        sem_cena = self.conferir(lambda a: a["blocos"]["B"].update(cenas=[]))
        self.assertEqual(sem_bloco[0].onde, "bloco B")
        self.assertIn("não lista as cenas [2]", sem_cena[0].detalhe)

    def test_mutante_tela_que_nenhum_app_conhecido_mostra_reprova(self):
        mapa = copy.deepcopy(MAPA)
        mapa[1]["pontos"][0]["tela"] = "OBS, a cena Navegador"
        achados = pronto_pc.conferir(JANELAS, mapa)
        self.assertEqual({a.onde for a in achados}, {"c1-p1"})
        self.assertIn("não é de nenhum app", achados[0].detalhe)


if __name__ == "__main__":
    unittest.main()
