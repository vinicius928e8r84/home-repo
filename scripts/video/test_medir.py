import json
import os
import tempfile
import unittest
from unittest import mock

from scripts.video import acustica, audio, medir, prosodia, transcricao
from scripts.video.registro import validar

try:
    import numpy
except ImportError:
    numpy = None


class Escalar:
    def __init__(self, valor):
        self.valor = valor

    def item(self):
        return self.valor


def falas(texto, comeco=0.0, tom=120.0):
    achadas = []
    for i, p in enumerate(texto.split()):
        inicio = comeco + i * 0.3
        achadas.append({"inicio": inicio, "fim": inicio + 0.3, "palavra": p, "certeza": 0.9})
    return achadas


def com_prosodia(palavras):
    for p in palavras:
        p.update(tom_hz=120.0, tom_max_hz=120.0, energia_db=60.0, energia_max_db=60.0, duracao_s=0.3)
    return palavras


TEXTO = "Take one. but first but first I want to taste something real"


def rodar(arquivos, opcoes=None, falar=None, anexar=None):
    falar = falar or (lambda motor, wav, deslocamento: falas(TEXTO))
    with mock.patch.object(transcricao, "carregar_modelo", return_value=object()), \
            mock.patch.object(transcricao, "transcrever", side_effect=falar), \
            mock.patch.object(audio, "extrair", return_value="voz.wav"), \
            mock.patch.object(acustica, "anexar", side_effect=anexar or (lambda p, w, d: com_prosodia(p))):
        return medir.medir(arquivos, opcoes or medir.Opcoes())


class MedirUmaGravacao(unittest.TestCase):
    def test_tira_o_anuncio_da_tomada_antes_de_contar(self):
        resultado = rodar(["a.mp4"])
        self.assertEqual(resultado["medidas"]["palavras"], 10)

    def test_traz_ppm_recomecos_pausas_e_gramatica(self):
        medidas = rodar(["a.mp4"])["medidas"]
        for campo in ("ppm", "recomecos", "pausas_05", "gramatica", "clareza_pct"):
            self.assertIsNotNone(medidas[campo], campo)
        self.assertEqual(medidas["recomecos_n"], 1)

    def test_palavras_saem_com_tom_energia_e_duracao(self):
        palavra = rodar(["a.mp4"])["arquivos"][0]["palavras"][0]
        self.assertEqual({"tom_hz", "energia_db", "duracao_s"} <= set(palavra), True)

    def test_varias_gravacoes_somam_palavras_e_tempo(self):
        resultado = rodar(["a.mp4", "b.mp4"])
        self.assertEqual(resultado["medidas"]["palavras"], 20)
        self.assertEqual([len(a["palavras"]) for a in resultado["arquivos"]], [10, 10])

    def test_o_trecho_pedido_vira_o_deslocamento_dos_tempos(self):
        chamadas = []
        rodar(["a.mp4"], medir.Opcoes(inicio=30.0, fim=60.0), falar=lambda m, w, d: chamadas.append(d) or falas(TEXTO))
        self.assertEqual(chamadas, [30.0])

    def test_medidas_servem_de_medidas_numa_linha_do_registro(self):
        medidas = rodar(["a.mp4"])["medidas"]
        linha = {
            "quando": "2026-12-12T20:31:07-03:00", "serie": "sf", "parte": 2, "etapa": "takes", "tipo": "candidata",
            "quem": "agente", "ferramenta": "video 0.1.0", "arquivo": "a.mp4", "medidas": medidas,
        }
        self.assertEqual(validar(linha), [])


    def test_gravacao_que_acaba_antes_da_anterior_nao_zera_as_medidas(self):
        textos = iter([falas(TEXTO, comeco=500.0), falas(TEXTO, comeco=0.0)])
        resultado = rodar(["a.mp4", "b.mp4"], falar=lambda m, w, d: next(textos))
        self.assertEqual(resultado["medidas"]["palavras"], 20)
        self.assertIsNotNone(resultado["medidas"]["ppm"])


