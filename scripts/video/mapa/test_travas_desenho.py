import copy
import json
import unittest

from scripts.video.mapa import desenho, formas, travas_desenho

CENA_4 = desenho.AQUI / "exemplos" / "parte-1-cena-4.json"
PAGINA = desenho.PAGINA


def cena_4():
    return json.loads(CENA_4.read_text(encoding="utf-8"))


def peca(documento, texto):
    return next(f for f in formas.pecas(documento) if formas.texto(f) == texto)


def etiquetas(documento, parte):
    return [f for f in formas.pecas(documento) if f["meta"].get("papel") == "etiqueta" and f["meta"]["parte"] == parte]


def nova(documento, tipo, ret, props):
    x, y, w, h = ret
    base = {"frame": {"w": w, "h": h},
            "geo": {"geo": "rectangle", "w": w, "h": h, "dash": "draw", "fill": "none", "size": "l", "scale": 1, "font": "draw", "labelColor": "black"},
            "arrow": {"start": {"x": 0, "y": 0}, "end": {"x": w, "y": h}, "size": "xl", "scale": 1, "arrowheadStart": "none", "arrowheadEnd": "none"},
            "line": {"points": {"a1": {"x": 0, "y": 0}, "a2": {"x": w, "y": h}}, "size": "xl", "scale": 1}}[tipo]
    forma = {"id": f"shape:nova-{len(documento['records'])}", "typeName": "shape", "type": tipo, "x": x, "y": y, "parentId": PAGINA,
             "meta": {"parte": "agents", "papel": "marcador", "passo": 1}, "props": {"color": "violet", **base, **props}}
    documento["records"].append(forma)
    return forma


