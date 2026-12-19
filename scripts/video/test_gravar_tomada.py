import contextlib
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

from scripts.video import registro
from scripts.video.gravar import base, texto, tomada, uso
from scripts.video.test_gravar_arquivo import COM_FFMPEG
from scripts.video.montar.exige_numpy import exige_numpy

FRASES = [
    {"id": 1, "cena": 2, "titulo": "t", "frase": "The cache stores the latest build."},
    {"id": 2, "cena": 2, "titulo": "t", "frase": "Deploy it to the staging cluster."},
    {"id": 3, "cena": 3, "titulo": "u", "frase": "Another scene sentence here."},
]


def palavras_de(frase, inicio=0.0, certeza=0.9):
    saida = []
    for i, p in enumerate(frase.split()):
        saida.append({"palavra": p, "inicio": inicio + i * 0.4, "fim": inicio + i * 0.4 + 0.3, "certeza": certeza})
    return saida


def tudo_dito(frases):
    palavras, t = [], 0.0
    for f in frases:
        palavras += palavras_de(f["frase"], t)
        t = palavras[-1]["fim"] + 1.0
    return palavras


class FrasesDaCena(unittest.TestCase):
    def test_pega_so_a_cena_pedida(self):
        self.assertEqual([f["id"] for f in texto.frases_da_cena(FRASES, 2)], [1, 2])

    def test_mapa_da_cena_ignora_frase_de_outra_cena_e_lixo(self):
        mapa = [{"frase": FRASES[0]["frase"]}, {"frase": FRASES[2]["frase"]}, "lixo", {"sem": 1}]
        self.assertEqual(texto.mapa_da_cena(mapa, texto.frases_da_cena(FRASES, 2)), [mapa[0]])


class Cobertura(unittest.TestCase):
    def test_tudo_dito_passa(self):
        frases = texto.frases_da_cena(FRASES, 2)
        self.assertEqual(texto.cobertura(frases, tudo_dito(frases)).estado, "ok")

    def test_frase_que_falta_reprova_e_cita_a_frase(self):
        frases = texto.frases_da_cena(FRASES, 2)
        achado = texto.cobertura(frases, palavras_de(frases[0]["frase"]))
        self.assertEqual(achado.estado, "falhou")
        self.assertIn("staging cluster", achado.detalhe)

    def test_frase_dita_pela_metade_nao_conta(self):
        frases = texto.frases_da_cena(FRASES, 2)
        metade = palavras_de("The cache stores") + palavras_de(frases[1]["frase"], 10.0)
        self.assertEqual(texto.cobertura(frases, metade).estado, "falhou")


class Articulacao(unittest.TestCase):
    def test_termo_dito_certo_passa(self):
        frases = texto.frases_da_cena(FRASES, 2)
        self.assertEqual(texto.articulacao(frases, tudo_dito(frases), ["staging cluster"]).estado, "ok")

    def test_termo_trocado_reprova_e_diz_o_que_saiu(self):
        frases = texto.frases_da_cena(FRASES, 2)
        palavras = tudo_dito(frases)
        for p in palavras:
            if p["palavra"] == "cluster.":
                p["palavra"] = "clusters"
        achado = texto.articulacao(frases, palavras, ["staging cluster"])
        self.assertEqual(achado.estado, "falhou")
        self.assertIn("clusters", achado.detalhe)

    def test_termo_de_outra_cena_nao_pesa(self):
        frases = texto.frases_da_cena(FRASES, 2)
        self.assertEqual(texto.articulacao(frases, tudo_dito(frases), ["scene sentence"]).estado, "ok")


class Prosodia(unittest.TestCase):
    def test_sem_mapa_reprova(self):
        self.assertEqual(texto.prosodia([], None, []).estado, "falhou")

    def test_erro_acustico_reprova(self):
        self.assertIn("parselmouth", texto.prosodia([], "parselmouth caiu", [{"frase": "x"}]).detalhe)

    def test_vermelha_vira_aviso_com_a_lista_para_regravar(self):
        medidas = [{"cor": "vermelha", "frase": "The cache stores the latest build.", "pontos": 5, "notas": {}, "inicio": 0, "fim": 2}]
        with mock.patch.object(texto.prosodia_texto, "linhas_das_frases", return_value=["regravar: The cache"]):
            achado = texto.prosodia(medidas, None, [{"frase": "x"}])
        self.assertEqual(achado.estado, "aviso")
        self.assertIn("regravar: The cache", achado.detalhe)

    def test_so_verdes_passa(self):
        self.assertEqual(texto.prosodia([{"cor": "verde"}], None, [{"frase": "x"}]).estado, "ok")


