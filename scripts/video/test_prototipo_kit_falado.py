import importlib.util
import re
import unittest

if not importlib.util.find_spec("PIL"):
    raise unittest.SkipTest("sem PIL, o kit não é montado")

from scripts.video.prototipo_kit import marcas, montar
from scripts.video.test_prototipo_kit import cena_do_kit, cena_modelo, frase

KIT = montar.ler_kit(montar.AQUI / "bloco_d.json")
PROMPT = (
    "Slash codebase design. Take a look inside the codebase and gimme a few opportunities of shallow modules "
    "that we could either delete, using the deletion test, or deepen. And I wanna improve the test coverage over time. "
    "By the way, use Lavish to show me a great visual."
)


def falado(**trocas):
    ponto = {
        "id": "c9-p2",
        "texto_do_kit": True,
        "titulo": "Give the prompt, out loud",
        "ideia": "Say it.",
        "rosto": "canto",
        "ancoras": ["slash codebase: design"],
        "faz": "speak",
        "frases": [{"id": "c9-p2-d1", "linhas": ["*Slash c^odebase des^ign. ↘ //"]}],
    }
    return {**ponto, **trocas}


def cena_com(ponto):
    cena = cena_do_kit()
    cena["pontos"].append(ponto)
    cena["cobrir"].append({"id": "c9-k9", "ponto": ponto["id"], "texto": "Prompt: slash codebase design"})
    return cena


class TestPontoComOTextoDoKit(unittest.TestCase):
    def test_entra_sem_estar_no_treino_e_o_tempo_sai_do_ritmo_da_cena(self):
        so_treino = montar.cena_do_kit(cena_do_kit(), cena_modelo(), ([], {}), None)
        pronta = montar.cena_do_kit(cena_com(falado()), cena_modelo(), ([], {}), None)
        novo = pronta["pontos"][1]
        self.assertEqual([p["id"] for p in pronta["pontos"]], ["c9-p1", "c9-p2"])
        self.assertEqual((novo["titulo"], novo["frases"][0]["difere"]), ("Give the prompt, out loud", []))
        self.assertEqual(pronta["palavras"], so_treino["palavras"] + 3)
        self.assertEqual(pronta["ppm_modelo"], so_treino["ppm_modelo"])
        self.assertAlmostEqual(novo["segundos"], 3 * 60 / so_treino["ppm_modelo"] + montar.FOLGA_S["longa"], delta=0.1)

    def test_vale_no_lugar_do_ponto_do_treino_com_o_mesmo_id(self):
        modelo = cena_modelo()
        modelo["pontos"].append({"id": "c9-p2", "titulo": "Antigo", "ideia": "Cole.", "frases": [frase("c9-p2-f1", "So I call the skill by its name.")]})
        pronta = montar.cena_do_kit(cena_com(falado()), modelo, ([], {}), None)
        self.assertEqual(pronta["pontos"][1]["titulo"], "Give the prompt, out loud")
        self.assertEqual([f["id"] for f in pronta["pontos"][1]["frases"]], ["c9-p2-d1"])
        sem_marca = cena_com(falado(texto_do_kit=False))
        with self.assertRaisesRegex(montar.KitInvalido, "c9-p2: as frases do kit não são as do treino"):
            montar.cena_do_kit(sem_marca, modelo, ([], {}), None)

    def test_deixa_com_palavra_fora_da_fala_e_recusada(self):
        cena = cena_com(falado(ancoras=["slash codebase + Lavish"]))
        with self.assertRaisesRegex(montar.KitInvalido, r"c9-p2: a deixa 'slash codebase \+ Lavish' tem palavra que não está na fala \(lavish\)"):
            montar.cena_do_kit(cena, cena_modelo(), ([], {}), None)

    def test_sem_titulo_ou_ideia_e_recusado(self):
        for campo in ("titulo", "ideia"):
            with self.assertRaisesRegex(montar.KitInvalido, f"c9-p2: ponto com o texto do kit precisa de {campo}"):
                montar.cena_do_kit(cena_com(falado(**{campo: ""})), cena_modelo(), ([], {}), None)


class TestPromptFaladoDaCena9(unittest.TestCase):
    def test_o_ponto_2_e_o_prompt_do_dono_com_as_formas_faladas(self):
        ponto = KIT["cenas"][0]["pontos"][1]
        self.assertEqual((ponto["id"], ponto["titulo"], ponto["texto_do_kit"]), ("c9-p2", "Give the prompt, out loud", True))
        self.assertEqual(" ".join(marcas.simples(f["linhas"]) for f in ponto["frases"]), PROMPT)
        self.assertEqual([f["id"] for f in ponto["frases"]], ["c9-p2-d1", "c9-p2-d2", "c9-p2-d3", "c9-p2-d4"])

    def test_a_passada_2_tem_as_quatro_deixas_e_a_lista_do_que_cobrir_tambem(self):
        cena = KIT["cenas"][0]
        deixas = ["slash codebase design", "few opportunities: shallow modules", "delete, using the deletion test, or deepen", "test coverage over time + Lavish visual"]
        self.assertEqual(cena["pontos"][1]["ancoras"], deixas)
        do_prompt = [i["texto"] for i in cena["cobrir"] if i["ponto"] == "c9-p2"]
        self.assertEqual(len(cena["cobrir"]), 6)
        self.assertEqual(len(do_prompt), 4)
        self.assertTrue(all(t.startswith("Prompt: ") for t in do_prompt))

    def test_o_kit_nao_manda_mais_colar_e_avisa_do_ditado(self):
        cena = (montar.AQUI / "cena_9.json").read_text("utf-8")
        self.assertIsNone(re.search(r"clipboard|paste|ctrl\+v|copied|prompt\.txt", cena, re.IGNORECASE))
        self.assertIn("dictation on and tested", cena)
        self.assertIn("<b>Scene 9: dictation on.</b>", (montar.AQUI / "web" / "index.html").read_text("utf-8"))
        self.assertIn('!p.texto_do_kit && h("p", { class: "difere" }', (montar.AQUI / "web" / "kit.js").read_text("utf-8"))


if __name__ == "__main__":
    unittest.main()
