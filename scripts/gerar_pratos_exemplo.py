"""
Gera 3 pratos 3D DE EXEMPLO (procedurais, estilizados) em escala real, em metros.
Servem só para testar o cardápio e o AR enquanto os pratos de verdade não são escaneados.

Uso:  python3 scripts/gerar_pratos_exemplo.py
Saída: modelos/risoto.glb, modelos/hamburguer.glb, modelos/petit-gateau.glb
"""
import math
from pathlib import Path

import numpy as np
import trimesh
from trimesh.visual.material import PBRMaterial

SAIDA = Path(__file__).resolve().parent.parent / "modelos"
rng = np.random.default_rng(7)


# ---------- utilidades ----------
def srgb_para_linear(c):
    c = c / 255.0
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def material(nome, rgb, rugosidade=0.7, metal=0.0):
    # glTF espera a cor base em espaço linear; as cores abaixo estão em sRGB (as do Photoshop/Figma).
    linear = [round(srgb_para_linear(c) * 255) for c in rgb]
    return PBRMaterial(
        name=nome,
        baseColorFactor=[*linear, 255],
        roughnessFactor=rugosidade,
        metallicFactor=metal,
    )


def pintar(mesh, mat):
    mesh.visual = trimesh.visual.TextureVisuals(material=mat)
    return mesh


def mover(mesh, x=0.0, y=0.0, z=0.0, rot_z=0.0, rot_x=0.0, rot_y=0.0):
    m = trimesh.transformations.euler_matrix(rot_x, rot_y, rot_z)
    m[:3, 3] = [x, y, z]
    mesh.apply_transform(m)
    return mesh


def ruido(mesh, amplitude, freq=40.0, seed=0):
    """Desloca vértices ao longo da normal para dar aspecto orgânico."""
    v = mesh.vertices
    fase = np.random.default_rng(seed).uniform(0, 2 * math.pi, 6)
    d = (
        np.sin(v[:, 0] * freq + fase[0]) * np.cos(v[:, 1] * freq * 1.3 + fase[1])
        + 0.6 * np.sin(v[:, 2] * freq * 2.1 + fase[2] + v[:, 0] * freq * 0.7)
        + 0.4 * np.sin((v[:, 0] + v[:, 1]) * freq * 3.3 + fase[3])
    ) / 2.0
    mesh.vertices = v + mesh.vertex_normals * (d[:, None] * amplitude)
    return mesh


def monte(raio_x, raio_y, altura, subdiv=4, achatar_base=True):
    """Esfera achatada apoiada em z=0 (bolo de arroz, sorvete, etc.)."""
    s = trimesh.creation.icosphere(subdivisions=subdiv, radius=1.0)
    v = s.vertices.copy()
    if achatar_base:
        v[:, 2] = np.where(v[:, 2] > 0, v[:, 2], v[:, 2] * 0.08)
    v[:, 0] *= raio_x
    v[:, 1] *= raio_y
    v[:, 2] *= altura
    s.vertices = v
    return s


def cilindro(raio, altura, secoes=48):
    c = trimesh.creation.cylinder(radius=raio, height=altura, sections=secoes)
    c.apply_translation([0, 0, altura / 2])  # base em z=0
    return c


def prato_ceramica(raio=0.135, altura_aba=0.022):
    """Perfil revolucionado de um prato raso (raio em metros)."""
    r = raio
    topo = [
        (0.0, 0.006), (r * 0.55, 0.006), (r * 0.70, 0.009),
        (r * 0.80, altura_aba * 0.75), (r * 0.995, altura_aba), (r, altura_aba - 0.002),
    ]
    baixo = [
        (r * 0.98, altura_aba - 0.005), (r * 0.78, altura_aba * 0.6),
        (r * 0.68, 0.005), (r * 0.62, 0.0), (r * 0.55, 0.0), (r * 0.53, 0.002), (0.0, 0.002),
    ]
    perfil = np.array(topo + baixo)[::-1]  # anti-horário -> normais para fora
    m = trimesh.creation.revolve(perfil, sections=160)
    m.fix_normals()
    return m