class Enfase(unittest.TestCase):
    def test_sem_palavras_fortes_fica_nula_com_o_motivo(self):
        medidas = rodar(["a.mp4"])["medidas"]
        self.assertIsNone(medidas["enfase_pct"])
        self.assertEqual(medidas["erro"]["enfase_pct"], medir.SEM_FORTES)

    def test_com_palavras_fortes_mede(self):
        def realcar(palavras, wav, deslocamento):
            com_prosodia(palavras)
            palavras[-1].update(tom_hz=200.0, tom_max_hz=200.0, energia_db=70.0, energia_max_db=70.0, duracao_s=0.9)
            return palavras
        medidas = rodar(["a.mp4"], medir.Opcoes(fortes=("real",)), anexar=realcar)["medidas"]
        self.assertEqual(medidas["enfase_pct"], 100)
        self.assertNotIn("enfase_pct", medidas["erro"])

    def test_falha_da_acustica_anula_so_a_enfase(self):
        def quebrar(palavras, wav, deslocamento):
            raise acustica.ErroAcustico("falta a parselmouth")
        medidas = rodar(["a.mp4"], medir.Opcoes(fortes=("real",)), anexar=quebrar)["medidas"]
        self.assertIsNone(medidas["enfase_pct"])
        self.assertEqual(medidas["erro"]["enfase_pct"], "falta a parselmouth")
        self.assertEqual(medidas["palavras"], 10)

    def test_palavra_forte_que_nao_foi_dita_diz_o_motivo(self):
        medidas = rodar(["a.mp4"], medir.Opcoes(fortes=("never",)))["medidas"]
        self.assertEqual(medidas["erro"]["enfase_pct"], medir.SEM_VIZINHAS)


ROTEIRO = "Take one. but first but first I want to taste the bakers of this tub"


def dizer(texto):
    return lambda motor, wav, deslocamento: falas(texto)


