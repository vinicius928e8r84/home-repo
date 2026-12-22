from scripts.video import material
from scripts.video.montar import padrao

GRUPO = "material"
TRAVA = "material-presente"
AUSENTE = ": o arquivo não existe na máquina"
NOME = "material presente: todo arquivo de materiais existe com o sha256 gravado, e toda fonte do padrão está instalada"


def conferir_material(c, lido):
    P = c.parte
    pd = P.pd if P is not None else padrao.carregar()
    com_motion = bool(P is not None and P.cfg.get("motions"))
    dos_materiais = material.achados_dos_materiais(lido.animacoes, lido.visuais)
    so_no_pc = [a for a in dos_materiais if AUSENTE in a]
    travas = material.fontes_ausentes(pd, com_motion) + [a for a in dos_materiais if AUSENTE not in a]
    total = material.contar_materiais(lido.animacoes, lido.visuais)
    nomes = len(set(material.fontes_do_padrao(pd, com_motion)))
    ok = f"os {total} materiais de animacoes e visuais existem com o sha256 gravado, e as {nomes} fontes do padrão estão instaladas"
    if travas:
        c.rel.trava(GRUPO, NOME, travas + so_no_pc, ok)
    else:
        c.rel.aviso(GRUPO, NOME, [f"{a}; só no PC do dono?" for a in so_no_pc], ok)