def exportar(nome, partes):
    cena = trimesh.Scene()
    para_y_up = trimesh.transformations.rotation_matrix(-math.pi / 2, [1, 0, 0])
    for i, (malha, mat) in enumerate(partes):
        malha = malha.copy()
        malha.apply_transform(para_y_up)  # glTF usa Y para cima
        malha = malha.smooth_shaded  # superfícies suaves, mas quinas (borda do prato, tábua) seguem vivas
        pintar(malha, mat)
        cena.add_geometry(malha, node_name=f"{nome}_{i}", geom_name=f"{nome}_{i}")
    SAIDA.mkdir(exist_ok=True)
    caminho = SAIDA / f"{nome}.glb"
    caminho.write_bytes(trimesh.exchange.gltf.export_glb(cena, include_normals=True))
    ext = cena.extents
    print(f"{caminho.name}: {ext[0]*100:.1f} x {ext[2]*100:.1f} cm, altura {ext[1]*100:.1f} cm"
          f"  ({caminho.stat().st_size/1024:.0f} KB)")


# ---------- materiais ----------
LOUCA = material("louca", (246, 244, 238), 0.18)
LOUCA_ESCURA = material("louca_escura", (38, 40, 44), 0.4)
MADEIRA = material("madeira", (150, 98, 55), 0.8)
ARROZ = material("arroz", (238, 214, 160), 0.55)
COGUMELO = material("cogumelo", (128, 88, 54), 0.6)
COGUMELO_CLARO = material("cogumelo_claro", (196, 160, 118), 0.6)
SALSA = material("salsa", (72, 128, 46), 0.7)
PARMESAO = material("parmesao", (247, 236, 196), 0.6)
PAO = material("pao", (196, 124, 52), 0.55)
PAO_BASE = material("pao_base", (226, 170, 98), 0.7)
CARNE = material("carne", (78, 44, 28), 0.65)
QUEIJO = material("queijo", (246, 180, 38), 0.35)
ALFACE = material("alface", (110, 170, 60), 0.5)
TOMATE = material("tomate", (206, 46, 34), 0.3)
GERGELIM = material("gergelim", (246, 232, 196), 0.6)
BATATA = material("batata", (234, 178, 72), 0.55)
CHOCOLATE = material("chocolate", (62, 34, 22), 0.4)
CALDA = material("calda", (48, 22, 14), 0.22)
SORVETE = material("sorvete", (250, 244, 226), 0.55)
FRUTA = material("fruta", (170, 20, 40), 0.25)
HORTELA = material("hortela", (60, 150, 70), 0.5)
ACUCAR = material("acucar", (255, 255, 255), 0.9)


# ---------- prato 1: risoto de cogumelos (prato de 27 cm) ----------
def risoto():
    partes = [(prato_ceramica(0.135), LOUCA)]
    arroz = ruido(monte(0.085, 0.08, 0.032, subdiv=5), 0.0025, freq=90, seed=1)
    partes.append((mover(arroz, z=0.005), ARROZ))
    for i in range(14):  # fatias de cogumelo
        ang, dist = rng.uniform(0, 2 * math.pi), rng.uniform(0, 0.06)
        x, y = dist * math.cos(ang), dist * math.sin(ang)
        z = 0.005 + 0.032 * math.sqrt(max(0.0, 1 - (dist / 0.085) ** 2)) - 0.002
        chapeu = monte(0.014, 0.010, 0.006, subdiv=3)
        mat = COGUMELO if i % 3 else COGUMELO_CLARO
        partes.append((mover(chapeu, x, y, z, rot_z=ang, rot_x=rng.uniform(-0.4, 0.4)), mat))
    for _ in range(26):  # salsinha
        ang, dist = rng.uniform(0, 2 * math.pi), rng.uniform(0, 0.07)
        x, y = dist * math.cos(ang), dist * math.sin(ang)
        z = 0.005 + 0.032 * math.sqrt(max(0.0, 1 - (dist / 0.085) ** 2)) + 0.001
        folha = monte(0.003, 0.0018, 0.0008, subdiv=2, achatar_base=False)
        partes.append((mover(folha, x, y, z, rot_z=rng.uniform(0, math.pi)), SALSA))
    for _ in range(6):  # lascas de parmesão
        ang, dist = rng.uniform(0, 2 * math.pi), rng.uniform(0, 0.04)
        x, y = dist * math.cos(ang), dist * math.sin(ang)
        z = 0.005 + 0.032 * math.sqrt(max(0.0, 1 - (dist / 0.085) ** 2)) + 0.002
        lasca = trimesh.creation.box([0.022, 0.012, 0.0012])
        partes.append((mover(lasca, x, y, z, rot_z=rng.uniform(0, math.pi), rot_x=0.5), PARMESAO))
    exportar("risoto", partes)