class TermosETrocas(unittest.TestCase):
    def test_sem_roteiro_os_dois_ficam_nulos_com_o_motivo(self):
        medidas = rodar(["a.mp4"])["medidas"]
        for campo in ("termos", "trocas"):
            self.assertIsNone(medidas[campo], campo)
            self.assertEqual(medidas["erro"][campo], medir.SEM_ROTEIRO)

    def test_com_roteiro_sem_termos_so_os_termos_ficam_nulos(self):
        medidas = rodar(["a.mp4"], medir.Opcoes(roteiro=ROTEIRO))["medidas"]
        self.assertEqual(medidas["trocas"]["n"], 0)
        self.assertIsNone(medidas["termos"])
        self.assertEqual(medidas["erro"]["termos"], medir.SEM_TERMOS)
        self.assertNotIn("trocas", medidas["erro"])

    def test_com_roteiro_e_termos_mede_a_troca_e_o_termo(self):
        falado = "Take one. but first but first I want to taste the bikers of this tup"
        opcoes = medir.Opcoes(roteiro=ROTEIRO, termos=("bakers", "tub"))
        medidas = rodar(["a.mp4"], opcoes, falar=dizer(falado))["medidas"]
        self.assertEqual(medidas["termos"], {"bakers": "bikers", "tub": "tup"})
        self.assertEqual(medidas["trocas"]["vogal"], [{"roteiro": "bakers", "dito": "bikers"}])
        self.assertEqual(medidas["trocas"]["consoante_final"], [{"roteiro": "tub", "dito": "tup"}])
        self.assertEqual(medidas["trocas"]["por_mil"], 153.8)
        self.assertFalse({"termos", "trocas"} & set(medidas["erro"]))

    def test_termo_fora_do_roteiro_anula_so_os_termos_com_o_motivo(self):
        opcoes = medir.Opcoes(roteiro=ROTEIRO, termos=("seam",))
        medidas = rodar(["a.mp4"], opcoes)["medidas"]
        self.assertIsNone(medidas["termos"])
        self.assertIn("'seam' não aparece no roteiro", medidas["erro"]["termos"])
        self.assertIsNotNone(medidas["trocas"])

    def test_cada_arquivo_traz_as_proprias_trocas(self):
        textos = iter([ROTEIRO, "Take one. but first but first I want to taste the bikers of this tub"])
        opcoes = medir.Opcoes(roteiro=ROTEIRO, termos=("bakers",))
        resultado = rodar(["a.mp4", "b.mp4"], opcoes, falar=lambda m, w, d: falas(next(textos)))
        self.assertEqual([a["medidas"]["trocas"]["n"] for a in resultado["arquivos"]], [0, 1])

    def test_fala_transcrita_so_como_pontuacao_nao_divide_por_zero(self):
        medidas = rodar(["a.mp4"], medir.Opcoes(roteiro=ROTEIRO), falar=dizer("..."))["medidas"]
        self.assertEqual((medidas["trocas"]["por_mil"], medidas["trocas"]["n"]), (None, 0))

    def test_duas_tomadas_iguais_dao_as_mesmas_trocas_por_mil_de_uma(self):
        falado = "Take one. but first but first I want to taste the bikers of this tup"
        opcoes = medir.Opcoes(roteiro=ROTEIRO, termos=("bakers",))
        uma = rodar(["a.mp4"], opcoes, falar=dizer(falado))["medidas"]
        duas = rodar(["a.mp4", "b.mp4"], opcoes, falar=dizer(falado))["medidas"]
        self.assertEqual(duas["trocas"]["por_mil"], uma["trocas"]["por_mil"])
        self.assertEqual((uma["trocas"]["n"], duas["trocas"]["n"]), (2, 4))
        self.assertEqual(duas["termos"], {"bakers": "bikers"})

    def test_medidas_com_termos_e_trocas_passam_no_registro(self):
        opcoes = medir.Opcoes(roteiro=ROTEIRO, termos=("bakers",))
        medidas = rodar(["a.mp4"], opcoes)["medidas"]
        linha = {
            "quando": "2026-12-12T20:31:07-03:00", "serie": "sf", "parte": 2, "etapa": "takes", "tipo": "candidata",
            "quem": "agente", "ferramenta": "video 0.1.0", "arquivo": "a.mp4", "medidas": medidas,
        }
        self.assertEqual(validar(linha), [])


MAPA = (
    {
        "frase": "I want to taste something real.", "forte": ["real"], "blocos": ["I want to taste", "something real."],
        "entonacao": "desce", "intencao": "segura",
    },
)


def com_real_forte(palavras, wav, deslocamento):
    com_prosodia(palavras)
    palavras[-1].update(tom_hz=200.0, tom_max_hz=200.0, energia_db=70.0, energia_max_db=70.0, duracao_s=0.9, tom_ini_hz=130.0, tom_fim_hz=100.0)
    return palavras


