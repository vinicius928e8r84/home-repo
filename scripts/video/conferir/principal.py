import json
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from scripts.video import aprovado, medir, regras
from scripts.video.conferir import janelas, medicao, memoria, cache, cinza, morfologia, aceleracao, altura, animacao_aprovada, bordas, compressao, corte_seco, cortes, cursor, etiqueta, fala, musica, fantasma, fim_de_take, fundo, imagem, legenda_no_take, mapa_e_motion, mapa_parado, material_presente, nada_some, ouvidos, ouvir, palavra_chave, passada_parte, pausa, piscada, recorte, sincronia, solta_parte, som, take_limpo, telas, ultima_palavra, uma_fonte, varredura, varredura_pedacos, visual_da_mencao
from scripts.video.conferir.base import EXPERIMENTAL, FALHA, LIMITES, OK, ROTULOS, SEM, ErroDeConferencia, sondar
from scripts.video.conferir import paralelo_plano
from scripts.video.conferir.contexto import Conferencia
from scripts.video.montar.frases import frases_do_roteiro

SO_AVISO = (fim_de_take.TRAVA,)
GRUPOS = ("compressao", "som", "regras", "sincronia", "estilo", "fala", "prosodia", "soltas", "fundo", "revelacao", "dono", "aprovado", "material", "animacoes", "visuais", "piscada")


@dataclass
class Opcoes:
    parte: Optional[str] = None
    raiz: str = "."
    comando_montar: Optional[str] = None
    prosodia: tuple = ()
    so: tuple = ()
    ouvido: Optional[str] = None
    legendas: Optional[str] = None
    trechos_saida: Optional[str] = None
    threads: int = 2
    aprovado: Optional[str] = None
    soltas: Optional[str] = None
    cache: Optional[str] = ""
    fase: str = ""
    pedacos: int = 1
    experimentais: bool = False
    antes: Optional[str] = None
    antes_saida: Optional[str] = None
    janelas: Optional[str] = None
    sem_mapa_parado: bool = False


def na_rodada_das_experimentais(c):
    return getattr(getattr(c, "op", None), "experimentais", False)


def checar(c, fn, *args, trava=None):
    if (trava is not None and (trava in SO_AVISO or regras.experimental(trava))) == na_rodada_das_experimentais(c):
        return medicao.checar(c, fn, *args)
    return None


def mapa_do_roteiro(P):
    return tuple({"frase": f} for _, _, f in frases_do_roteiro(P))


def conferir_originais(c):
    achados = []
    for fonte in c.parte.fontes.values():
        try:
            v = next(s for s in sondar(fonte.video)["streams"] if s.get("codec_type") == "video")
        except (ErroDeConferencia, StopIteration):
            achados.append(f"o original {fonte.video} não abre")
            continue
        if (v.get("width"), v.get("height")) != (1920, 1080) or "leve" in fonte.video.parts:
            achados.append(f"{fonte.video.name} é {v.get('width')}x{v.get('height')}: só o original em 1080p entra, nunca a cópia leve")
    c.rel.trava("regras", "só os originais em 1080p entram", achados, f"{len(c.parte.fontes)} originais usados, todos 1920x1080")


def etapa_do_arquivo(c):
    if c.quer("compressao"):
        checar(c, compressao.conferir_compressao, c)
    if c.quer("som"):
        checar(c, som.conferir_volume, c)
    if c.quer(piscada.GRUPO):
        checar(c, piscada.conferir_piscada, c)


def sem_lista_de_cortes(c):
    for g in ("som", "regras", "sincronia", "fala"):
        if c.quer(g):
            c.rel.sem_medida(g, "conferências que dependem da lista de cortes", "passe --parte e --raiz")


def etapa_do_som_e_da_fala_no_corte(c):
    if c.quer("som"):
        checar(c, som.conferir_salto, c)
        checar(c, som.conferir_emendas, c)
        checar(c, corte_seco.conferir_corte_seco, c)
    if c.quer("regras"):
        checar(c, memoria.guardar(bordas.conferir_bordas), c)
        checar(c, memoria.guardar(ultima_palavra.conferir_ultima_palavra), c)
        checar(c, conferir_originais, c)
    if c.quer("sincronia"):
        checar(c, memoria.guardar(sincronia.conferir_sincronia), c)
    if c.quer("fala"):
        checar(c, altura.conferir_altura, c)
        checar(c, aceleracao.conferir_aceleracao, c)


def pasta_do_cache(c):
    return getattr(getattr(c, "op", None), "cache", "")


def pedacos_do(c):
    return getattr(getattr(c, "op", None), "pedacos", 1)


def amostra_da_imagem(c):
    provas = imagem.provas_da_parte(c.parte)
    assinatura = cache.assinatura_do_codigo(imagem)
    return cache.lembrar_amostra(pasta_do_cache(c), cache.identidade_do_video(c.video), ("imagem", provas, assinatura), lambda: imagem.amostrar(c.video, provas, 6))


