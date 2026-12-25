import ast
import glob
import json
import os
import re

RAIZ = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
REGISTRO = os.path.join("docs", "video", "regras")
OUTRO_REGISTRO = os.path.join("docs", "video", "regras-antes-da-edicao.json")
PASTA_DE_TRAVAS = os.path.join("docs", "video", "travas")
PREFIXO = "test_mutante_"
LETRAS_DO_MOTIVO = 40
CAMPOS = ("id", "frase", "data", "fonte")
ETAPAS = ("roteiro", "prosodia", "treino", "teleprompter", "mapa-tldraw", "processo", "edicao")
LINHA_DE_TRAVA = re.compile(r"^\| `([a-z0-9-]+)` \((?:#\d+|experimental\b)[^|]*\|(.*)\|\s*$", re.M)
LETRAS_DA_LINHA = 20


def ler(raiz, relativo):
    with open(os.path.join(raiz, relativo), encoding="utf-8") as arquivo:
        return arquivo.read()


def arquivos_da_pasta(raiz, pasta, extensao):
    return sorted(glob.glob(os.path.join(raiz, pasta, "*" + extensao)))


def carregar(raiz=RAIZ):
    registro = {"regras": []}
    for caminho in arquivos_da_pasta(raiz, REGISTRO, ".json") + [os.path.join(raiz, OUTRO_REGISTRO)]:
        with open(caminho, encoding="utf-8") as arquivo:
            parte = json.load(arquivo)
        if "nota" in parte:
            registro.setdefault("nota", parte["nota"])
        registro["regras"] = registro["regras"] + parte["regras"]
    tabelas = "".join(ler(raiz, caminho) for caminho in arquivos_da_pasta(raiz, PASTA_DE_TRAVAS, ".md"))
    return registro, tabelas


def experimental(trava, raiz=RAIZ):
    try:
        registro = carregar(raiz)[0]
        return any(t.get("id") == trava and t.get("experimental") is True for regra in registro["regras"] for t in regra.get("travas", []))
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return False


def linhas_de_trava(tabelas):
    achadas = {}
    for achado in LINHA_DE_TRAVA.finditer(tabelas):
        achadas[achado.group(1)] = achado.group(2).split("|")[-1].strip()
    return achadas


def letras(texto):
    return sum(1 for caractere in texto if caractere.isalpha())


def dentro_da_raiz(raiz, relativo):
    base = os.path.realpath(raiz)
    alvo = os.path.realpath(os.path.join(base, relativo))
    return alvo.startswith(base + os.sep)


def tem_assercao(funcao):
    for no in ast.walk(funcao):
        if isinstance(no, ast.Assert):
            return True
        if isinstance(no, ast.Call):
            alvo = no.func
            nome = alvo.attr if isinstance(alvo, ast.Attribute) else getattr(alvo, "id", "")
            if nome.startswith("assert"):
                return True
    return False


def funcoes_do_arquivo(caminho):
    with open(caminho, encoding="utf-8") as arquivo:
        arvore = ast.parse(arquivo.read())
    soltas = {no.name: tem_assercao(no) for no in arvore.body if isinstance(no, ast.FunctionDef)}
    classes = {
        no.name: {filho.name: tem_assercao(filho) for filho in no.body if isinstance(filho, ast.FunctionDef)}
        for no in arvore.body
        if isinstance(no, ast.ClassDef)
    }
    return soltas, classes


def defeito_da_assercao(tem):
    return None if tem else "a função de mutante não tem nenhuma asserção (assert ou self.assert*)"


def defeito_do_formato(raiz, caminho, partes):
    if not caminho.endswith(".py") or not dentro_da_raiz(raiz, caminho):
        return "o arquivo do teste deve ser um .py dentro do repositório"
    if not partes[-1].startswith(PREFIXO):
        return f"o nome da função de mutante deve começar com {PREFIXO}"
    if not os.path.isfile(os.path.join(raiz, caminho)):
        return "o arquivo do teste não existe"
    return None


def defeito_da_funcao(arquivo, partes):
    try:
        soltas, classes = funcoes_do_arquivo(arquivo)
    except (SyntaxError, ValueError):
        return "o arquivo do teste não é Python válido"
    if len(partes) == 1:
        if partes[0] not in soltas:
            return "a função do teste não existe no arquivo"
        return defeito_da_assercao(soltas[partes[0]])
    if partes[0] not in classes:
        return "a classe do teste não existe no arquivo"
    if partes[1] not in classes[partes[0]]:
        return "a função do teste não existe na classe"
    return defeito_da_assercao(classes[partes[0]][partes[1]])