class LimiteDeTomadas(unittest.TestCase):
    def test_terceira_passa_e_quarta_reprova(self):
        self.assertEqual(tomada.limite_de_tomadas(3).estado, "ok")
        achado = tomada.limite_de_tomadas(4)
        self.assertEqual(achado.estado, "falhou")
        self.assertIn("regravar.md", achado.conserto)

    def test_sem_numero_reprova(self):
        self.assertEqual(tomada.limite_de_tomadas(None).estado, "falhou")


class ContagemNoRegistro(unittest.TestCase):
    def setUp(self):
        self.pasta = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.pasta)

    def escrever(self, *linhas):
        with open(os.path.join(self.pasta, registro.ARQUIVO), "w", encoding="utf-8") as f:
            for l in linhas:
                f.write(json.dumps(l) + "\n")

    def test_sem_registro_comeca_do_zero(self):
        self.assertEqual(tomada.tomadas_anteriores(self.pasta, 2), 0)

    def test_conta_so_a_cena_e_o_ponto(self):
        t = {"etapa": "gravacao", "tipo": "tomada", "cena": 2}
        self.escrever(t, {**t, "ponto": "a"}, {**t, "cena": 3}, {**t, "tipo": "carimbo"}, {**t, "ponto": "a"})
        self.assertEqual(tomada.tomadas_anteriores(self.pasta, 2), 1)
        self.assertEqual(tomada.tomadas_anteriores(self.pasta, 2, "a"), 2)

    def test_linha_estragada_nao_derruba(self):
        with open(os.path.join(self.pasta, registro.ARQUIVO), "w") as f:
            f.write("{quebrada\n")
        self.assertEqual(tomada.tomadas_anteriores(self.pasta, 2), 0)


class Veredito(unittest.TestCase):
    def test_aprovado_e_reprovado(self):
        ok, mal = base.certo("a", "x"), base.errado("b", "y", "z")
        self.assertTrue(base.passou([ok, base.aviso("c", "w")]))
        self.assertFalse(base.passou([ok, mal]))
        self.assertIn("REPROVADO: 1 de 2", base.veredito([ok, mal]))
        self.assertIn("conserto: z", "\n".join(base.linhas([mal])))
        self.assertEqual(base.checagem_do_registro([ok, mal]), {"a": True, "b": False})

    def test_limites_provisorios_dizem_que_sao(self):
        self.assertIn("provisorio", base.LIMITES["estado"])