def decodificar_em_cinza(c):
    for _ in cinza.quadros_do(c, LIMITES["quadros"]["taxa"]):
        pass


def _estilo_da_parte(c):
    if not getattr(getattr(c, "op", None), "sem_mapa_parado", False):
        checar(c, mapa_parado.conferir_mapa_parado, c)
    checar(c, uma_fonte.conferir_uma_fonte, c)


def etapa_do_corte(c):
    if c.parte is None:
        sem_lista_de_cortes(c)
    else:
        etapa_do_som_e_da_fala_no_corte(c)
    checar(c, solta_parte.etapa_do_corte, c, trava=solta_parte.TRAVA)
    if c.quer("dono"):
        checar(c, janelas.reusar(recorte.conferir_recorte), c, trava=recorte.TRAVA)
        checar(c, janelas.reusar(fim_de_take.conferir_fim_de_take), c, trava=fim_de_take.TRAVA)
    if not (c.quer("regras") or c.quer("estilo")):
        return
    im = c.lembrar("imagem", lambda: medicao.etapa(c, "amostra da imagem", lambda: amostra_da_imagem(c)))
    if c.parte is not None:
        checar(c, telas.conferir_telas, c, im)
        checar(c, telas.conferir_revelacao, c)
        checar(c, mapa_e_motion.conferir_mapa_e_motion, c, im)
        if c.quer("estilo"):
            _estilo_da_parte(c)
        if c.quer("regras"):
            checar(c, memoria.guardar(passada_parte.conferir_passadas), c, im, trava=passada_parte.TRAVA)
    checar(c, telas.conferir_estilo_de_imagem, c, im)
    if c.quer("estilo"):
        checar(c, etiqueta.conferir_etiqueta, c)
        checar(c, musica.conferir_musica, c)


def etapa_do_mapa(c):
    if na_rodada_das_experimentais(c) or not (c.quer("fundo") or c.quer("revelacao")):
        return
    janelas = varredura.janelas_de_mapa(c.parte) if c.parte is not None else None
    assinatura = cache.assinatura_do_codigo(varredura, varredura_pedacos, fundo, fantasma, cursor, morfologia, cinza)
    v = c.lembrar("varredura", lambda: medicao.etapa(c, "varredura do mapa", lambda: cache.lembrar_json(pasta_do_cache(c), cache.identidade_do_video(c.video), ("varredura", janelas, assinatura), lambda: varredura.varrer(c.video, janelas, pedacos_do(c), pasta_do_cache(c)))))
    if c.quer("fundo"):
        checar(c, fundo.conferir_fundo, c, v)
    if c.quer("revelacao"):
        checar(c, fantasma.conferir_fantasma, c, v)
        checar(c, cursor.conferir_cursor, c, v)


def destaque_das_fortes(c, ouvido_e_blocos, mapa, tem_mapa):
    nome = "5 palavra forte do mapa em destaque"
    if not tem_mapa:
        c.rel.sem_medida("estilo", nome, "sem o mapa de prosódia congelado (--prosodia) não sei qual é a palavra forte de cada frase")
        return
    c.rel.trava("estilo", nome, fala.destaque_do_mapa(c, *ouvido_e_blocos, mapa), "toda palavra forte do mapa tem a cor de destaque")


def _registrar_transcricao(c, ouvido):
    if isinstance(ouvido, dict) and ouvido.get("motor"):
        c.rel.transcricao = ouvido["motor"]


def etapa_da_fala(c, op):
    P = c.parte
    mapa = tuple(op.prosodia) or (mapa_do_roteiro(P) if P else ())
    texto = "\n".join(e["frase"] for e in mapa)
    ouvido = medicao.etapa(c, "transcrição do vídeo", lambda: ouvir.ouvido_guardado(c.video, mapa, op, c.parte))
    _registrar_transcricao(c, ouvido)
    medidas = ouvir.medidas_do_ouvido(ouvido, mapa, texto)
    if P is not None and c.quer("regras"):
        checar(c, fala.conferir_frases, c, ouvido)
        checar(c, fala.conferir_denso, c, ouvido)
    if c.quer("fala"):
        checar(c, altura.conferir_velocidade, c, medidas.get("ppm"))
    checar(c, solta_parte.etapa_do_video, c, ouvido, trava=solta_parte.TRAVA)
    checar(c, take_limpo.etapa_do_video, c, ouvido, trava=take_limpo.TRAVA)
    if P is not None and c.quer("estilo"):
        checar(c, legenda_no_take.conferir_legenda_no_take, c)
        ass = Path(op.legendas) if op.legendas else P.trab / "legendas.ass"
        if ass.is_file():
            blocos = checar(c, fala.conferir_legenda, c, ass)
            checar(c, fala.legenda_do_plano, c, blocos)
            checar(c, destaque_das_fortes, c, (ouvido, blocos), mapa, bool(op.prosodia))
            checar(c, palavra_chave.conferir_palavra_chave, c, ass)
        else:
            c.rel.sem_medida("estilo", "legenda: blocos, texto e destaque", f"não achei {ass}; rode montar legendas ou passe --legendas")
    if c.quer("estilo"):
        checar(c, pausa.conferir_pausa, c, ouvido)
    if c.quer("prosodia"):
        trechos = checar(c, ouvidos.conferir_prosodia, c, ouvido, medidas, mapa)
        if op.trechos_saida:
            ouvidos.cortar(c.video, trechos, op.trechos_saida)
    return ouvido