class MutantesDoDesenho(unittest.TestCase):
    def setUp(self):
        self.estilo = desenho.estilo()
        self.certo, _ = desenho.desenhar(cena_4())

    def achados(self, trava, muda=None, estilo_do_desenho=None):
        documento = copy.deepcopy(self.certo)
        if estilo_do_desenho:
            documento, _ = desenho.desenhar(cena_4(), estilo_do_desenho)
        if muda:
            muda(documento)
        return travas_desenho.TRAVAS[trava](documento, self.estilo)

    def com(self, texto, caminho, valor):
        def muda(documento):
            alvo = peca(documento, texto)
            for chave in caminho[:-1]:
                alvo = alvo[chave]
            alvo[caminho[-1]] = valor
        return muda

    def um(self, achados, *trechos):
        self.assertEqual(len(achados), 1, achados)
        for trecho in trechos:
            self.assertIn(trecho, achados[0])

    def test_o_desenho_do_padrao_passa_em_todas(self):
        self.assertEqual(travas_desenho.conferir(self.certo, self.estilo), [])
        self.assertEqual(len(travas_desenho.TRAVAS), 8)

    def test_mutante_paleta_cor_recheio_letra_e_cor_de_cada_parte(self):
        trava = "paleta-do-mapa"
        self.assertEqual(self.achados(trava), [])
        self.um(self.achados(trava, self.com("Who does the work.", ("props", "color"), "yellow")), "'Who does the work.'", "cor 'yellow' fora da paleta")
        self.assertEqual(self.achados(trava, self.com("Agents", ("props", "color"), "light-blue")), [])
        self.assertIn("cor 'light-violet' fora da paleta", self.achados(trava, self.com("Agents", ("props", "color"), "light-violet"))[0])
        self.um(self.achados(trava, self.com("Who does the work.", ("props", "font"), "sans")), "letra 'sans'")
        self.um(self.achados(trava, self.com("Who does the work.", ("props", "size"), "xxl")), "tamanho 'xxl'")
        self.um(self.achados(trava, self.com("Who does the work.", ("props", "color"), "green")), "sub em 'green'", "'grey'")
        self.um(self.achados(trava, self.com("Agents", ("props", "color"), "black")), "'Agents'", "título em 'black'")
        self.um(self.achados(trava, self.com("Agents", ("props", "color"), "grey")), "título em 'grey'")
        self.um(self.achados(trava, self.com("checks", ("props", "color"), "grey")), "rotulo em 'grey'", "'black'")
        repetida = self.achados(trava, self.com("Triggers", ("props", "color"), "violet"))
        self.assertEqual(len(repetida), 6, repetida)
        self.assertIn("'Triggers': a cor 'violet' já é de outra parte", repetida[0])
        self.um(self.achados(trava, lambda d: etiquetas(d, "brakes")[2]["props"].update(color="orange")), "etiqueta em 'orange'", "'green'")
        self.um(self.achados(trava, lambda d: etiquetas(d, "brakes")[2]["props"].update(fill="pattern")), "recheio 'pattern'")
        self.assertEqual(self.achados(trava, lambda d: nova(d, "geo", (1300, 100, 300, 200), {"fill": "solid"})), [])
        self.um(self.achados(trava, lambda d: nova(d, "geo", (1300, 100, 300, 200), {"dash": "solid"})), "traço 'solid' numa caixa")
        self.um(self.achados(trava, lambda d: nova(d, "geo", (1300, 100, 300, 200), {"labelColor": "pink"})), "letra na cor 'pink'")

    def test_mutante_traco_fino_e_letra_pequena(self):
        trava = "mapa-traco-e-letra"
        self.assertEqual(self.achados(trava), [])
        self.um(self.achados(trava, lambda d: etiquetas(d, "brakes")[0]["props"].update(scale=1.0)), "draw em (250, 781)", "traço de 3.0 px", "4.0 px")
        self.assertEqual(self.achados(trava, lambda d: etiquetas(d, "brakes")[0]["props"].update(scale=4 / 3)), [])
        self.um(self.achados(trava, lambda d: etiquetas(d, "brakes")[0]["props"].update(scale=1.33)), "traço de 4.0 px")
        self.um(self.achados(trava, self.com("Who does the work.", ("props", "scale"), 21 / 36)), "'Who does the work.'", "letra de 21.0 px", "26.0 px")
        self.assertEqual(self.achados(trava, self.com("checks", ("props", "scale"), 26 / 24)), [])
        self.um(self.achados(trava, self.com("checks", ("props", "scale"), 25.9 / 24)), "'checks'", "letra de 25.9 px")
        self.um(self.achados(trava, lambda d: nova(d, "geo", (1300, 100, 300, 200), {"size": "m"})), "traço de 3.5 px")
        self.assertEqual(self.achados(trava, lambda d: nova(d, "geo", (1300, 100, 300, 200), {"size": "l"})), [])
        self.um(self.achados(trava, lambda d: nova(d, "arrow", (1300, 100, 300, 0), {"size": "s"})), "arrow em (1300, 100)", "traço de 2.0 px")
        self.um(self.achados(trava, lambda d: nova(d, "geo", (1300, 100, 300, 200), {"richText": desenho.rico("CI"), "scale": 0.9})), "'CI'", "letra de 23.4 px")

    def test_mutante_contraste_do_texto_e_do_titulo(self):
        trava = "mapa-contraste"
        self.assertEqual(self.achados(trava), [])
        self.um(self.achados(trava, self.com("Who does the work.", ("props", "color"), "violet")), "'Who does the work.'", "contraste de 4.04", "4.5 para texto")
        self.um(self.achados(trava, self.com("Agents", ("props", "scale"), 39.9 / 44)), "'Agents'", "4.5 para texto")
        self.assertEqual(self.achados(trava, self.com("Agents", ("props", "scale"), 40 / 44)), [])
        self.um(self.achados(trava, self.com("checks", ("props", "color"), "green")), "'checks'", "contraste de 3.37")
        self.assertEqual(self.achados(trava, self.com("checks", ("props", "color"), "grey")), [])
        self.assertEqual(self.achados(trava, lambda d: etiquetas(d, "brakes")[0]["props"].update(fill="none")), [])
        self.um(self.achados(trava, lambda d: (etiquetas(d, "brakes")[0]["props"].update(fill="none"), peca(d, "checks")["props"].update(color="red"))), "contraste de 4.33")
        rotulo = {"richText": desenho.rico("CI"), "fill": "solid", "color": "orange", "labelColor": "orange", "scale": 1.5}
        self.um(self.achados(trava, lambda d: nova(d, "geo", (1300, 100, 300, 200), rotulo)), "'CI'", "contraste de 4.29", "4.5 para texto")
        self.assertEqual(self.achados(trava, lambda d: nova(d, "geo", (1300, 100, 300, 200), {**rotulo, "size": "xl"})), [])
        self.assertEqual(self.achados(trava, lambda d: nova(d, "geo", (1300, 100, 300, 200), {**rotulo, "fill": "none"})), [])
        roxo = {**rotulo, "color": "violet", "labelColor": "violet", "size": "xl"}
        self.um(self.achados(trava, lambda d: nova(d, "geo", (1300, 100, 300, 200), roxo)), "'CI'", "contraste de 2.85", "3.0 para título")
        cinza = formas.contraste(self.estilo["cores"]["grey"], self.estilo["fundo"]["rgb"])
        self.assertEqual(travas_desenho.contraste(self.certo, dict(self.estilo, minimos=dict(self.estilo["minimos"], contraste_leitura=cinza))), [])
        self.assertEqual(len(travas_desenho.contraste(self.certo, dict(self.estilo, minimos=dict(self.estilo["minimos"], contraste_leitura=cinza + 0.01)))), 3)

    def test_mutante_barra_ao_lado_da_parte(self):
        trava = "mapa-sem-barra-lateral"
        self.assertEqual(self.achados(trava), [])
        self.um(self.achados(trava, lambda d: nova(d, "arrow", (210, 90, 0, 180), {})), "arrow em (210, 90)", "barra de 0 x 180 px")
        self.um(self.achados(trava, lambda d: nova(d, "line", (210, 90, 4, 180), {})), "line em (210, 90)")
        self.um(self.achados(trava, lambda d: nova(d, "geo", (210, 90, 40, 200), {})), "geo em (210, 90)", "barra de 40 x 200 px")
        self.assertEqual(self.achados(trava, lambda d: nova(d, "geo", (210, 90, 41, 200), {})), [])
        self.um(self.achados(trava, lambda d: nova(d, "arrow", (210, 90, 0, 80), {})), "barra de 0 x 80 px")
        self.assertEqual(self.achados(trava, lambda d: nova(d, "arrow", (210, 90, 0, 79), {})), [])
        self.assertEqual(self.achados(trava, lambda d: nova(d, "arrow", (1300, 300, 300, 0), {})), [])
        self.assertEqual(self.achados(trava, lambda d: nova(d, "arrow", (210, 90, 0, 180), {"arrowheadEnd": "arrow"})), [])
        self.assertEqual(self.achados(trava, lambda d: nova(d, "arrow", (210, 90, 0, 180), {"arrowheadStart": "dot"})), [])
        self.um(self.achados(trava, lambda d: nova(d, "arrow", (210, 90, 0, 180), {}).pop("meta")), "barra de 0 x 180 px")
        self.assertEqual(self.achados(trava, lambda d: nova(d, "geo", (1300, 100, 300, 200), {})), [])

    def test_mutante_etiqueta_quadrada_ou_de_outro_raio(self):
        trava = "etiqueta-arredondada"
        self.assertEqual(self.achados(trava), [])
        desvio = max(abs(formas.raio(f, self.estilo) - 0.27) for f in formas.pecas(self.certo) if formas.fechada(f))
        self.assertLess(desvio, 0.01)
        self.assertEqual(travas_desenho.etiqueta_arredondada(self.certo, dict(self.estilo, etiqueta=dict(self.estilo["etiqueta"], tolerancia_do_raio=desvio))), [])

        def com_raio(raio):
            estilo = desenho.estilo()
            estilo["etiqueta"]["raio"] = raio
            return self.achados(trava, estilo_do_desenho=estilo)

        quadradas = com_raio(0.16)
        self.assertEqual(len(quadradas), 11, quadradas)
        self.assertIn("canto de 16% da altura da etiqueta", quadradas[0])
        self.assertIn("o padrão é 27%", quadradas[0])
        self.assertEqual(len(com_raio(0.5)), 11)
        self.assertEqual(len(com_raio(0.31)), 11)
        self.assertEqual(len(com_raio(0.23)), 11)
        self.assertEqual(com_raio(0.29), [])
        self.assertEqual(com_raio(0.25), [])
        rotulo = {"richText": desenho.rico("CI"), "fill": "solid"}
        self.um(self.achados(trava, lambda d: nova(d, "geo", (1300, 100, 120, 56), rotulo)), "'CI'", "canto de 0%", "o retângulo do tldraw sai quadrado")
        self.um(self.achados(trava, lambda d: nova(d, "geo", (1300, 100, 300, 90), rotulo)), "'CI'")
        self.assertEqual(self.achados(trava, lambda d: nova(d, "geo", (1300, 100, 300, 91), rotulo)), [])
        self.assertEqual(self.achados(trava, lambda d: nova(d, "geo", (1300, 100, 120, 56), {"geo": "ellipse"})), [])
        self.um(self.achados(trava, lambda d: etiquetas(d, "brakes")[0]["props"].update(scaleY=0.7)), "draw em (250, 781)")
        self.assertEqual(self.achados(trava, lambda d: [e["props"].update(isClosed=False) for e in etiquetas(d, "brakes")]), [])

    def test_mutante_frame_no_mapa_e_peca_para_fora_da_tela(self):
        trava = "quadro-tela-cheia"
        self.assertEqual(self.achados(trava), [])
        for lado, ret in (("direita", (1830, 500, 100, 50)), ("esquerda", (-10, 500, 100, 50)), ("cima", (900, -10, 100, 50)), ("baixo", (900, 1040, 100, 50))):
            with self.subTest(lado=lado):
                self.um(self.achados(trava, lambda d, r=ret: nova(d, "geo", r, {})), "10 px para fora da tela de 1920 x 1080")
        self.assertEqual(self.achados(trava, lambda d: nova(d, "geo", (1820, 1030, 100, 50), {})), [])
        self.assertEqual(self.achados(trava, lambda d: nova(d, "geo", (0, 0, 100, 50), {})), [])
        self.um(self.achados(trava, self.com("Agents", ("x",), 1712)), "'Agents'", "10 px para fora")
        self.um(self.achados(trava, self.com("Agents", ("x",), 1703)), "'Agents'", "1 px para fora")
        self.assertEqual(self.achados(trava, self.com("Agents", ("x",), 1702)), [])

        def frame(documento, quantas=0):
            moldura = nova(documento, "frame", (0, 0, 1920, 1080), {"name": "Scene 4"})
            for forma in formas.pecas(documento)[:quantas]:
                forma["parentId"] = moldura["id"]

        self.um(self.achados(trava, frame), "1 frame(s) no mapa", "aparecem as duas", "tire o frame")
        com_pecas = self.achados(trava, lambda d: frame(d, 28))
        self.assertEqual(len(com_pecas), 2, com_pecas)
        self.assertIn("28 peça(s) dentro de um frame ou de um grupo: 'Agents', 'Who does the work.', 'Triggers' e mais 25.", com_pecas[1])
        self.assertIn("1 peça(s) dentro de um frame ou de um grupo: 'Agents'.", self.achados(trava, lambda d: frame(d, 1))[1])
        self.assertIn("3 peça(s) dentro de um frame ou de um grupo: 'Agents', 'Who does the work.', 'Triggers'.", self.achados(trava, lambda d: frame(d, 3))[1])
        self.assertEqual(len(self.achados(trava, lambda d: (frame(d), frame(d)))), 1)
        self.um(self.achados(trava, self.com("Agents", ("parentId",), "page:outra")), "1 peça(s) dentro de um frame ou de um grupo: 'Agents'.")
        self.um(self.achados(trava, lambda d: frame(d, 1) or peca(d, "Agents").update(x=1712))[1:], "1 peça(s) dentro")

    def test_mutante_peca_do_mapa_embaixo_da_camera_do_rosto(self):
        trava = "peca-fora-da-camera"
        self.assertEqual(self.achados(trava), [])
        self.assertEqual(self.estilo["canto_da_camera"], [[1168, 698, 1920, 1080]])
        self.um(self.achados(trava, lambda d: nova(d, "geo", (1168, 698, 100, 50), {})), "geo em (1168, 698)", "100 x 50 px embaixo da câmera do rosto", "(1168, 698)")
        self.um(self.achados(trava, lambda d: nova(d, "geo", (1819, 1029, 101, 51), {})), "101 x 51 px")
        self.um(self.achados(trava, lambda d: nova(d, "geo", (1000, 600, 920, 480), {})), "752 x 382 px")
        for ret in ((1068, 698, 100, 50), (1168, 648, 100, 50), (1068, 100, 852, 598), (100, 698, 1068, 382)):
            with self.subTest(fora=ret):
                self.assertEqual(self.achados(trava, lambda d, r=ret: nova(d, "geo", r, {})), [])
        self.um(self.achados(trava, lambda d: nova(d, "geo", (1069, 698, 100, 50), {})), "1 x 50 px")
        self.um(self.achados(trava, lambda d: nova(d, "geo", (1168, 649, 100, 50), {})), "100 x 1 px")
        self.um(self.achados(trava, lambda d: nova(d, "arrow", (1500, 800, 0, 100), {"arrowheadEnd": "arrow"})), "arrow em (1500, 800)", "1 x 100 px")
        self.um(self.achados(trava, lambda d: nova(d, "arrow", (1168, 800, 0, 100), {})), "1 x 100 px")
        self.assertEqual(self.achados(trava, lambda d: nova(d, "arrow", (1167, 800, 0, 100), {})), [])
        self.um(self.achados(trava, lambda d: nova(d, "arrow", (1300, 698, 100, 0), {})), "100 x 1 px")
        self.assertEqual(self.achados(trava, lambda d: nova(d, "arrow", (1300, 697, 100, 0), {})), [])
        sub = "What keeps the garbage out: checks, automated review, human review."
        self.assertEqual(peca(self.certo, sub)["meta"]["caixa"], [895, 82])
        self.assertEqual(self.achados(trava, self.com(sub, ("x",), 273)), [])
        self.um(self.achados(trava, self.com(sub, ("x",), 274)), "'What keeps the garbage out", "1 x 68 px embaixo da câmera")
        self.um(self.achados(trava, lambda d: peca(d, sub)["meta"].pop("caixa")), "82 x 68 px")
        self.um(self.achados(trava, self.com("human review", ("x",), 1100)), "'human review'")
        duas = dict(self.estilo, canto_da_camera=[[1168, 698, 1920, 1080], [0, 0, 400, 150]])
        self.um(travas_desenho.fora_da_camera(self.certo, duas), "'Agents'", "(0, 0)")

    def test_mutante_dois_nomes_novos_no_mesmo_passo(self):
        trava = "um-passo-por-revelacao"
        self.assertEqual(self.achados(trava), [])
        self.um(self.achados(trava, self.com("Triggers", ("meta", "passo"), 1)), "passo 1: revela 2 peças com nome", "'Agents', 'Triggers'")
        self.um(self.achados(trava, self.com("CD", ("meta", "passo"), 15)), "passo 15", "'CI', 'CD'")
        self.assertEqual(self.achados(trava, lambda d: [nova(d, "geo", (1300, 100 + 80 * i, 60, 60), {}) for i in range(3)]), [])
        self.assertEqual(self.achados(trava, lambda d: [e["meta"].update(passo=3) for e in etiquetas(d, "brakes")]), [])
        self.um(self.achados(trava, lambda d: nova(d, "geo", (1300, 100, 300, 200), {"richText": desenho.rico("Slop")})), "'Agents', 'Slop'")
        for ruim in (None, 0, -1, "2", True, 1.5):
            self.um(self.achados(trava, self.com("Brakes", ("meta", "passo"), ruim)), "1 peça(s) sem passo de revelação: 'Brakes'.")
        self.um(self.achados(trava, lambda d: peca(d, "Brakes")["meta"].pop("passo")), "1 peça(s) sem passo de revelação: 'Brakes'.")
        self.um(self.achados(trava, lambda d: etiquetas(d, "brakes")[0].pop("meta")), "1 peça(s) sem passo de revelação: draw em (250, 781).")
        self.um(self.achados(trava, lambda d: [f.pop("meta") for f in formas.pecas(d)]), "28 peça(s) sem passo de revelação: 'Agents', 'Who does the work.', 'Triggers' e mais 25.")


if __name__ == "__main__":
    unittest.main()