# ---------- prato 2: hambúrguer artesanal com fritas (tábua de 34 x 22 cm) ----------
def hamburguer():
    tabua = trimesh.creation.box([0.34, 0.22, 0.02])
    partes = [(mover(tabua, z=0.01), MADEIRA)]
    bx, base = -0.045, 0.02
    z = base
    pao_baixo = ruido(cilindro(0.056, 0.022), 0.001, 70, 2)
    partes.append((mover(pao_baixo, bx, 0, z), PAO_BASE)); z += 0.022
    carne = ruido(cilindro(0.059, 0.019), 0.0018, 110, 3)
    partes.append((mover(carne, bx, 0, z), CARNE)); z += 0.019
    queijo = trimesh.creation.box([0.10, 0.10, 0.004])
    partes.append((mover(queijo, bx, 0, z + 0.002, rot_z=math.pi / 4), QUEIJO)); z += 0.004
    tomate = cilindro(0.045, 0.007)
    partes.append((mover(tomate, bx, 0, z), TOMATE)); z += 0.007
    alface = ruido(cilindro(0.063, 0.004, 64), 0.003, 60, 4)
    partes.append((mover(alface, bx, 0, z), ALFACE)); z += 0.004
    tampa = ruido(monte(0.058, 0.058, 0.038, subdiv=5), 0.0008, 50, 5)
    partes.append((mover(tampa, bx, 0, z), PAO))
    for _ in range(40):  # gergelim
        ang, dist = rng.uniform(0, 2 * math.pi), rng.uniform(0, 0.045)
        x, y = bx + dist * math.cos(ang), dist * math.sin(ang)
        zz = z + 0.038 * math.sqrt(max(0.0, 1 - (dist / 0.058) ** 2))
        sem = monte(0.0018, 0.0011, 0.0007, subdiv=1, achatar_base=False)
        partes.append((mover(sem, x, y, zz, rot_z=rng.uniform(0, math.pi)), GERGELIM))
    for i in range(16):  # batatas fritas
        f = trimesh.creation.box([0.075, 0.009, 0.009])
        x, y = 0.105 + rng.uniform(-0.03, 0.03), rng.uniform(-0.06, 0.06)
        partes.append((mover(f, x, y, base + 0.0045 + (i % 3) * 0.008,
                             rot_z=rng.uniform(-0.9, 0.9), rot_x=rng.uniform(-0.2, 0.2)), BATATA))
    exportar("hamburguer", partes)


# ---------- prato 3: petit gâteau com sorvete (prato escuro de 22 cm) ----------
def petit_gateau():
    partes = [(prato_ceramica(0.11, 0.016), LOUCA_ESCURA)]
    calda = monte(0.06, 0.052, 0.0025, subdiv=4)  # poça de calda logo acima da louça
    partes.append((mover(calda, -0.01, 0, 0.0064), CALDA))
    bolo = ruido(cilindro(0.034, 0.045, 64), 0.0006, 80, 7)
    partes.append((mover(bolo, -0.025, 0, 0.008), CHOCOLATE))
    topo_bolo = monte(0.034, 0.034, 0.006, subdiv=4)
    partes.append((mover(topo_bolo, -0.025, 0, 0.053), CHOCOLATE))
    for _ in range(30):  # açúcar de confeiteiro
        ang, dist = rng.uniform(0, 2 * math.pi), rng.uniform(0, 0.028)
        p = monte(0.0015, 0.0015, 0.0006, subdiv=1, achatar_base=False)
        partes.append((mover(p, -0.025 + dist * math.cos(ang), dist * math.sin(ang), 0.059), ACUCAR))
    sorvete = ruido(monte(0.027, 0.027, 0.032, subdiv=5), 0.0015, 120, 8)
    partes.append((mover(sorvete, 0.045, 0.02, 0.008), SORVETE))
    for x, y in [(0.04, -0.035), (0.055, -0.028), (0.03, -0.045), (0.065, 0.055)]:
        fruta = trimesh.creation.icosphere(subdivisions=3, radius=0.0065)
        partes.append((mover(fruta, x, y, 0.0125), FRUTA))
    for i in range(3):  # hortelã
        folha = monte(0.010, 0.005, 0.0012, subdiv=3, achatar_base=False)
        partes.append((mover(folha, 0.05 + i * 0.006, 0.038, 0.041 - i * 0.002, rot_z=i * 1.9), HORTELA))
    exportar("petit-gateau", partes)


if __name__ == "__main__":
    risoto()
    hamburguer()
    petit_gateau()
