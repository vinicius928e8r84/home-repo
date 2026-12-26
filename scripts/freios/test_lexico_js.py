import unittest

from scripts.freios.lexico import achar_comentarios

ANTES_DE_REGEX = (
    "return", "typeof", "case", "of", "in", "void", "delete", "throw", "new", "else", "do", "yield", "await",
)


def achar(texto, extensao=".js"):
    return achar_comentarios(extensao, texto)


class TesteDoJs(unittest.TestCase):
    def confere(self, casos):
        for texto, esperado in casos:
            with self.subTest(texto=texto):
                self.assertEqual(achar(texto), esperado)

    def test_o_trecho_inteiro_do_comentario_sai_com_a_linha(self):
        self.confere([
            ("x(); // um\n// dois\n", [(1, "// um"), (2, "// dois")]),
            ("/* a\n * b **/ x(); /* c */\n", [(1, "/* a\n * b **/"), (2, "/* c */")]),
            ("x(); /* sem fim\nx();", [(1, "/* sem fim\nx();")]),
            ("//", [(1, "//")]),
        ])

    def test_cada_extensao_usa_o_mesmo_leitor(self):
        for extensao in (".ts", ".mts", ".js", ".mjs", ".cjs"):
            with self.subTest(extensao=extensao):
                self.assertEqual(achar("x // a\n", extensao), [(1, "// a")])

    def test_texto_com_escape_e_aspas_do_outro_tipo(self):
        self.confere([
            (r"a = 'it\'s // x'; // n", [(1, "// n")]),
            (r'a = "d\"q // x"; // n', [(1, "// n")]),
            ("a = '\"'; // n", [(1, "// n")]),
            ("a = \"'\"; // n", [(1, "// n")]),
            ("a = '\\\\'; // n", [(1, "// n")]),
            ("a = 'um \\\n // dois'; // n", [(2, "// n")]),
            ('a = "um \\\n // dois"; // n', [(2, "// n")]),
            ("a = ''; // n", [(1, "// n")]),
            ('a = ""; // n', [(1, "// n")]),
        ])

    def test_aspa_sem_par_para_no_fim_da_linha(self):
        self.confere([("a = 'x\n// n", [(2, "// n")]), ('a = "x\n// n', [(2, "// n")])])

    def test_regex_com_classe_escape_e_marcas(self):
        self.confere([
            ("a = /[/'\"]/; // n", [(1, "// n")]),
            (r"a = /[\]/']/g; // n", [(1, "// n")]),
            (r"a = /\/'/; // n", [(1, "// n")]),
            (r"a = /x[\]/']y/gi; // n", [(1, "// n")]),
            (r"a = /x[/'][/']/; // n", [(1, "// n")]),
            (r"a = /x\/\/'/; // n", [(1, "// n")]),
            ("a = /x'/; // n", [(1, "// n")]),
            ("a = /'/; // n", [(1, "// n")]),
        ])

    def test_regex_depois_de_cada_palavra_que_nao_e_operando(self):
        for palavra in ANTES_DE_REGEX:
            self.confere([(palavra + " /'/ // n", [(1, "// n")])])
        for antes in ("=", "(", ",", "[", "!", "&&", "?", ":", ";", "{"):
            self.confere([(antes + " /'/ // n", [(1, "// n")])])

    def test_barra_depois_de_operando_e_divisao(self):
        for operando in ("x", "$", "x_1", "9", "f()", "a[0]", "returno", "meu_return", "x   "):
            self.confere([(operando + " / '/' // n", [(1, "// n")])])

    def test_barra_sozinha_na_linha_nao_alcanca_a_seguinte(self):
        self.confere([("a = [ / 2;\n// n", [(2, "// n")]), ("a = [ /[2;\n// n]/", [(2, "// n]/")])])

    def test_regex_na_primeira_posicao(self):
        self.confere([("/'/.test(x); // n", [(1, "// n")])])


class TesteDoMolde(unittest.TestCase):
    confere = TesteDoJs.confere

    def test_texto_do_molde_nao_conta_e_o_codigo_de_dentro_conta(self):
        self.confere([
            ("a = `// x`; // n", [(1, "// n")]),
            ("a = `\n// x\n`; // n", [(3, "// n")]),
            ("a = `${ b /* c */ } // x`; // n", [(1, "/* c */"), (1, "// n")]),
            ("a = `${b}${ /* c */ d} // x`; // n", [(1, "/* c */"), (1, "// n")]),
            ("a = `${ /* b */ }${ /* c */ }`;", [(1, "/* b */"), (1, "/* c */")]),
        ])

    def test_escape_no_molde(self):
        self.confere([
            (r"a = `\` // x`; // n", [(1, "// n")]),
            (r"a = `\${ // x`; // n", [(1, "// n")]),
            ("a = `$ { // x`; // n", [(1, "// n")]),
        ])

    def test_chaves_e_moldes_dentro_da_expressao(self):
        self.confere([
            ("a = `${ {b: {c: 1}} } // x`; // n", [(1, "// n")]),
            ("a = `${ f(`${ {d: 1} } // y`) } // x`; // n", [(1, "// n")]),
            ("a = `${ '}' } // x`; // n", [(1, "// n")]),
            ("a = `${ {}/* c */ } // x`; // n", [(1, "/* c */"), (1, "// n")]),
        ])

    def test_chave_que_fecha_fora_do_molde_nao_para_a_leitura(self):
        self.confere([
            ("} // a\n} // b\n", [(1, "// a"), (2, "// b")]),
            ("{ { } } } a = `// x`; // n", [(1, "// n")]),
        ])

    def test_molde_ou_expressao_sem_fim_nao_trava(self):
        self.confere([
            ("a = `// x", []),
            ("a = `${ b /* c */", [(1, "/* c */")]),
            ("/* a */ `${ b", [(1, "/* a */")]),
        ])


if __name__ == "__main__":
    unittest.main()
