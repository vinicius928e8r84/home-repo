import os
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

from scripts.video import aprovado

PASTA_DAS_FONTES = Path(__file__).resolve().parent / "fontes-tipo"
FONTE_DO_MOTION = "Shantell Sans"
SEM_DE_ONDE = "não anotado no aprovado.json: pergunte ao dono"
FORMATO = "%{family}|%{fullname}|%{style}\n"


@dataclass
class Material:
    arquivo: str
    sha256: str
    de_onde: str
    usado_em: list = field(default_factory=list)


def texto_de(valor):
    return valor.strip() if isinstance(valor, str) else ""


def materiais_da_entrada(nome, entrada):
    brutos = entrada.get("materiais")
    achados = []
    for bruto in brutos if isinstance(brutos, list) else []:
        bruto = bruto if isinstance(bruto, dict) else {}
        achados.append(Material(texto_de(bruto.get("arquivo")), texto_de(bruto.get("sha256")).lower(), texto_de(bruto.get("de_onde")), [nome]))
    return achados


def juntar(juntos, material):
    visto = juntos.setdefault((material.arquivo, material.sha256), material)
    if visto is not material:
        visto.usado_em += material.usado_em
        visto.de_onde = visto.de_onde or material.de_onde


def materiais_do_aprovado(animacoes, visuais):
    juntos = {}
    for lista, entradas in (("animacoes", animacoes), ("visuais", visuais)):
        for posicao, entrada in enumerate(entradas):
            nome = aprovado.nome_da_entrada(lista, entrada, posicao)
            for material in materiais_da_entrada(nome, entrada):
                juntar(juntos, material)
    return list(juntos.values())


def defeito_do_material(material, hashes):
    if not material.arquivo:
        return "o material não diz o arquivo"
    if not os.path.isfile(material.arquivo):
        return "o arquivo não existe na máquina" + ("" if material.sha256 else " e não tem sha256 gravado")
    if not material.sha256:
        return "sem sha256 gravado: material sem sha256 conta como ausente"
    if material.arquivo not in hashes:
        hashes[material.arquivo] = aprovado.sha256_do_arquivo(material.arquivo)
    if hashes[material.arquivo] != material.sha256:
        return f"o sha256 do arquivo ({hashes[material.arquivo][:12]}…) é diferente do gravado ({material.sha256[:12]}…): é outro arquivo no lugar"
    return None


def achados_dos_materiais(animacoes, visuais):
    hashes, achados = {}, []
    for material in materiais_do_aprovado(animacoes, visuais):
        defeito = defeito_do_material(material, hashes)
        if defeito:
            onde = ", ".join(material.usado_em)
            achados.append(f"{material.arquivo or '(sem arquivo)'}: {defeito}; usado em {onde}; de onde vem: {material.de_onde or SEM_DE_ONDE}")
    return achados


def contar_materiais(animacoes, visuais):
    return len(materiais_do_aprovado(animacoes, visuais))


def nomes_do_fontconfig(comando):
    try:
        saida = subprocess.run(comando, check=False, capture_output=True, text=True, timeout=60).stdout
    except (OSError, subprocess.SubprocessError):
        return set()
    return {parte.strip().lower() for linha in saida.splitlines() for bloco in linha.split("|") for parte in bloco.split(",") if parte.strip()}


def nomes_da_pasta(pasta):
    try:
        from PIL import ImageFont
    except ImportError:
        return set()
    nomes = set()
    for arquivo in sorted(Path(pasta).glob("*.[to]tf")) if Path(pasta).is_dir() else []:
        try:
            familia, estilo = ImageFont.truetype(str(arquivo), 12).getname()
        except OSError:
            continue
        nomes |= {familia.lower(), f"{familia} {estilo}".lower()}
    return nomes


def fontes_instaladas(pasta=PASTA_DAS_FONTES):
    return nomes_do_fontconfig(["fc-list", "--format", FORMATO]) | nomes_da_pasta(pasta)


def fontes_do_padrao(pd, com_motion):
    nomes = [pd.legenda.fonte, pd.etiqueta.fonte]
    return nomes + [FONTE_DO_MOTION] if com_motion else nomes


def fontes_ausentes(pd, com_motion, instaladas=None):
    instaladas = fontes_instaladas() if instaladas is None else instaladas
    return [
        f"fonte {nome}: não está instalada (fc-list) nem em scripts/video/fontes-tipo; sem ela a letra do vídeo vira outra e o montar não troca por outra fonte"
        for nome in dict.fromkeys(fontes_do_padrao(pd, com_motion))
        if nome.lower() not in instaladas
    ]


def listas_do_aprovado(caminho):
    listas, problemas = aprovado.listas_do_arquivo(aprovado.ler_json(caminho))
    if problemas:
        raise ValueError(f"{caminho}: {problemas[0]}")
    return listas["animacoes"], listas["visuais"]


def achados_da_parte(P):
    achados = fontes_ausentes(P.pd, bool(P.cfg.get("motions")))
    caminho = P.cfg.get("aprovado")
    if caminho:
        achados += achados_dos_materiais(*listas_do_aprovado(str(P.rel(caminho))))
    return achados
