"""Passo 5: monta o .glb (metros, Y para cima) com as texturas do passo 4.
Depois otimize:  scripts/otimizar-modelo.sh <trabalho>/saida/prato.glb modelos/<id>.glb
"""
import io
import os
import numpy as np
import trimesh
from trimesh.visual.material import PBRMaterial
from PIL import Image

import modelo as M
from comum import CFG, SAIDA, CM

S = CM / 100.0


def jpeg(caminho, q=88):
    b = io.BytesIO(); Image.open(caminho).convert('RGB').save(b, 'JPEG', quality=q); b.seek(0)
    return Image.open(b)            # mantém o formato JPEG dentro do .glb


def material(nome, img=None, rgb=None, rug=0.8):
    if img is not None:
        return PBRMaterial(name=nome, baseColorTexture=img, roughnessFactor=rug, metallicFactor=0.0)
    return PBRMaterial(name=nome, baseColorFactor=[(c / 255) ** 2.2 for c in rgb] + [1.0], roughnessFactor=rug, metallicFactor=0.0)


# hambúrguer
NT, NS = 256, 260
T, SQ = np.meshgrid(np.linspace(0, 2 * np.pi, NT + 1), np.linspace(0, M.L, NS))
P, _ = M.ponto_burger(T, SQ)
a = np.arange(NS - 1)[:, None] * (NT + 1) + np.arange(NT)[None, :]
F = np.concatenate([np.stack([a, a + 1, a + NT + 2], -1).reshape(-1, 3), np.stack([a, a + NT + 2, a + NT + 1], -1).reshape(-1, 3)])
UV = np.stack([T.ravel() / (2 * np.pi), 1 - SQ.ravel() / M.L], -1)
burger = trimesh.Trimesh(P.reshape(-1, 3) * S, F, process=False,
                         visual=trimesh.visual.TextureVisuals(uv=UV, material=material('hamburguer', jpeg(os.path.join(SAIDA, 'tex_hamburguer.jpg')), rug=0.6)))
# chão (relevo da bandeja e das batatas), em grade de 4 amostras
st = 4
X, Y, Hs, Mk = M.GXX[::st, ::st], M.GYY[::st, ::st], M.H[::st, ::st], M.m_chao[::st, ::st]
idx = -np.ones(X.shape, int); idx[Mk] = np.arange(Mk.sum())
V = np.stack([X[Mk], Y[Mk], Hs[Mk]], -1)
UVg = np.stack([(X[Mk] - M.GX0) / (M.GX1 - M.GX0), (Y[Mk] - M.GY0) / (M.GY1 - M.GY0)], -1)
q00, q01, q10, q11 = idx[:-1, :-1], idx[:-1, 1:], idx[1:, :-1], idx[1:, 1:]
ok = (q00 >= 0) & (q01 >= 0) & (q10 >= 0) & (q11 >= 0)
Fg = np.concatenate([np.stack([q00[ok], q10[ok], q11[ok]], -1), np.stack([q00[ok], q11[ok], q01[ok]], -1)])
chao = trimesh.Trimesh(V * S, Fg, process=False,
                       visual=trimesh.visual.TextureVisuals(uv=UVg, material=material('bandeja', jpeg(os.path.join(SAIDA, 'tex_chao.jpg')), rug=0.7)))
# borda da bandeja: contorno arredondado extrudado para baixo
x0, x1, y0, y1, rc = M.G['bandeja']; esp = CFG.get('espessura_bandeja', 0.12)
pts = []
for (qx, qy, a0) in [(x1 - rc, y1 - rc, 0), (x0 + rc, y1 - rc, 90), (x0 + rc, y0 + rc, 180), (x1 - rc, y0 + rc, 270)]:
    for ang in np.radians(np.linspace(a0, a0 + 90, 12)):
        pts.append((qx + rc * np.cos(ang), qy + rc * np.sin(ang)))
pts = np.array(pts); n = len(pts); meio = np.array([(x0 + x1) / 2, (y0 + y1) / 2])
Vw = np.concatenate([np.c_[pts, np.zeros(n)], np.c_[pts * 0.985 + meio * 0.015, np.full(n, -esp)], [[*meio, -esp]]])
Fw = []
for i in range(n):
    j = (i + 1) % n; Fw += [[i, n + i, n + j], [i, n + j, j], [2 * n, n + j, n + i]]
borda = trimesh.Trimesh(Vw * S, np.array(Fw), process=False)
borda.visual = trimesh.visual.TextureVisuals(material=material('borda', rgb=CFG.get('cor_bandeja', [38, 38, 41]), rug=0.5))

cena = trimesh.Scene()
gira = trimesh.transformations.rotation_matrix(-np.pi / 2, [1, 0, 0])     # z para cima -> y para cima (glTF)
for nome, mm in [('hamburguer', burger), ('bandeja', chao), ('borda', borda)]:
    mm.apply_transform(gira); cena.add_geometry(mm, node_name=nome)
arq = os.path.join(SAIDA, 'prato.glb')
open(arq, 'wb').write(trimesh.exchange.gltf.export_glb(cena, include_normals=True))
ext = cena.bounds[1] - cena.bounds[0]
print(f'{arq}: {os.path.getsize(arq) / 1e6:.1f} MB, {ext[0] * 100:.1f} x {ext[2] * 100:.1f} cm, {ext[1] * 100:.1f} cm de altura')
