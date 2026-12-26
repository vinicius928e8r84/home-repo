import hashlib
import json
import re
from pathlib import Path
from typing import NamedTuple

from scripts.video.publicar.api import ErroDeEnvio

NAO_LISTADO = "unlisted"
PRIVADO = "private"
DO_LONGO = ("miniatura", "legenda")
TEXTOS = ("video", "titulo", "descricao", "miniatura", "legenda", "canal", "privacidade")
CAMPOS = {*TEXTOS, "duracao_s", "para_criancas"}
PARES = "pares"
DO_PAR = {"titulo", "miniatura"}
MAXIMO_DE_PARES = 3
CAPITULO = re.compile(r"^(?:(\d+):)?(\d{1,2}):(\d{2}) (\S.*)$", re.M)
TEMPO = r"(\d{2}):(\d{2}):(\d{2}),(\d{3})"
FALA = re.compile(rf"^{TEMPO} --> {TEMPO}$", re.M)
POR_PREENCHER = re.compile(r"\[[A-Z][A-Z ]+\]")
IMAGENS = {b"\x89PNG": "image/png", b"\xff\xd8\xff": "image/jpeg"}
MIB = 1024 * 1024
FOLGA_DA_DURACAO_S = 0.5
FOLGA_DO_CAPITULO_S = 2.0
CAPITULO_MINIMO_S = 10


class Pacote(NamedTuple):
    pasta: Path
    dados: dict
    rascunho: bool = False
    privado: bool = False

    def arquivo(self, campo):
        return self.pasta / self.dados[campo]

    def descricao(self):
        return self.arquivo("descricao").read_text(encoding="utf-8").strip()


def privacidade(pacote):
    return PRIVADO if getattr(pacote, "privado", False) else NAO_LISTADO


def sha256(caminho):
    soma = hashlib.sha256()
    with open(caminho, "rb") as arquivo:
        for bloco in iter(lambda: arquivo.read(4 * MIB), b""):
            soma.update(bloco)
    return soma.hexdigest()


def tipo_da_imagem(caminho):
    with open(caminho, "rb") as arquivo:
        inicio = arquivo.read(4)
    return next((tipo for marca, tipo in IMAGENS.items() if inicio.startswith(marca)), None)


def ler(caminho, aceita_curto=False):
    caminho = Path(caminho).resolve()
    try:
        dados = json.loads(caminho.read_text(encoding="utf-8"))
    except (OSError, ValueError) as erro:
        raise ErroDeEnvio(f"não consegui ler o pacote {caminho}") from erro
    curto = aceita_curto and isinstance(dados, dict) and set(dados) == CAMPOS - set(DO_LONGO)
    if not isinstance(dados, dict) or not (curto or set(dados) - {PARES} == CAMPOS):
        raise ErroDeEnvio(f"o pacote precisa ter exatamente: {', '.join(sorted(CAMPOS))}")
    errados = [c for c in TEXTOS if c in dados and (not isinstance(dados[c], str) or not dados[c].strip())]
    if errados:
        raise ErroDeEnvio(f"texto obrigatório no pacote: {', '.join(errados)}")
    if isinstance(dados["duracao_s"], bool) or not isinstance(dados["duracao_s"], (int, float)) or dados["duracao_s"] <= 0:
        raise ErroDeEnvio("duracao_s: a duração esperada, em segundos")
    _conferir_pares(dados)
    return Pacote(caminho.parent, dados)


def _par_inteiro(par):
    return isinstance(par, dict) and set(par) == DO_PAR and all(isinstance(v, str) and v.strip() for v in par.values())


def _conferir_pares(dados):
    if PARES not in dados:
        return
    pares = dados[PARES]
    if not isinstance(pares, list) or not 1 <= len(pares) <= MAXIMO_DE_PARES or not all(map(_par_inteiro, pares)):
        raise ErroDeEnvio(f"pares: de 1 a {MAXIMO_DE_PARES}, cada um com título e miniatura")
    if pares[0] != {campo: dados[campo] for campo in DO_PAR}:
        raise ErroDeEnvio("o primeiro par precisa ser o título e a miniatura do pacote")


def pares(pacote):
    return pacote.dados.get(PARES) or [{campo: pacote.dados[campo] for campo in DO_PAR}]


def com_par(pacote, numero):
    return pacote._replace(dados=pacote.dados | pares(pacote)[numero])


def problemas_das_travas(dados, pedida=NAO_LISTADO):
    achados = []
    if dados["privacidade"] != pedida:
        achados.append(f"privacidade {dados['privacidade']!r}: este comando só envia como {pedida!r}; tornar público é do dono")
    if dados["para_criancas"] is not False:
        achados.append("para_criancas precisa estar declarado como false")
    return achados


