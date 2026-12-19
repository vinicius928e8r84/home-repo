import ast
import hashlib
import posixpath
import re
from dataclasses import dataclass

PADRAO_DE_MODULO = re.compile(r"[A-Za-z_]\w*(?:\.[A-Za-z_]\w*)+")
PADRAO_DE_IMPORT = re.compile(r"\bfrom\s+([A-Za-z_][\w.]*)\s+import\s+([\w, ]+)")
PADRAO_DE_VARIAVEL = re.compile(r"[A-Z][A-Z0-9_]{2,}")
FUNCOES_DE_IMPORTACAO = {"import_module", "__import__"}
FUNCOES_DE_AMBIENTE = {"get", "getenv", "pop", "setdefault"}
EXTENSOES_DE_CAMINHO = (".py", ".sh", ".js", ".mjs", ".cjs", ".ts", ".mts", ".json", ".md", ".yml", ".yaml", ".toml", ".txt")
PREFIXOS_DE_SISTEMA = ("/tmp", "/usr", "/proc", "/dev", "/sys", "/etc", "/bin", "/lib", "/var", "/opt", "/run")
LIMITE_DE_ARQUIVOS_DE_PASTA = 400
VERSAO_DA_ANALISE = b"2\0"


@dataclass(frozen=True)
class Analise:
    modulos: frozenset
    prefixos: frozenset
    caminhos: frozenset
    variaveis: frozenset
    absolutos: frozenset
    incertezas: tuple
    irmaos: frozenset = frozenset()

    def para_json(self):
        return {
            "modulos": sorted(self.modulos), "prefixos": sorted(self.prefixos), "caminhos": sorted(self.caminhos),
            "variaveis": sorted(self.variaveis), "absolutos": sorted(self.absolutos), "incertezas": list(self.incertezas),
            "irmaos": sorted(self.irmaos),
        }

    @classmethod
    def de_json(cls, dados):
        return cls(
            frozenset(dados["modulos"]), frozenset(dados["prefixos"]), frozenset(dados["caminhos"]),
            frozenset(dados["variaveis"]), frozenset(dados["absolutos"]), tuple(dados["incertezas"]),
            frozenset(dados["irmaos"]),
        )


@dataclass(frozen=True)
class Fechamento:
    arquivos: frozenset
    variaveis: frozenset
    absolutos: frozenset
    incertezas: tuple
    candidatos: frozenset = frozenset()


def nome_do_modulo(caminho):
    partes = caminho[:-3].split("/")
    if partes[-1] == "__init__":
        partes = partes[:-1]
    return ".".join(partes)


def _pacote_do_arquivo(caminho):
    nome = nome_do_modulo(caminho)
    return nome if caminho.split("/")[-1] == "__init__.py" else nome.rpartition(".")[0]


def _nome_do_alvo(alvo):
    return alvo.func.attr if isinstance(alvo.func, ast.Attribute) else getattr(alvo.func, "id", "")


class _Coletor:
    def __init__(self, pacote):
        self.pacote = pacote
        self.modulos = set()
        self.prefixos = set()
        self.caminhos = set()
        self.variaveis = set()
        self.absolutos = set()
        self.irmaos = set()
        self.incertezas = []

    def importar(self, no):
        for alias in no.names:
            self.modulos.add(alias.name)

    def importar_de(self, no):
        base = no.module or ""
        if no.level:
            partes = self.pacote.split(".") if self.pacote else []
            partes = partes[: len(partes) - (no.level - 1)] if no.level > 1 else partes
            base = ".".join(partes + ([no.module] if no.module else []))
        self.modulos.add(base)
        for alias in no.names:
            self.modulos.add(f"{base}.{alias.name}" if base else alias.name)

    def texto(self, valor):
        if valor.isidentifier() and len(valor) <= 80:
            self.irmaos.add(valor)
        for achado in PADRAO_DE_MODULO.findall(valor):
            self.modulos.add(achado)
        for origem, nomes in PADRAO_DE_IMPORT.findall(valor):
            self.modulos.add(origem)
            self.modulos.update(f"{origem}.{n.strip()}" for n in nomes.split(","))
        self.caminho_ou_variavel(valor)

    def caminho_ou_variavel(self, valor):
        if PADRAO_DE_VARIAVEL.fullmatch(valor):
            self.variaveis.add(valor)
        if "\n" in valor or len(valor) > 300 or not ("/" in valor or valor.endswith(EXTENSOES_DE_CAMINHO)):
            return
        if valor.startswith("/"):
            if not any(valor == p or valor.startswith(p + "/") for p in PREFIXOS_DE_SISTEMA):
                self.absolutos.add(valor)
        else:
            self.caminhos.add(valor)

    def chamada(self, no):
        nome = _nome_do_alvo(no)
        if nome in FUNCOES_DE_IMPORTACAO:
            self.importacao_dinamica(no)

    def importacao_dinamica(self, no):
        argumento = no.args[0] if no.args else None
        if isinstance(argumento, ast.Constant) and isinstance(argumento.value, str):
            self.modulos.add(argumento.value)
        elif isinstance(argumento, ast.JoinedStr) and argumento.values and isinstance(argumento.values[0], ast.Constant):
            self.prefixos.add(str(argumento.values[0].value))
        else:
            self.incertezas.append(f"importação dinâmica sem nome fixo na linha {no.lineno}")

    def visitar(self, arvore):
        for no in ast.walk(arvore):
            if isinstance(no, ast.Import):
                self.importar(no)
            elif isinstance(no, ast.ImportFrom):
                self.importar_de(no)
            elif isinstance(no, ast.Constant) and isinstance(no.value, str):
                self.texto(no.value)
            elif isinstance(no, ast.Call):
                self.chamada(no)

    def resultado(self):
        return Analise(
            frozenset(self.modulos), frozenset(self.prefixos), frozenset(self.caminhos),
            frozenset(self.variaveis), frozenset(self.absolutos), tuple(self.incertezas), frozenset(self.irmaos),
        )