@exige_numpy
class Comandos(unittest.TestCase):
    def setUp(self):
        self.pasta = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.pasta)
        ambiente = mock.patch.dict(os.environ, {uso.NA_CAIXA: "1"})
        ambiente.start()
        self.addCleanup(ambiente.stop)
        self.roteiro = os.path.join(self.pasta, "mapa_fala.json")
        with open(self.roteiro, "w", encoding="utf-8") as f:
            json.dump([{"cena": 2, "titulo": "t", "pontos": [{"modelo": [FRASES[0]["frase"], FRASES[1]["frase"]]}]}], f)
        self.mapa = os.path.join(self.pasta, "prosodia.json")
        with open(self.mapa, "w", encoding="utf-8") as f:
            json.dump([], f)
        self.video = os.path.join(self.pasta, "t.mp4")
        open(self.video, "w").close()

    def rodar(self, argv):
        saida, erro = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(saida), contextlib.redirect_stderr(erro):
            codigo = uso.main(argv)
        return codigo, saida.getvalue(), erro.getvalue()

    def test_tomada_com_arquivo_que_nao_existe_sai_com_2(self):
        codigo, _, erro = self.rodar(["checar-tomada", "/nao/existe.mp4", "--roteiro", self.roteiro, "--cena", "2", "--prosodia", self.mapa, "--intencao", "segura"])
        self.assertEqual(codigo, 2)
        self.assertIn("não existe", erro)

    def test_tomada_de_cena_que_o_roteiro_nao_tem_sai_com_2(self):
        with mock.patch.dict(os.environ, {uso.NA_CAIXA: "1"}):
            codigo, _, erro = self.rodar(["checar-tomada", self.video, "--roteiro", self.roteiro, "--cena", "9", "--prosodia", self.mapa, "--intencao", "segura"])
        self.assertEqual(codigo, 2)
        self.assertIn("cena 9", erro)

    def test_tomada_sem_mapa_aprovado_avisa_na_saida_de_erro(self):
        achados = [base.certo("x", "y")]
        with mock.patch.dict(os.environ, {uso.NA_CAIXA: "1"}), mock.patch.object(tomada, "checar", return_value=(achados, None)):
            codigo, saida, erro = self.rodar(["checar-tomada", self.video, "--roteiro", self.roteiro, "--cena", "2", "--prosodia", self.mapa, "--intencao", "segura", "--tomada", "1"])
        self.assertEqual(codigo, 0)
        self.assertIn("APROVADO", saida)
        self.assertIn("ainda não foi aprovado", erro)

    def test_checar_antes_sem_obs_reprova_e_diz_o_que_fazer(self):
        with mock.patch.object(uso.obs.Ponte, "abrir", side_effect=uso.obs.ErroDoObs("sem túnel")):
            codigo, saida, _ = self.rodar(["checar-antes"])
        self.assertEqual(codigo, 1)
        self.assertIn("sem túnel", saida)
        self.assertIn("REPROVADO", saida)

    @COM_FFMPEG
    def test_checar_antes_com_obs_certo_e_teste_passa_e_registra(self):
        from scripts.video.gravar import midia_de_teste as m
        from scripts.video.test_gravar_ambiente import obs_certo

        teste = m.com_som(self.pasta, "teste", [m.silencio(), m.voz()])
        serie = os.path.join(self.pasta, "serie", "parte-1")
        os.makedirs(serie)
        ponte = mock.Mock(pedir=obs_certo())
        with mock.patch.object(uso, "abrir_obs", return_value=ponte), mock.patch.object(uso, "registrar", return_value=True) as grava:
            codigo, saida, _ = self.rodar(["checar-antes", "--teste", teste, "--parte", serie])
        self.assertEqual(codigo, 0, saida)
        self.assertIn("APROVADO: 10 checagens", saida)
        self.assertEqual(grava.call_args.args[1], "ambiente")
        self.assertTrue(all(grava.call_args.args[2]["checagem"].values()))

    def test_checar_antes_sem_o_arquivo_de_teste_reprova(self):
        from scripts.video.test_gravar_ambiente import obs_certo

        with mock.patch.object(uso, "abrir_obs", return_value=mock.Mock(pedir=obs_certo())):
            codigo, saida, _ = self.rodar(["checar-antes"])
        self.assertEqual(codigo, 1)
        self.assertIn("teste_de_10s", saida)

    def test_guardar_tela_escreve_o_png(self):
        from scripts.video.test_gravar_ambiente import obs_certo

        destino = os.path.join(self.pasta, "ref", "tela.png")
        achado = uso.guardar_tela(obs_certo(), destino)
        self.assertEqual(achado.estado, "ok")
        self.assertTrue(os.path.getsize(destino) > 100)

    def rodar_sem_ffmpeg(self):
        alvo = "scripts.video.test_gravar_tomada.Comandos.test_checar_antes_com_obs_certo_e_teste_passa_e_registra"
        raiz = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        resposta = subprocess.run([sys.executable, "-m", "unittest", alvo], cwd=raiz, env={**os.environ, "PATH": "/nonexistent"}, capture_output=True, text=True, check=False)
        return resposta.returncode, resposta.stderr

    def test_sem_ffmpeg_o_teste_que_o_usa_pula_em_vez_de_quebrar(self):
        codigo, saida = self.rodar_sem_ffmpeg()
        self.assertEqual(codigo, 0, saida)
        self.assertIn("skipped=1", saida)

    def rodar_tomada(self, *extras):
        achados = [base.certo("x", "y")]
        argv = ["checar-tomada", self.video, "--roteiro", self.roteiro, "--cena", "2", "--prosodia", self.mapa, "--intencao", "segura", *extras]
        with mock.patch.object(tomada, "checar", return_value=(achados, None)) as checar, mock.patch.object(uso, "registrar", return_value=True) as grava:
            self.rodar(argv)
        return checar.call_args.args[0], grava

    def test_threads_pedidas_a_mais_ficam_em_2_e_zero_vira_1(self):
        for pedido, esperado in (("8", 2), ("2", 2), ("1", 1), ("0", 1)):
            self.assertEqual(self.rodar_tomada("--tomada", "1", "--threads", pedido)[0]["threads"], esperado, pedido)

    def test_terceira_tomada_entra_no_registro_e_a_quarta_nao(self):
        parte = os.path.join(self.pasta, "parte")
        self.assertEqual(self.rodar_tomada("--tomada", "3", "--parte", parte)[1].call_count, 1)
        self.assertEqual(self.rodar_tomada("--tomada", "4", "--parte", parte)[1].call_count, 0)

    def test_o_comando_se_reabre_numa_caixa_de_2g_com_nice_19_e_so_uma_vez(self):
        argv = ["checar-tomada", "t.mp4"]
        with mock.patch.dict(os.environ, {}, clear=False) as ambiente, mock.patch.object(uso.shutil, "which", return_value="/usr/bin/systemd-run"), mock.patch.object(uso.os, "execvpe") as executa:
            ambiente.pop(uso.NA_CAIXA, None)
            uso.na_caixa(argv)
        comando, novo_ambiente = executa.call_args.args[1], executa.call_args.args[2]
        self.assertEqual(comando[:4], ["systemd-run", "--user", "--scope", "-q"])
        self.assertIn("MemoryMax=2G", comando)
        self.assertEqual(comando[comando.index("nice") + 1:comando.index("nice") + 3], ["-n", "19"])
        self.assertEqual(comando[-2:], argv)
        self.assertEqual(novo_ambiente[uso.NA_CAIXA], "1")
        with mock.patch.object(uso.os, "execvpe") as executa:
            uso.na_caixa(argv)
        executa.assert_not_called()


