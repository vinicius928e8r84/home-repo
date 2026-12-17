import os
import tempfile
import unittest

from scripts.video import registro
from scripts.video.observa import linhas, sessoes


def achada(**mais):
    base = {"destino": "parte", "parte": 2, "etapa": "edicao", "worker": "home-edicao-a", "modelo": "claude-bridge/claude-opus-5-5", "aberto": "t1",
            "fim": "2026-12-17T10:00:00.000Z", "horas": 0.5, "tokens": 1000, "entrada": 100, "saida": 200, "cache_lido": 300, "cache_escrito": 400,
            "custo": {"usd": 2.5, "brl": 12.5, "preco": "lista"}}
    return {**base, **mais}


class LinhaDaSessao(unittest.TestCase):
    def test_traz_modelo_tokens_cache_custo_e_horas(self):
        linha = linhas.linha_de(achada(), "serie", {})
        for campo, valor in {"tipo": "sessao", "quem": "agente", "parte": 2, "etapa": "edicao", "modelo": "claude-bridge/claude-opus-5-5", "horas": 0.5,
                             "tokens": 1000, "entrada": 100, "saida": 200, "cache_lido": 300, "cache_escrito": 400, "custo_usd": 2.5, "custo_brl": 12.5,
                             "preco": "lista", "quando": "2026-12-17T10:00:00+00:00"}.items():
            self.assertEqual(linha[campo], valor, campo)
        self.assertEqual(registro.validar(linha), [])
        self.assertNotIn("cota_7d_pct", linha)

    def test_preco_desconhecido_nao_leva_numero_de_custo(self):
        linha = linhas.linha_de(achada(custo={"usd": None, "brl": None, "preco": "desconhecido"}), "serie", {})
        self.assertEqual(linha["preco"], "desconhecido")
        self.assertNotIn("custo_usd", linha)
        self.assertNotIn("custo_brl", linha)
        self.assertEqual(registro.validar(linha), [])

    def test_fatia_da_cota_entra_quando_existe(self):
        sessao = achada()
        self.assertEqual(linhas.linha_de(sessao, "serie", {id(sessao): 3.2})["cota_7d_pct"], 3.2)


class Gravar(unittest.TestCase):
    def test_grava_na_pasta_da_parte_e_a_segunda_rodada_nao_repete(self):
        with tempfile.TemporaryDirectory() as raiz:
            sessoes_ = [achada(), achada(parte=1, etapa="roteiro", worker="home-roteiro-a"), achada(destino="ferramenta")]
            primeiro = linhas.gravar(os.path.join(raiz, "serie"), sessoes_[:2], {})
            self.assertEqual(primeiro, {"gravadas": 2, "repetidas": 0, "erros": []})
            self.assertEqual(linhas.gravar(os.path.join(raiz, "serie"), sessoes_, {}), {"gravadas": 0, "repetidas": 2, "erros": []})
            self.assertEqual(len(sessoes.ler_jsonl(os.path.join(raiz, "serie", "parte-2", "registro.jsonl"))), 1)
            self.assertEqual(len(sessoes.ler_jsonl(os.path.join(raiz, "serie", "parte-1", "registro.jsonl"))), 1)

    def test_simular_confere_e_nao_escreve(self):
        with tempfile.TemporaryDirectory() as raiz:
            achado = linhas.gravar(os.path.join(raiz, "serie"), [achada()], {}, simular=True)
            self.assertEqual(achado, {"gravadas": 1, "repetidas": 0, "erros": []})
            self.assertFalse(os.path.exists(os.path.join(raiz, "serie")))

    def test_linha_reprovada_e_contada_como_erro_e_nao_grava(self):
        with tempfile.TemporaryDirectory() as raiz:
            achado = linhas.gravar(os.path.join(raiz, "serie"), [achada(etapa="inexistente")], {})
            self.assertEqual((achado["gravadas"], len(achado["erros"])), (0, 1))
            self.assertIn("home-edicao-a", achado["erros"][0])
            self.assertEqual(sessoes.ler_jsonl(os.path.join(raiz, "serie", "parte-2", "registro.jsonl")), [])


if __name__ == "__main__":
    unittest.main()