class Prosodia(unittest.TestCase):
    def test_sem_mapa_os_campos_da_prosodia_ficam_nulos_com_o_motivo(self):
        medidas = rodar(["a.mp4"])["medidas"]
        for campo in ("pausas_no_lugar_pct", "contorno_pct", "tom_faixa_st", "prosodia"):
            self.assertIsNone(medidas[campo], campo)
            self.assertEqual(medidas["erro"][campo], prosodia.SEM_MAPA)

    def test_com_mapa_sai_a_cor_das_frases_e_as_medidas(self):
        resultado = rodar(["a.mp4"], medir.Opcoes(prosodia=MAPA), anexar=com_real_forte)
        medidas = resultado["medidas"]
        self.assertEqual(medidas["enfase_pct"], 100)
        self.assertEqual(medidas["contorno_pct"], 100)
        self.assertEqual(sum(medidas["prosodia"].values()), 1)
        self.assertNotIn("enfase_pct", medidas["erro"])
        self.assertEqual(resultado["arquivos"][0]["frases"][0]["frase"], "I want to taste something real.")

    def test_fortes_da_linha_de_comando_ganham_do_mapa(self):
        opcoes = medir.Opcoes(prosodia=MAPA, fortes=("never",))
        medidas = rodar(["a.mp4"], opcoes, anexar=com_real_forte)["medidas"]
        self.assertEqual(medidas["erro"]["enfase_pct"], medir.SEM_VIZINHAS)

    def test_frase_do_mapa_que_nao_foi_dita_deixa_tudo_nulo_com_o_motivo(self):
        outra = ({**MAPA[0], "frase": "Bake it and the bakers call the next one."},)
        medidas = rodar(["a.mp4"], medir.Opcoes(prosodia=outra), anexar=com_real_forte)["medidas"]
        self.assertIsNone(medidas["prosodia"])
        self.assertEqual(medidas["erro"]["prosodia"], prosodia.SEM_FRASE)

    def test_cada_arquivo_traz_as_proprias_frases_e_o_resultado_os_segundos(self):
        resultado = rodar(["a.mp4", "b.mp4"], medir.Opcoes(prosodia=MAPA), anexar=com_real_forte)
        self.assertEqual([len(a["frases"]) for a in resultado["arquivos"]], [1, 1])
        self.assertEqual(set(resultado["segundos"]), set(medir.ETAPAS))
        self.assertEqual(sum(resultado["medidas"]["prosodia"].values()), 2)

    def test_falha_da_acustica_deixa_a_prosodia_sem_forte_e_sem_quebrar(self):
        def quebrar(palavras, wav, deslocamento):
            raise acustica.ErroAcustico("falta a parselmouth")
        medidas = rodar(["a.mp4"], medir.Opcoes(prosodia=MAPA), anexar=quebrar)["medidas"]
        self.assertIsNone(medidas["enfase_pct"])
        self.assertIn("nenhuma palavra forte", medidas["erro"]["enfase_pct"])

    def test_medidas_com_prosodia_passam_no_registro(self):
        medidas = rodar(["a.mp4"], medir.Opcoes(prosodia=MAPA), anexar=com_real_forte)["medidas"]
        linha = {
            "quando": "2026-12-12T20:31:07-03:00", "serie": "sf", "parte": 2, "etapa": "gravacao", "tipo": "tomada",
            "quem": "agente", "ferramenta": "video 0.1.0", "arquivo": "a.mp4", "inicio_s": 0, "fim_s": 9, "tomada": 1,
            "intencao": "segura", "medidas": medidas, "prosodia": medidas["prosodia"],
        }
        self.assertEqual(validar(linha), [])


class EntradaSemFrases(unittest.TestCase):
    def test_medidas_de_aceita_a_entrada_so_com_palavras_como_a_das_folhas(self):
        entrada = {"palavras": falas("Take one. I want to taste it"), "erro_acustico": None}
        medidas = medir.medidas_de([entrada], medir.Opcoes(roteiro="Take one."))
        self.assertIsNotNone(medidas["ppm"])
        self.assertIsNone(medidas["prosodia"])