def defeito_do_teste(raiz, teste):
    caminho, separador, alvo = teste.partition("::")
    partes = alvo.split(".")
    if not separador or not alvo or len(partes) > 2 or not all(partes):
        return "o teste deve ter a forma arquivo.py::Classe.test_mutante_x"
    return defeito_do_formato(raiz, caminho, partes) or defeito_da_funcao(os.path.join(raiz, caminho), partes)


def defeitos_da_regra(regra, vistos):
    nome = regra.get("id") or "(sem id)"
    achados = [
        f"{nome}: falta {campo}. Conserto: preencha {campo} na regra de {REGISTRO}"
        for campo in CAMPOS
        if not regra.get(campo)
    ]
    if regra.get("id") in vistos:
        achados.append(f"{nome}: id repetido. Conserto: dê um id próprio a cada regra")
    vistos.add(regra.get("id"))
    return achados


def defeitos_do_motivo(regra):
    nome = regra.get("id") or "(sem id)"
    ouvido = regra.get("so_ouvido")
    if ouvido and letras(ouvido.get("motivo") or "") < LETRAS_DO_MOTIVO:
        return [
            f"{nome}: so_ouvido com motivo de menos de {LETRAS_DO_MOTIVO} letras. "
            "Conserto: escreva por que o código não mede esta parte"
        ]
    return []


def defeitos_da_etapa(regra):
    nome = regra.get("id") or "(sem id)"
    achados = []
    if "etapa" in regra and regra["etapa"] not in ETAPAS:
        achados.append(f"{nome}: etapa '{regra['etapa']}' fora da lista. Conserto: use uma de {', '.join(ETAPAS)}")
    vezes = regra.get("vezes", 1)
    if isinstance(vezes, bool) or not isinstance(vezes, int) or vezes < 1:
        achados.append(f"{nome}: vezes deve ser um número inteiro de 1 para cima. Conserto: conte as vezes que o dono disse a regra")
    return achados


def defeitos_da_garantia(regra):
    nome = regra.get("id") or "(sem id)"
    ouvido = regra.get("so_ouvido")
    if regra.get("travas") or (ouvido and ouvido.get("motivo")):
        return []
    return [
        f"{nome}: sem trava nem so_ouvido com motivo. "
        f"Conserto: ligue a regra a uma trava em {REGISTRO} ou escreva o so_ouvido com o motivo"
    ]


def defeitos_da_trava(raiz, regra, trava):
    rotulo = f"{regra.get('id')}/{trava.get('id') or '(sem id)'}"
    teste = trava.get("teste")
    if not trava.get("id"):
        return [f"{rotulo}: trava sem id. Conserto: dê à trava o id da linha dela nas tabelas de travas"]
    if not teste and not trava.get("issue"):
        return [f"{rotulo}: sem teste nem issue. Conserto: cite o teste de mutante, ou a issue enquanto a trava está a construir"]
    defeito = defeito_do_teste(raiz, teste) if teste else None
    return [f"{rotulo}: {defeito} ({teste})"] if defeito else []


def defeitos_das_travas(raiz, regras):
    achados = []
    for regra in regras:
        for trava in regra.get("travas") or []:
            achados.extend(defeitos_da_trava(raiz, regra, trava))
    return achados


def defeitos_das_tabelas(regras, tabelas):
    linhas = linhas_de_trava(tabelas)
    achados = []
    citadas = {trava.get("id") for regra in regras for trava in regra.get("travas") or []}
    for trava in sorted(citadas - set(linhas)):
        achados.append(f"{trava}: sem linha nas tabelas de travas. Conserto: escreva a linha da trava na tabela do grupo dela, em docs/video/travas/")
    for trava, mutante in sorted(linhas.items()):
        if trava not in citadas:
            achados.append(f"{trava}: trava sem regra. Conserto: cite a trava em uma regra de {REGISTRO}")
        if letras(mutante) < LETRAS_DA_LINHA:
            achados.append(f"{trava}: linha sem teste de mutante. Conserto: descreva na tabela o mutante que a prova")
    return achados


def problemas(registro, tabelas, raiz=RAIZ):
    regras = registro.get("regras") or []
    vistos = set()
    achados = []
    for regra in regras:
        achados.extend(defeitos_da_regra(regra, vistos))
        achados.extend(defeitos_da_garantia(regra))
        achados.extend(defeitos_do_motivo(regra))
        achados.extend(defeitos_da_etapa(regra))
    achados.extend(defeitos_das_travas(raiz, regras))
    achados.extend(defeitos_das_tabelas(regras, tabelas))
    return achados
