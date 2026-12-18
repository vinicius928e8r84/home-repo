from dataclasses import dataclass

MEMORIA_PADRAO = "2G"
MEMORIA_DO_OUVIDO = "4G"
DO_OUVIDO = ("fala", "regras", "estilo", "prosodia", "soltas", "aprovado", "material", "animacoes", "visuais")
LEVES = ("compressao", "som", "fala", "soltas")
PESADAS = ("fundo", "dono", "regras", "sincronia", "estilo", "revelacao")


@dataclass(frozen=True)
class Job:
    nome: str
    so: tuple
    fase: str
    mem: str = MEMORIA_PADRAO
    deps: tuple = ()


def mem_em_mb(texto):
    return int(texto[:-1]) * (1024 if texto[-1] == "G" else 1)


def planejar(querem):
    jobs = []
    if any(g in DO_OUVIDO for g in querem):
        jobs.append(Job("ouvido", tuple(g for g in querem if g in DO_OUVIDO), "ouvido", MEMORIA_DO_OUVIDO))
    if "fundo" in querem:
        jobs.append(Job("fundo", ("fundo",), "imagem"))
    if "regras" in querem or "estilo" in querem:
        jobs.append(Job("amostra", ("regras",) if "regras" in querem else ("estilo",), "amostra"))
    depende = {"regras": ("amostra",), "estilo": ("amostra",), "revelacao": ("fundo",) if "fundo" in querem else ()}
    for g in PESADAS[1:]:
        if g in querem:
            jobs.append(Job(g, (g,), "imagem", deps=depende.get(g, ())))
    leves = tuple(g for g in querem if g in LEVES)
    if leves:
        jobs.append(Job("leves", leves, "imagem"))
    return jobs


def ordenar(itens, ordem):
    posicao = {g: i for i, g in enumerate(ordem)}
    return sorted(itens, key=lambda i: posicao.get(i["grupo"], len(posicao)))


def fundir(jobs, itens_por_job, ordem):
    antes = [i for j in jobs if j.fase != "ouvido" for i in itens_por_job[j.nome]]
    depois = [i for j in jobs if j.fase == "ouvido" for i in itens_por_job[j.nome]]
    return ordenar(antes + depois, ordem)
