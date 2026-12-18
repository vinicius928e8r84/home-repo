from scripts.video import material
from scripts.video.montar import padrao

GRUPO = "material"
TRAVA = "material-presente"
NOME = "material presente: todo arquivo de materiais existe com o sha256 gravado, e toda fonte do padrão está instalada"


def conferir_material(c, lido):
    P = c.parte
    pd = P.pd if P is not None else padrao.carregar()
    com_motion = bool(P is not None and P.cfg.get("motions"))
    achados = material.fontes_ausentes(pd, com_motion) + material.achados_dos_materiais(lido.animacoes, lido.visuais)
    total = material.contar_materiais(lido.animacoes, lido.visuais)
    nomes = len(set(material.fontes_do_padrao(pd, com_motion)))
    c.rel.trava(GRUPO, NOME, achados, f"os {total} materiais de animacoes e visuais existem com o sha256 gravado, e as {nomes} fontes do padrão estão instaladas")
