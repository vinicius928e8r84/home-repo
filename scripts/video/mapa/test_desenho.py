import hashlib
import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr
from pathlib import Path

from scripts.video.mapa import desenho
from scripts.video.montar import motion

CENA_4 = desenho.AQUI / "exemplos" / "parte-1-cena-4.json"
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
    return [r for r in documento["records"] if r.get("typeName") == "shape" and r["type"] != "frame"]


def marca(documento):
    formas = [redondo({chave: f[chave] for chave in ("x", "y", "type", "props")}) for f in pecas(documento)]
    return hashlib.sha256(json.dumps(formas, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


class DesenhoDoPadraoMisto(unittest.TestCase):
    def test_a_cena_4_sai_igual_ao_desenho_que_o_dono_confirmou(self):
        documento, sem_medida = desenho.desenhar(cena_4())
        self.assertEqual(sem_medida, [])
        self.assertEqual(len(pecas(documento)), 28)
        self.assertEqual(marca(documento), CONFIRMADO)

    def test_mudar_o_estilo_muda_o_desenho(self):
        estilo = desenho.estilo()
        estilo["etiqueta"]["raio"] = 0.16
        documento, _ = desenho.desenhar(cena_4(), estilo)
        self.assertNotEqual(marca(documento), CONFIRMADO)

    def test_o_fundo_e_as_cores_sao_os_do_motion(self):
        estilo = desenho.estilo()
        self.assertEqual(tuple(estilo["fundo"]["rgb"]), motion.CORES["fundo"])
        pares = {"black": "branco", "grey": "cinza", "violet": "roxo", "orange": "laranja", "green": "verde", "red": "vermelho", "blue": "azul"}
        self.assertEqual(set(estilo["cores"]), set(pares))
        for cor, nome in pares.items():
            self.assertEqual(tuple(estilo["cores"][cor]), motion.CORES[nome], cor)
        for cor, rgb in estilo["recheios"].items():
            self.assertEqual(tuple(rgb), motion.RECHEIO[pares[cor]], cor)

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

    def test_rotulo_sem_medida_e_estimado_e_avisado(self):
        cena = cena_4()
        cena["partes"][2]["etiquetas"].append("merge queue")
        _, sem_medida = desenho.desenhar(cena)
        self.assertEqual(sem_medida, ["merge queue"])


class Comando(unittest.TestCase):
    def test_grava_o_tldr_e_sai_com_zero(self):
        with tempfile.TemporaryDirectory() as pasta:
            saida = Path(pasta) / "mapa.tldr"
            self.assertEqual(desenho.main([str(CENA_4), str(saida)]), 0)
            documento = json.loads(saida.read_text(encoding="utf-8"))
        self.assertEqual(documento["tldrawFileFormatVersion"], 1)
        self.assertEqual(marca(documento), CONFIRMADO)

    def test_sem_os_dois_argumentos_sai_com_dois_e_diz_o_uso(self):
        erro = io.StringIO()
        with redirect_stderr(erro):
            self.assertEqual(desenho.main([]), 2)
        self.assertIn(desenho.USO, erro.getvalue())


if __name__ == "__main__":
    unittest.main()