class OrdemDasChecagens(unittest.TestCase):
    def test_o_whisper_so_carrega_depois_das_checagens_baratas(self):
        ordem = []
        pedido = {"numero": 1, "arquivo": "a.mp4"}
        baratas = lambda p: ordem.append("baratas") or [base.certo("b", "x")]
        modelo_lento = mock.Mock(side_effect=lambda p: ordem.append("whisper") or (_ for _ in ()).throw(base.ErroDaGravacao("sem modelo")))
        with mock.patch.object(tomada, "do_arquivo", baratas), mock.patch.object(tomada, "transcrever", modelo_lento):
            achados, _ = tomada.checar(pedido)
        self.assertEqual(ordem, ["baratas", "whisper"])
        self.assertEqual([a.nome for a in achados], ["tomadas", "b", "transcricao"])


class SemPalavraOuvida(unittest.TestCase):
    def _checar(self, palavras):
        pedido = {"numero": 1, "arquivo": "a.mp4", "frases": texto.frases_da_cena(FRASES, 2), "termos": [], "mapa": []}
        entrada = {"palavras": palavras, "frases": [], "erro_acustico": None}
        ouvido = base.Achado("transcricao", base.OK, "0 palavras ouvidas", "", 0.0)
        with mock.patch.object(tomada, "do_arquivo", return_value=[]), mock.patch.object(tomada, "transcrever", return_value=(entrada, None, ouvido)):
            return tomada.checar(pedido)

    def test_take_sem_palavra_ouvida_reprova_sem_estourar(self):
        achados, resultado = self._checar([])
        self.assertIsNone(resultado)
        self.assertEqual(achados[-1].estado, "falhou")
        self.assertIn("nenhuma palavra casou", achados[-1].detalhe)

    def test_so_pontuacao_ouvida_tambem_reprova(self):
        achados, _ = self._checar([{"palavra": "...", "inicio": 0, "fim": 1, "certeza": 0.5}])
        self.assertEqual(achados[-1].estado, "falhou")

    def test_com_palavras_segue_para_as_checagens_de_texto(self):
        frases = texto.frases_da_cena(FRASES, 2)
        with mock.patch.object(tomada.medir, "resultado", return_value={}):
            achados, _ = self._checar(tudo_dito(frases))
        self.assertIn("cobertura", [a.nome for a in achados])


if __name__ == "__main__":
    unittest.main()