def sem_aprovado(c):
    for grupo, nome in (("aprovado", "nada some: as falas aprovadas estão no vídeo"), ("material", material_presente.NOME), ("animacoes", animacao_aprovada.NOME), ("visuais", visual_da_mencao.NOME)):
        if c.quer(grupo):
            c.rel.sem_medida(grupo, nome, "passe --aprovado roteiro/aprovado.json")


def etapa_do_aprovado(c, op, ouvido):
    if not op.aprovado:
        return sem_aprovado(c)
    try:
        lido = aprovado.ler(op.aprovado)
    except ValueError as erro:
        raise ErroDeConferencia(str(erro)) from erro
    if c.quer("material"):
        checar(c, material_presente.conferir_material, c, lido)
    if not any(c.quer(g) for g in ("aprovado", "animacoes", "visuais")):
        return
    ouvido = ouvido or ouvir.ouvido(c.video, (), op.threads, op.ouvido)
    if c.quer("aprovado"):
        checar(c, nada_some.conferir_leitor, c, lido)
        checar(c, nada_some.conferir_listas, c, ouvido, lido, trava=nada_some.TRAVA)
    if c.quer("animacoes"):
        checar(c, animacao_aprovada.conferir_animacoes, c, ouvido, lido, trava=animacao_aprovada.TRAVA)
    if c.quer("visuais"):
        checar(c, visual_da_mencao.conferir_visuais, c, ouvido, lido, trava=visual_da_mencao.TRAVA)


def _rodar_fase_unica(c, fase):
    if fase == "amostra":
        c.lembrar("imagem", lambda: medicao.etapa(c, "amostra da imagem", lambda: amostra_da_imagem(c)))
        return True
    if fase == "plano":
        if c.parte is not None:
            medicao.etapa(c, "plano de cortes", lambda: cortes.plano_da_parte(c.parte))
        return True
    if fase == "mapa_parado":
        if c.parte is not None:
            checar(c, mapa_parado.conferir_mapa_parado, c)
        return True
    if fase == "decodificar":
        medicao.etapa(c, "decodificação em cinza", lambda: decodificar_em_cinza(c))
        return True
    return False


def conferir(video, op):
    c = Conferencia(video, op)
    fase = getattr(op, "fase", "")
    if _rodar_fase_unica(c, fase):
        return c.rel
    if fase != "ouvido":
        etapa_do_arquivo(c)
        etapa_do_corte(c)
        etapa_do_mapa(c)
    if fase == "imagem":
        return c.rel
    ouvido = None
    if c.quer("regras") or c.quer("fala") or c.quer("estilo") or c.quer("prosodia") or (c.parte is not None and c.quer("soltas")):
        ouvido = etapa_da_fala(c, op)
    if any(c.quer(g) for g in ("aprovado", "material", "animacoes", "visuais")):
        etapa_do_aprovado(c, op, ouvido)
    return c.rel


def experimentais(cont):
    return f" {cont[EXPERIMENTAL]} de travas experimentais reprovariam e não mudam o código de saída." if cont[EXPERIMENTAL] else ""


def texto_do_relatorio(rel, video):
    cont = rel.contagem()
    linhas = [f"# Conferência de {Path(video).name}", "", f"{cont[OK]} passaram, {cont[FALHA]} reprovaram, {cont['aviso']} avisos, {cont[SEM]} não medidos.{experimentais(cont)}", ""]
    if getattr(rel, "transcricao", None):
        linhas.insert(3, f"Transcrição: {rel.transcricao}.")
    for grupo in GRUPOS:
        itens = [i for i in rel.itens if i["grupo"] == grupo]
        if itens:
            linhas += [f"## {grupo}", ""]
        for i in itens:
            linhas.append(f"- **{ROTULOS[i['estado']]}** — {i['nome']}: {i['texto']}")
            linhas += [f"    - {d}" for d in i["detalhes"]]
    return "\n".join(linhas)


def gravar(rel, video, destino):
    os.makedirs(os.path.dirname(os.path.abspath(destino)), exist_ok=True)
    dados = {"video": str(video), "sha": cache.resumo_dos_bytes(video), "contagem": rel.contagem(), "itens": paralelo_plano.ordenar(rel.itens, GRUPOS)}
    if getattr(rel, "transcricao", None):
        dados["transcricao"] = rel.transcricao
    with open(destino, "w", encoding="utf-8") as arquivo:
        json.dump(dados, arquivo, ensure_ascii=False, indent=1, default=medir.nativo)
        arquivo.write("\n")


__all__ = ["Opcoes", "conferir", "texto_do_relatorio", "gravar", "cortes"]