class Saida(unittest.TestCase):
    def test_grava_escalar_com_item_como_json_nativo(self):
        resultado = {"n": Escalar(3), "ok": Escalar(True), "l": [Escalar(1.5)]}
        with tempfile.TemporaryDirectory() as tmp:
            destino = os.path.join(tmp, "r.json")
            medir.escrever(resultado, destino)
            with open(destino, encoding="utf-8") as arquivo:
                self.assertEqual(json.load(arquivo), {"n": 3, "ok": True, "l": [1.5]})

    @unittest.skipIf(numpy is None, "falta o numpy (pip install -r scripts/video/requirements.txt)")
    def test_grava_tipos_do_numpy_como_json_nativo(self):
        resultado = {"n": numpy.int64(3), "x": numpy.float64(1.5), "f": numpy.float32(0.5), "ok": numpy.bool_(True), "l": [numpy.int64(1)]}
        with tempfile.TemporaryDirectory() as tmp:
            destino = os.path.join(tmp, "r.json")
            medir.escrever(resultado, destino)
            with open(destino, encoding="utf-8") as arquivo:
                self.assertEqual(json.load(arquivo), {"n": 3, "x": 1.5, "f": 0.5, "ok": True, "l": [1]})

    def test_tipo_que_nao_e_do_numpy_continua_falhando_alto(self):
        with tempfile.TemporaryDirectory() as tmp, self.assertRaises(TypeError):
            medir.escrever({"x": object()}, os.path.join(tmp, "r.json"))

    @unittest.skipIf(numpy is None, "falta o numpy (pip install -r scripts/video/requirements.txt)")
    def test_saida_da_prosodia_com_forte_do_numpy_grava(self):
        palavras = com_prosodia(falas("See the bakers in the file now"))
        for p in palavras:
            p.update({k: numpy.float64(v) for k, v in p.items() if isinstance(v, float)})
        palavras[2].update(tom_max_hz=numpy.float64(200.0), energia_max_db=numpy.float64(70.0), duracao_s=numpy.float64(0.9))
        mapa = ({"frase": "See the bakers in the file now", "forte": ["bakers"], "blocos": ["See the bakers", "in the file now"], "entonacao": "desce"},)
        entrada = {"arquivo": "a.mp4", "palavras": palavras, "erro_acustico": None, "segundos": {e: 0.0 for e in medir.ETAPAS}}
        entrada["frases"] = medir.prosodia.avaliar(palavras, list(mapa))
        with tempfile.TemporaryDirectory() as tmp:
            medir.escrever({"arquivos": [entrada], "medidas": medir.medidas_de([entrada], medir.Opcoes(prosodia=mapa))}, os.path.join(tmp, "r.json"))


class Falhas(unittest.TestCase):
    def test_sem_fala_tudo_vira_null_com_motivo(self):
        medidas = rodar(["a.mp4"], falar=lambda m, w, d: [])["medidas"]
        self.assertTrue(all(medidas[c] is None for c in medir.CAMPOS))
        self.assertEqual(set(medidas["erro"]), set(medir.CAMPOS))
        self.assertEqual(medidas["erro"]["ppm"], medir.SEM_FALA)

    def test_audio_que_nao_sai_vira_null_com_o_motivo(self):
        with mock.patch.object(transcricao, "carregar_modelo", return_value=object()), \
                mock.patch.object(audio, "extrair", side_effect=audio.ErroDeAudio("sem faixa 1")):
            resultado = medir.medir(["a.mp4"], medir.Opcoes())
        self.assertIsNone(resultado["medidas"]["ppm"])
        self.assertEqual(resultado["medidas"]["erro"]["ppm"], "sem faixa 1")

    def test_biblioteca_que_falta_vira_null_com_o_motivo(self):
        with mock.patch.object(transcricao, "carregar_modelo", side_effect=transcricao.ErroDeTranscricao("faltam as bibliotecas")):
            resultado = medir.medir(["a.mp4"], medir.Opcoes())
        self.assertEqual(resultado["medidas"]["erro"]["gramatica"], "faltam as bibliotecas")
        self.assertEqual(resultado["arquivos"], [])

    def test_medidas_nulas_passam_na_validacao_do_registro(self):
        medidas = rodar(["a.mp4"], falar=lambda m, w, d: [])["medidas"]
        linha = {
            "quando": "2026-12-12T20:31:07-03:00", "serie": "sf", "parte": 2, "etapa": "takes", "tipo": "candidata",
            "quem": "agente", "ferramenta": "video 0.1.0", "arquivo": "a.mp4", "medidas": medidas,
        }
        self.assertEqual(validar(linha), [])


if __name__ == "__main__":
    unittest.main()
