import unittest

from scripts.video.montar.exige_numpy import NO_CI, TEM_NUMPY, exige_numpy

if TEM_NUMPY or NO_CI:
    from scripts.video.conferir.base import EXPERIMENTAL, FALHA, OK, SEM, Relatorio, indice, limiar_de_fala, mmss, nivel_db


@exige_numpy
class Relatorios(unittest.TestCase):
    def test_trava_sem_problema_passa_e_com_problema_reprova(self):
        r = Relatorio()
        r.trava("som", "volume", [], "ok")
        r.trava("som", "pico", ["alto"], "ok")
        r.sem_medida("som", "salto", "sem lista")
        r.aviso("som", "x", ["a"], "ok")
        self.assertEqual([i["estado"] for i in r.itens], [OK, FALHA, SEM, "aviso"])
        self.assertEqual(r.contagem(), {OK: 1, FALHA: 1, "aviso": 1, SEM: 1, EXPERIMENTAL: 0})
        self.assertEqual(len(r.falhas()), 1)

    def test_trava_experimental_que_reprova_nao_e_falha(self):
        r = Relatorio()
        r.trava_experimental("soltas", "a", ["x"], "ok")
        r.trava_experimental("soltas", "b", [], "ok")
        self.assertEqual([i["estado"] for i in r.itens], [EXPERIMENTAL, OK])
        self.assertEqual([], r.falhas())

    def test_minutos_e_segundos(self):
        self.assertEqual(mmss(75.5), "01:15.50")


@exige_numpy
class Niveis(unittest.TestCase):
    def test_nivel_de_seno_e_limiar_de_fala(self):
        import numpy as np

        t = np.arange(48000) / 48000
        x = (0.1 * np.sin(2 * np.pi * 440 * t)).astype(np.float32)
        db = nivel_db(x)
        self.assertAlmostEqual(float(db.mean()), -23.0, delta=0.3)
        self.assertLess(limiar_de_fala(db), float(db.max()))
        self.assertEqual(indice(0.01), 2)


def grupo_de(n):
    import ast

    if isinstance(n, ast.Subscript) and isinstance(n.value, ast.Name) and n.value.id == "LIMITES" and isinstance(n.slice, ast.Constant):
        return n.slice.value
    return None


def apelidos(escopo):
    import ast

    achados = {}
    for n in ast.walk(escopo):
        if not isinstance(n, ast.Assign):
            continue
        alvos, vals = n.targets, [n.value]
        if isinstance(n.targets[0], ast.Tuple) and isinstance(n.value, ast.Tuple):
            alvos, vals = n.targets[0].elts, n.value.elts
        achados.update({t.id: grupo_de(v) for t, v in zip(alvos, vals) if isinstance(t, ast.Name) and grupo_de(v)})
    return achados


def chave_lida(n, ap):
    import ast

    if isinstance(n, ast.Subscript) and isinstance(n.slice, ast.Constant):
        dono, chave = n.value, n.slice.value
    elif isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr == "get" and n.args and isinstance(n.args[0], ast.Constant):
        dono, chave = n.func.value, n.args[0].value
    else:
        return None
    g = grupo_de(dono) or (ap.get(dono.id) if isinstance(dono, ast.Name) else None)
    return (g, chave) if g else None


def chaves_lidas(pasta):
    import ast

    saida = set()
    for arquivo in pasta.glob("*.py"):
        if arquivo.name.startswith("test_"):
            continue
        arv = ast.parse(arquivo.read_text(encoding="utf-8"))
        for esc in [arv] + [n for n in ast.walk(arv) if isinstance(n, ast.FunctionDef)]:
            ap = apelidos(esc)
            saida |= {x for x in (chave_lida(n, ap) for n in ast.walk(esc)) if x}
    return saida


class Limites(unittest.TestCase):
    def test_toda_chave_de_limites_json_e_lida_no_grupo_dela(self):
        import json
        from pathlib import Path

        pasta = Path(__file__).parent
        dados = json.loads((pasta / "limites.json").read_text(encoding="utf-8"))
        lidas = chaves_lidas(pasta)
        self.assertEqual([f"{g}.{k}" for g, v in dados.items() for k in v if (g, k) not in lidas], [])

    def test_o_leitor_nao_aceita_o_nome_de_outro_grupo(self):
        import ast

        arv = ast.parse('def f():\n    a = LIMITES["som"]\n    return a["lufs"]\n\ndef g():\n    return {"imagem": 1}["largura"]\n')
        lidas = {x for esc in [arv] + [n for n in ast.walk(arv) if isinstance(n, ast.FunctionDef)] for x in (chave_lida(n, apelidos(esc)) for n in ast.walk(esc)) if x}
        self.assertEqual(lidas, {("som", "lufs")})
