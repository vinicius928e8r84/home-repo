import io
import json
import os
import subprocess
import tempfile
import unittest
from contextlib import redirect_stdout
from types import SimpleNamespace
from unittest import mock

from scripts.video import cli, sessoes, sessoes_uso

ROTEIRO = {"cenas": {
    "9": {"nome": "Run", "falas": [{"texto": "Back in VS Code on my real repo. On the left the real folders."}]},
    "10": {"nome": "Answer", "falas": [{"texto": "The agent found (the number you see) candidates today."}]},
}}
FALA_DA_9 = "Okay so back in VS Code on my real repo, on the left the real folders"
A, B = "2026-12-17_10-00", "2026-12-18_10-00"


class Base(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dados, self.roteiro, self.saida = (os.path.join(tmp.name, n) for n in ("dados", "r.json", "inv.json"))
        os.makedirs(os.path.join(self.dados, "gravacao-p2-1812", B))
        with open(self.roteiro, "w", encoding="utf-8") as arquivo:
            json.dump(ROTEIRO, arquivo)
        self.textos, self.escutadas, self.duracao = {}, [], 50.0

    def escutar(self, arquivo, motor, inicio):
        self.escutadas.append(inicio)
        dito = self.textos[os.path.basename(os.path.dirname(arquivo))]
        return dito[inicio // sessoes.JANELA_S] if isinstance(dito, list) else dito

    def args(self, copiar=True):
        return SimpleNamespace(roteiro=self.roteiro, desde="2026-12-17", dados=self.dados, saida=self.saida, sem_copiar=not copiar)

    def rodar(self, no_pc, copiar_pc=lambda nome, destino: None, copiar=True, cenas=None):
        with mock.patch.object(sessoes, "escutar", self.escutar), mock.patch.object(sessoes.inventario, "listar", return_value=(["sf-v3.mp4"], [])), \
                mock.patch.object(sessoes.inventario, "sondar", return_value={"duracao_s": self.duracao}):
            return sessoes.inventariar(self.args(copiar), cenas, SimpleNamespace(listar_pc=lambda desde: no_pc, copiar_pc=copiar_pc, motor=None))


class Classificacao(unittest.TestCase):
    def test_cena_so_conta_com_a_maior_parte_de_uma_frase_do_kit(self):
        assinadas = sessoes.assinaturas([{"cena": 9, "frase": "Back in VS Code on my real repo."}, {"cena": 8, "frase": "Okay so."}])
        self.assertEqual(sessoes.cenas_dos_trechos([FALA_DA_9], assinadas), [9])
        self.assertEqual(sessoes.cenas_dos_trechos(["just testing the audio"], assinadas), [])
        self.assertEqual(assinadas[8], [])
        quatro = [{"cena": 3, "frase": f"{w} {w} {w}x {w}y"} for w in ("alpha", "bravo", "delta", "echoo")]
        self.assertEqual(len(sessoes.assinaturas(quatro)[3]), 3)
        self.assertEqual(list(sessoes.assinaturas([{"cena": 1, "frase": "alpha bravo charlie"}, {"cena": 2, "frase": "delta echo foxtrot"}], {2})), [2])

    def test_lacuna_entre_parenteses_do_kit_nao_conta(self):
        assinadas = sessoes.assinaturas([{"cena": 10, "frase": "The agent found (the number you see) candidates today."}])
        self.assertEqual(assinadas[10], [{"agent", "found", "candidates", "today"}])
        self.assertEqual(sessoes.cenas_dos_trechos(["the agent found candidates today"], assinadas), [10])


class Inventario(Base):
    def test_sessao_que_so_o_pc_tem_e_copiada_e_a_cena_aparece(self):
        self.textos = {A: FALA_DA_9, B: "the agent found candidates today"}

        def copiar(nome, destino):
            os.makedirs(os.path.join(destino, nome))
            return os.path.join(destino, nome)

        inv = self.rodar([A, B], copiar)
        self.assertEqual(inv["cenas"], {"9": [A], "10": [B]})
        self.assertEqual(inv["faltando_na_vps"], [])
        self.assertTrue(os.path.isdir(os.path.join(self.dados, "gravacao-pc-1712", A)))

    def test_pasta_que_nao_copia_vira_erro_com_a_cena_e_o_nome(self):
        self.textos = {B: "the agent found candidates today"}
        inv = self.rodar([A, B])
        self.assertEqual(inv["cenas_sem_gravacao"], [9])
        self.assertIn(f"erro: cena 9: nenhuma gravação encontrada; pastas do PC fora da VPS: {A}", sessoes.resumo(inv))

    def test_sessao_sem_cena_e_desconhecida_e_curta_so_escuta_uma_janela(self):
        self.textos = {B: "testing one two"}
        self.assertEqual(self.rodar([B], cenas={9})["desconhecidas"], [B])
        self.assertEqual(self.escutadas, [0])

    def test_sem_cena_nos_primeiros_90_s_olha_o_resto_e_para_na_primeira_janela_que_casa(self):
        self.duracao, self.textos = 500.0, {B: ["warm up", "nothing", FALA_DA_9, "never read", "never read", "never read"]}
        self.assertEqual(self.rodar([B])["cenas"]["9"], [B])
        self.assertEqual(self.escutadas, [0, 90, 180])

    def test_segunda_rodada_continua_de_onde_parou_e_aceita_cache_com_trecho(self):
        self.duracao, self.textos = 300.0, {B: ["nothing", "still", FALA_DA_9, "end"]}
        sessoes.escrever(self.rodar([B], cenas={10}), self.saida)
        self.assertEqual(len(self.escutadas), 4)
        self.rodar([B], cenas={10})
        self.assertEqual(len(self.escutadas), 4)
        sessoes.escrever({"sessoes": [{"pasta": B, "trecho": FALA_DA_9, "duracao_s": 50.0}]}, self.saida)
        self.assertEqual(self.rodar([B], cenas={9})["cenas"]["9"], [B])
        self.assertEqual(len(self.escutadas), 4)

    def test_sessao_sem_original_vira_desconhecida_com_erro(self):
        with mock.patch.object(sessoes.inventario, "listar", return_value=([], [])):
            inv = sessoes.inventariar(self.args(), None, SimpleNamespace(listar_pc=lambda desde: [B], motor=None))
        self.assertEqual((inv["desconhecidas"], inv["sessoes"][0]["erro"]), ([B], "sem sf-v3*.mp4"))

    def test_modelo_carrega_com_o_compute_type_pedido(self):
        modelo = mock.Mock()
        with mock.patch.dict("sys.modules", {"faster_whisper": SimpleNamespace(WhisperModel=modelo)}):
            sessoes.transcricao.carregar_modelo(2, "int8")
        self.assertEqual(modelo.call_args.kwargs["compute_type"], "int8")

    def test_lista_do_pc_filtra_data_e_erra_sem_resposta_e_scp_parcial_nao_conta(self):
        saida = f"{A}\nsf-v3 solto\n2026-12-16_09-00\n"
        self.assertEqual(sessoes.listar_no_pc("2026-12-17", mock.Mock(return_value=subprocess.CompletedProcess([], 0, saida, ""))), [A])
        falha = mock.Mock(return_value=subprocess.CompletedProcess([], 1, "", "timeout"))
        with self.assertRaises(sessoes.ErroDeInventario):
            sessoes.listar_no_pc("2026-12-17", falha)
        os.makedirs(os.path.join(self.dados, "d", A))
        self.assertIsNone(sessoes.copiar_do_pc(A, os.path.join(self.dados, "d"), falha))
        self.assertEqual(falha.call_args.args[0][0], "scp")


class Trava(Base):
    def recusa(self, no_pc=(B,), **mudancas):
        sessoes.escrever({"desde": "2026-12-17", "pc_mais_recente": B, "cenas": {"9": ["a"], "10": ["b"]}, **mudancas}, self.saida)
        frases = [{"cena": 9, "frase": "x"}, {"cena": 10, "frase": "y"}]
        return sessoes.recusa_da_trava(self.saida, frases, lambda desde: list(no_pc))

    def test_sem_arquivo_recusa_e_em_dia_passa(self):
        self.assertIn("sem inventário", sessoes.recusa_da_trava(self.saida, []))
        self.assertIsNone(self.recusa())

    def test_sessao_nova_no_pc_ou_cena_sem_gravacao_recusa(self):
        self.assertIn("2026-12-18_10-00_2", self.recusa((B, "2026-12-18_10-00_2")))
        self.assertIn("cena 10", self.recusa(cenas={"9": ["a"], "10": []}))

    def test_pc_fora_do_ar_recusa(self):
        self.recusa()
        erro = sessoes.ErroDeInventario("sem ssh")
        self.assertIn("--sem-inventario", sessoes.recusa_da_trava(self.saida, [{"cena": 9}], mock.Mock(side_effect=erro)))


class Comandos(Base):
    def test_candidatas_sem_inventario_nem_a_opcao_recusa_com_2(self):
        palavras = os.path.join(os.path.dirname(self.roteiro), "p.json")
        with open(palavras, "w", encoding="utf-8") as arquivo:
            json.dump([], arquivo)
        erro = io.StringIO()
        with redirect_stdout(io.StringIO()), mock.patch("sys.stderr", erro):
            self.assertEqual(cli.main(["candidatas", self.roteiro, palavras]), 2)
        self.assertIn("--inventario", erro.getvalue())
        self.assertIsNone(sessoes_uso.recusa(SimpleNamespace(sem_inventario=True, inventario=None), self.roteiro))

    def test_comando_sai_com_1_quando_falta_cena_e_sem_copiar_nao_chama_o_scp(self):
        self.textos = {B: "nothing"}
        args = SimpleNamespace(roteiro=self.roteiro, desde="2026-12-17", dados=self.dados, saida=self.saida, cenas="9-10", sem_copiar=True)
        with redirect_stdout(io.StringIO()), mock.patch.object(sessoes, "listar_no_pc", return_value=[A, B]), mock.patch.object(sessoes, "copiar_do_pc") as scp, \
                mock.patch.object(sessoes, "escutar", self.escutar), mock.patch.object(sessoes.inventario, "listar", return_value=(["x.mp4"], [])), \
                mock.patch.object(sessoes.inventario, "sondar", return_value={"duracao_s": 1.0}):
            self.assertEqual(sessoes_uso.comando(args, lambda texto, destino: destino.write(texto + "\n")), 1)
        scp.assert_not_called()
        with open(self.saida, encoding="utf-8") as arquivo:
            salvo = json.load(arquivo)
        self.assertEqual((salvo["faltando_na_vps"], list(salvo["cenas"])), ([A], ["9", "10"]))