def problemas_dos_textos(pacote):
    titulo, descricao = pacote.dados["titulo"], pacote.descricao()
    achados = [] if titulo == titulo.strip() else ["o título tem espaço sobrando"]
    if len(titulo) > 100:
        achados.append(f"título com {len(titulo)} caracteres, máximo 100")
    if not descricao or len(descricao.encode("utf-8")) > 5000:
        achados.append("a descrição precisa ter de 1 a 5000 bytes")
    if re.search(r"[<>]", titulo + descricao):
        achados.append("título e descrição não podem ter < nem >")
    achados += [f"falta preencher {m}" for m in POR_PREENCHER.findall(titulo + "\n" + descricao)]
    return achados


def segundos(h, m, s, ms=0):
    return int(h or 0) * 3600 + int(m) * 60 + int(s) + int(ms) / 1000


def falas(texto):
    return [(segundos(*g[:4]), segundos(*g[4:])) for g in FALA.findall(texto.replace("\r\n", "\n"))]


def capitulos(descricao):
    return [(segundos(h, m, s), nome) for h, m, s, nome in CAPITULO.findall(descricao)]


def problemas_da_legenda(tempos, duracao):
    if not tempos:
        return ["a legenda .srt não tem nenhuma fala"]
    achados = []
    if any(fim <= inicio for inicio, fim in tempos) or tempos != sorted(tempos):
        achados.append("a legenda tem tempo fora de ordem")
    if tempos[-1][1] > duracao + FOLGA_DA_DURACAO_S:
        achados.append(f"a legenda acaba em {tempos[-1][1]:.1f} s, depois do vídeo ({duracao:.1f} s)")
    return achados


def problemas_dos_capitulos(lista, tempos, duracao):
    if len(lista) < 3 or lista[0][0] != 0:
        return ["a descrição precisa de 3 capítulos ou mais, o primeiro em 00:00"]
    marcos = [inicio for inicio, _ in lista] + [duracao]
    achados = [
        f"capítulo {nome!r} com menos de {CAPITULO_MINIMO_S} s ou fora de ordem"
        for (inicio, nome), fim in zip(lista, marcos[1:]) if fim - inicio < CAPITULO_MINIMO_S
    ]
    achados += [
        f"capítulo {nome!r}: nenhuma fala começa perto de {inicio:.0f} s"
        for inicio, nome in lista[1:] if all(abs(fala - inicio) > FOLGA_DO_CAPITULO_S for fala, _ in tempos)
    ]
    return achados


def problemas_da_miniatura(caminho, sondar):
    if tipo_da_imagem(caminho) is None:
        return ["a miniatura precisa ser PNG ou JPEG"]
    if caminho.stat().st_size > 50 * MIB:
        return ["a miniatura passa de 50 MiB"]
    imagem = sondar(caminho)["streams"][0]
    largura, altura = imagem["width"], imagem["height"]
    return [] if largura >= 1280 and largura * 9 == altura * 16 else [f"miniatura {largura}x{altura}, pedido 16:9 com 1280 ou mais de largura"]


def problemas_da_duracao(sonda, duracao):
    medida = float(sonda["format"]["duration"])
    return [] if abs(medida - duracao) <= FOLGA_DA_DURACAO_S else [f"o vídeo tem {medida:.1f} s, esperado {duracao:.1f} s"]


def problemas_do_video(caminho, duracao, sondar):
    from scripts.video.conferir import compressao
    sonda = sondar(caminho)
    return problemas_da_duracao(sonda, duracao) + compressao.problemas_da_imagem(sonda) + compressao.problemas_do_x264(caminho) + compressao.problemas_do_som(sonda, caminho)


def problemas_do_longo(pacote, duracao, sondar):
    tempos = falas(pacote.arquivo("legenda").read_text(encoding="utf-8"))
    achados = problemas_da_legenda(tempos, duracao) + problemas_dos_capitulos(capitulos(pacote.descricao()), tempos, duracao)
    return achados + problemas_da_miniatura(pacote.arquivo("miniatura"), sondar)


def problemas(pacote):
    from scripts.video.conferir.base import ErroDeConferencia, sondar
    achados = problemas_das_travas(pacote.dados, privacidade(pacote))
    ausentes = [c for c in ("video", "descricao", *DO_LONGO) if c in pacote.dados and not pacote.arquivo(c).is_file()]
    if ausentes:
        return achados + [f"{c}: o arquivo {pacote.arquivo(c)} não existe" for c in ausentes]
    duracao = float(pacote.dados["duracao_s"])
    try:
        achados += problemas_dos_textos(pacote)
        achados += problemas_do_longo(pacote, duracao, sondar) if "legenda" in pacote.dados else []
        video = pacote.arquivo("video")
        achados += problemas_da_duracao(sondar(video), duracao) if pacote.rascunho else problemas_do_video(video, duracao, sondar)
    except (ErroDeConferencia, UnicodeDecodeError) as erro:
        achados.append(str(erro))
    return achados