def analisar(caminho, texto):
    coletor = _Coletor(_pacote_do_arquivo(caminho))
    try:
        arvore = ast.parse(texto)
    except (SyntaxError, ValueError) as erro:
        coletor.incertezas.append(f"não foi possível ler {caminho}: {erro}")
        return coletor.resultado()
    coletor.visitar(arvore)
    return coletor.resultado()


class Repositorio:
    def __init__(self, arquivos, ler, memoria=None):
        self.arquivos = frozenset(arquivos)
        self.ler = ler
        self.memoria = memoria
        self.pastas = {p for a in self.arquivos for p in _pastas_de(a)}
        self._analises = {}
        self._fechamentos = {}

    def analise(self, caminho):
        if caminho not in self._analises:
            self._analises[caminho] = self._analisar_ou_lembrar(caminho)
        return self._analises[caminho]

    def _analisar_ou_lembrar(self, caminho):
        dados = self.ler(caminho) or b""
        sha = hashlib.sha256(VERSAO_DA_ANALISE + caminho.encode() + b"\0" + dados).hexdigest()
        lembrada = self.memoria.obter(sha) if self.memoria else None
        if lembrada is not None:
            return lembrada
        analise = analisar(caminho, dados.decode("utf-8", errors="replace"))
        if self.memoria:
            self.memoria.guardar(sha, analise)
        return analise

    def arquivos_do_modulo(self, nome):
        base = nome.replace(".", "/")
        achados = []
        for candidato in (f"{base}.py", f"{base}/__init__.py"):
            if candidato in self.arquivos:
                achados.append(candidato)
        if achados:
            achados += self._pacotes_acima(base)
        return achados

    def _pacotes_acima(self, base):
        partes = base.split("/")[:-1]
        iniciadores = (f"{'/'.join(partes[:i])}/__init__.py" for i in range(1, len(partes) + 1))
        return [i for i in iniciadores if i in self.arquivos]

    def arquivos_do_prefixo(self, prefixo):
        pasta = prefixo.replace(".", "/").rstrip("/")
        pasta = pasta if prefixo.endswith(".") else posixpath.dirname(pasta)
        return [a for a in self.arquivos if a.startswith(pasta + "/") and a.endswith(".py")]

    def arquivos_do_caminho(self, texto, pasta_do_arquivo):
        achados = []
        for alvo in (posixpath.normpath(posixpath.join(pasta_do_arquivo, texto)), posixpath.normpath(texto)):
            if alvo in self.arquivos:
                achados.append(alvo)
            elif alvo in self.pastas:
                achados += sorted(a for a in self.arquivos if a.startswith(alvo + "/") and not posixpath.basename(a).startswith("test_"))[
                    :LIMITE_DE_ARQUIVOS_DE_PASTA
                ]
        return achados

    def fechamento(self, caminho):
        if caminho not in self._fechamentos:
            self._fechamentos[caminho] = self._calcular(caminho)
        return self._fechamentos[caminho]

    def _calcular(self, caminho):
        vistos = set()
        fila = [caminho, *self._pacotes_acima(caminho[:-3] if caminho.endswith('.py') else caminho)]
        variaveis, absolutos, incertezas, candidatos = set(), set(), [], set()
        while fila:
            atual = fila.pop()
            if atual in vistos:
                continue
            vistos.add(atual)
            if not atual.endswith(".py"):
                continue
            analise = self.analise(atual)
            variaveis |= analise.variaveis
            absolutos |= analise.absolutos
            incertezas += [f"{atual}: {i}" for i in analise.incertezas]
            candidatos |= self._candidatos(atual, analise)
            fila += self._referencias(atual, analise)
        return Fechamento(
            frozenset(vistos), frozenset(variaveis), frozenset(absolutos), tuple(incertezas), frozenset(candidatos)
        )

    def _candidatos(self, atual, analise):
        pasta = posixpath.dirname(atual)
        return {posixpath.normpath(posixpath.join(pasta, t)) for t in analise.caminhos} | {
            posixpath.normpath(t) for t in analise.caminhos
        }

    def _referencias(self, atual, analise):
        achados = []
        for nome in analise.modulos:
            achados += self.arquivos_do_modulo(nome)
        for prefixo in analise.prefixos:
            achados += self.arquivos_do_prefixo(prefixo)
        pasta = posixpath.dirname(atual)
        for texto in analise.caminhos:
            achados += self.arquivos_do_caminho(texto, pasta)
        for nome in analise.irmaos | {m.split(".")[0] for m in analise.modulos}:
            irmao = posixpath.join(pasta, nome + ".py")
            if irmao in self.arquivos:
                achados.append(irmao)
        return achados


def _pastas_de(caminho):
    partes = caminho.split("/")[:-1]
    return ["/".join(partes[: i + 1]) for i in range(len(partes))]
