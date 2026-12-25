from dataclasses import dataclass

from scripts.video.conferir import cortes, decodificacao

MEMORIA_PADRAO = "2G"
MEMORIA_DO_OUVIDO = "5G"
DO_OUVIDO = ("fala", "regras", "estilo", "prosodia", "soltas", "aprovado", "material", "animacoes", "visuais")
LEVES = ("compressao", "som", "fala", "soltas")
PESADAS = ("dono", "telas", "sincronia", "revelacao", "piscada")
TELAS = ("regras", "estilo")
EM_CINZA = ("fundo", "revelacao", "dono")


@dataclass(frozen=True)
class Job:
    nome: str
    so: tuple
    fase: str
    mem: str = MEMORIA_PADRAO
    deps: tuple = ()


def mem_em_mb(texto):
    return int(texto[:-1]) * (1024 if texto[-1] == "G" else 1)


def job_de_decodificacao(querem):
    em_cinza = tuple(g for g in EM_CINZA if g in querem)
    if len(em_cinza) > 1 and decodificacao.ligada():
        return [Job("decodificar", em_cinza[:1], "decodificar")]
    return []


def _deps_do_plano(com_plano, fase, grupos):
    return ("plano",) if com_plano and cortes.usa_plano(fase, grupos) else ()


def _jobs_pesados(querem, telas, com_plano):
    jobs = []
    for g in PESADAS:
        if g == "telas" and telas:
            deps = ("amostra",) + (("plano",) if com_plano else ())
            jobs.append(Job("telas", telas, "imagem", deps=deps))
        elif g in querem:
            dep_fundo = ("fundo",) if g == "revelacao" and "fundo" in querem else ()
            jobs.append(Job(g, (g,), "imagem", deps=dep_fundo + _deps_do_plano(com_plano, "imagem", (g,))))
    return jobs


def planejar(querem, com_plano=False):
    deps_plano = ("plano",) if com_plano else ()
    jobs = [Job("plano", (), "plano")] if com_plano else []
    ouvido = tuple(g for g in querem if g in DO_OUVIDO)
    if ouvido:
        jobs.append(Job("ouvido", ouvido, "ouvido", MEMORIA_DO_OUVIDO, deps=_deps_do_plano(com_plano, "ouvido", ouvido)))
    jobs += job_de_decodificacao(querem)
    if "fundo" in querem:
        jobs.append(Job("fundo", ("fundo",), "imagem", deps=deps_plano))
    telas = tuple(g for g in TELAS if g in querem)
    if telas:
        jobs.append(Job("amostra", telas[:1], "amostra"))
    if "estilo" in querem:
        jobs.append(Job("mapa_parado", ("estilo",), "mapa_parado", deps=deps_plano))
    jobs += _jobs_pesados(querem, telas, com_plano)
    leves = tuple(g for g in querem if g in LEVES)
    if leves:
        jobs.append(Job("leves", leves, "imagem", deps=_deps_do_plano(com_plano, "imagem", leves)))
    return jobs


def ordenar(itens, ordem):
    posicao = {g: i for i, g in enumerate(ordem)}
    return sorted(itens, key=lambda i: posicao.get(i["grupo"], len(posicao)))


def fundir(jobs, itens_por_job, ordem):
    antes = [i for j in jobs if j.fase != "ouvido" for i in itens_por_job[j.nome]]
    depois = [i for j in jobs if j.fase == "ouvido" for i in itens_por_job[j.nome]]
    return ordenar(antes + depois, ordem)
