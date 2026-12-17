import hashlib
import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr
from pathlib import Path

from scripts.video.mapa import desenho, formas
from scripts.video.montar.exige_numpy import NO_CI, TEM_NUMPY, exige_numpy

if TEM_NUMPY or NO_CI:
    from scripts.video.montar import motion

CENA_4 = desenho.AQUI / "exemplos" / "parte-1-cena-4.json"
SO_DO_TLDRAW = {"light-blue"}
CONFIRMADO = "619426061486e522d12f76202194c4a9bc39fce8839803d75e4b32a12f667f4e"


def cena_4():
    return json.loads(CENA_4.read_text(encoding="utf-8"))


def redondo(valor):
    if isinstance(valor, float):
        return round(valor, 3)
    if isinstance(valor, dict):
        return {chave: redondo(v) for chave, v in valor.items()}
    if isinstance(valor, list):
        return [redondo(v) for v in valor]
    return valor


def pecas(documento):
    return [r for r in documento["records"] if r.get("typeName") == "shape" and r["type"] != "frame" and r["meta"].get("papel") != "ancora"]


def ancoras(documento):
    return [r for r in documento["records"] if r.get("typeName") == "shape" and r["meta"].get("papel") == "ancora"]


def marca(documento):
    formas = [redondo({chave: f[chave] for chave in ("x", "y", "type", "props")}) for f in pecas(documento)]
    return hashlib.sha256(json.dumps(formas, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


class DesenhoDoPadraoMisto(unittest.TestCase):
    def test_a_cena_4_sai_igual_ao_desenho_que_o_dono_confirmou(self):
        documento, sem_medida = desenho.desenhar(cena_4())
        self.assertEqual(sem_medida, [])
        self.assertEqual(len(pecas(documento)), 28)
        self.assertEqual(marca(documento), CONFIRMADO)

    def test_quatro_ancoras_invisiveis_nos_cantos_fazem_o_zoom_cair_na_tela_inteira(self):
        documento, _ = desenho.desenhar(cena_4())
        quadro, lado = desenho.estilo()["quadro"], desenho.estilo()["ancora"]["lado"]
        achadas = ancoras(documento)
        self.assertEqual(sorted((f["x"], f["y"]) for f in achadas),
                         [(0, 0), (0, quadro["altura"] - lado), (quadro["largura"] - lado, 0), (quadro["largura"] - lado, quadro["altura"] - lado)])
        self.assertEqual({(f["props"]["w"], f["props"]["h"], f["opacity"], f["isLocked"], f["parentId"]) for f in achadas}, {(lado, lado, 0, False, desenho.PAGINA)})
        self.assertEqual(len({f["id"] for f in documento["records"] if f.get("typeName") == "shape"}), 32)
        indices = [f["index"] for f in documento["records"] if f.get("typeName") == "shape"]
        self.assertEqual(indices, sorted(indices))
        self.assertEqual(len(set(indices)), 32)
        self.assertEqual(formas.pecas(documento), [f for f in documento["records"] if f.get("typeName") == "shape" and f not in achadas])

    def test_mudar_o_estilo_muda_o_desenho(self):
        estilo = desenho.estilo()
        estilo["etiqueta"]["raio"] = 0.16
        documento, _ = desenho.desenhar(cena_4(), estilo)
        self.assertNotEqual(marca(documento), CONFIRMADO)

    def test_cada_peca_leva_parte_papel_e_passo(self):
        documento, _ = desenho.desenhar(cena_4())
        metas = [f["meta"] for f in pecas(documento)]
        self.assertTrue(all(m["parte"] and m["papel"] and m["passo"] >= 1 for m in metas))
        self.assertEqual([m["passo"] for m in metas if m["papel"] in ("titulo", "sub", "rotulo")], list(range(1, 18)))
        self.assertEqual(sorted({m["papel"] for m in metas}), ["etiqueta", "rotulo", "sub", "titulo"])

    def test_o_contorno_da_etiqueta_fecha_e_cabe_na_caixa(self):
        pontos = desenho.pontos_do_contorno(120, 56, 0.27 * 56)
        self.assertEqual(pontos[0], pontos[-1])
        self.assertAlmostEqual(min(x for x, _ in pontos), 0, places=6)
        self.assertAlmostEqual(max(x for x, _ in pontos), 120, places=6)
        self.assertAlmostEqual(max(y for _, y in pontos), 56, places=6)

    def test_sem_frame_e_com_a_tela_pintada_na_cor_do_fundo(self):
        documento, _ = desenho.desenhar(cena_4())
        self.assertEqual([r["type"] for r in documento["records"] if r.get("typeName") == "shape" and r["type"] == "frame"], [])
        self.assertEqual({f["parentId"] for f in pecas(documento)}, {desenho.PAGINA})
        self.assertEqual([r["name"] for r in documento["records"] if r["typeName"] == "page"], ["Scene 4 · the three parts"])
        css = desenho.css_da_tela()
        self.assertEqual(css.count("rgb(12, 12, 12)"), 3)
        self.assertIn("--tl-color-background: rgb(12, 12, 12)", css)
        self.assertIn(".tl-background { background-color: rgb(12, 12, 12); }", css)
        self.assertIn("rgb(1, 2, 3)", desenho.css_da_tela({"fundo": {"rgb": [1, 2, 3]}}))

    def test_o_canto_da_camera_cobre_o_recorte_real_do_dono(self):
        estilo = desenho.estilo()
        recorte, (x0, y0, x1, y1) = estilo["recorte_do_dono"], estilo["canto_da_camera"][0]
        self.assertEqual(len(estilo["canto_da_camera"]), 1)
        self.assertLessEqual(x0, recorte["p10"][0])
        self.assertLessEqual(y0, recorte["p10"][1])
        self.assertLessEqual(recorte["p10"][0], recorte["mediana"][0])
        self.assertLessEqual(recorte["p10"][1], recorte["mediana"][1])
        self.assertEqual((x1, y1), (estilo["quadro"]["largura"], estilo["quadro"]["altura"]))

    def test_o_azul_claro_e_a_sexta_cor_de_parte_com_a_cor_do_tldraw(self):
        estilo = desenho.estilo()
        self.assertEqual(estilo["cores_de_parte"], ["violet", "orange", "green", "red", "blue", "light-blue"])
        self.assertEqual("#%02x%02x%02x" % tuple(estilo["cores"]["light-blue"]), "#4dabf7")
        self.assertEqual("#%02x%02x%02x" % tuple(estilo["recheios"]["light-blue"]), "#2a3642")
        cena = cena_4()
        cena["partes"][0].update(cor="light-blue", etiquetas=["issue"])
        documento, _ = desenho.desenhar(cena)
        self.assertEqual([f["props"]["color"] for f in pecas(documento)[:3]], ["light-blue", "grey", "light-blue"])

    def test_a_caixa_do_texto_que_quebra_e_a_da_linha_mais_larga(self):
        documento, _ = desenho.desenhar(cena_4())
        self.assertEqual([f["meta"]["caixa"] for f in pecas(documento) if f["meta"]["papel"] == "sub"], [[316, 41], [941, 82], [895, 82]])
        larguras = dict(desenho.ler("larguras.json"), linhas={})
        documento, _ = desenho.desenhar(cena_4(), None, larguras)
        self.assertEqual([f["meta"]["caixa"] for f in pecas(documento) if f["meta"]["papel"] == "sub"], [[1000, 41], [1000, 82], [1000, 82]])

    def test_rotulo_sem_medida_e_estimado_e_avisado(self):
        cena = cena_4()
        cena["partes"][2]["etiquetas"].append("merge queue")
        _, sem_medida = desenho.desenhar(cena)
        self.assertEqual(sem_medida, ["merge queue"])


@exige_numpy
class EstiloIgualAoDoMotion(unittest.TestCase):
    def test_o_fundo_e_as_cores_sao_os_do_motion(self):
        estilo = desenho.estilo()
        self.assertEqual(tuple(estilo["fundo"]["rgb"]), motion.CORES["fundo"])
        pares = {"black": "branco", "grey": "cinza", "violet": "roxo", "orange": "laranja", "green": "verde", "red": "vermelho", "blue": "azul"}
        self.assertEqual(set(estilo["cores"]), set(pares) | SO_DO_TLDRAW)
        for cor, nome in pares.items():
            self.assertEqual(tuple(estilo["cores"][cor]), motion.CORES[nome], cor)
        for cor in set(estilo["recheios"]) - SO_DO_TLDRAW:
            self.assertEqual(tuple(estilo["recheios"][cor]), motion.RECHEIO[pares[cor]], cor)


class Comando(unittest.TestCase):
    def test_grava_o_tldr_e_sai_com_zero(self):
        with tempfile.TemporaryDirectory() as pasta:
            saida = Path(pasta) / "mapa.tldr"
            self.assertEqual(desenho.main([str(CENA_4), str(saida)]), 0)
            documento = json.loads(saida.read_text(encoding="utf-8"))
            self.assertEqual(saida.with_suffix(".css").read_text(encoding="utf-8"), desenho.css_da_tela())
        self.assertEqual(documento["tldrawFileFormatVersion"], 1)
        self.assertEqual(marca(documento), CONFIRMADO)

    def test_sem_os_dois_argumentos_sai_com_dois_e_diz_o_uso(self):
        erro = io.StringIO()
        with redirect_stderr(erro):
            self.assertEqual(desenho.main([]), 2)
        self.assertIn(desenho.USO, erro.getvalue())


if __name__ == "__main__":
    unittest.main()
