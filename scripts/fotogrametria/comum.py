"""Partes comuns: configuração do prato, câmeras da fotogrametria e o sistema de coordenadas do prato.

Todos os passos recebem:  <config.json> <pasta de trabalho>
A pasta de trabalho guarda o que NÃO vai para o repositório (fotos originais, banco do COLMAP,
texturas intermediárias):
    <trabalho>/fotos/<nome>.jpg      fotos tiradas em volta do prato
    <trabalho>/sfm/                  saída do passo 1 (câmeras + plano da mesa)
    <trabalho>/saida/                texturas, deslocamentos e o .glb sem otimizar
Unidades internas: "unidades" da reconstrução; cfg['cm_por_unidade'] converte para cm.
"""
import json
import os
import sys

import cv2
import numpy as np

if len(sys.argv) < 3:
    sys.exit(f'uso: python3 {os.path.basename(sys.argv[0])} scripts/pratos/<prato>.json <pasta de trabalho>')
CFG_PATH = sys.argv[1]
CFG = json.load(open(CFG_PATH))
TRAB = os.path.abspath(sys.argv[2])
SFM = os.path.join(TRAB, 'sfm')
SAIDA = os.path.join(TRAB, 'saida')
os.makedirs(SAIDA, exist_ok=True)


def foto(nome):
    return os.path.join(TRAB, 'fotos', nome + '.jpg')


def salvar_cfg():
    json.dump(CFG, open(CFG_PATH, 'w'), indent=1, ensure_ascii=False)


def carregar_cameras():
    """Câmeras do passo 1 + plano da mesa (o, e1, e2, n) e o quadro do prato (bandeja)."""
    import pycolmap
    global REC, CAM, IMG, f, cx, cy, k, o, e1, e2, n
    REC = pycolmap.Reconstruction(os.path.join(SFM, 'out', '0'))
    CAM = list(REC.cameras.values())[0]
    f, cx, cy, k = CAM.params                      # SIMPLE_RADIAL
    IMG = {im.name[:-4]: im for im in REC.images.values()}
    B = np.load(os.path.join(SFM, 'base.npz'))
    o, e1, e2, n = B['o'], B['e1'], B['e2'], B['n']


# --- sistema do prato: origem no centro da bandeja, x ao longo dela, z para cima ---
Q = CFG.get('quadro', {'centro': [0, 0], 'eixo_x': [1, 0]})
TC = np.array(Q['centro'], float)
TX = np.array(Q['eixo_x'], float); TX /= np.linalg.norm(TX)
TY = np.array([-TX[1], TX[0]])
CM = CFG.get('cm_por_unidade', 1.0)


def mundo(X):
    X = np.asarray(X, float)
    return o + X[..., 0:1] * e1 + X[..., 1:2] * e2 + X[..., 2:3] * n


def plano_de_modelo(M):
    M = np.asarray(M, float)
    xy = TC + M[..., 0:1] * TX + M[..., 1:2] * TY
    return np.concatenate([xy, M[..., 2:3]], -1)


def modelo_de_plano(P):
    P = np.asarray(P, float); d = P[..., :2] - TC
    return np.stack([d @ TX, d @ TY, P[..., 2]], -1)


def pose(nome):
    w2c = IMG[nome].cam_from_world()
    return w2c.rotation.matrix(), np.asarray(w2c.translation)


def projetar_plano(nome, X):
    """coordenadas do plano (x, y, altura) -> pixel (u, v), profundidade"""
    R, t = pose(nome)
    Pc = mundo(X) @ R.T + t
    z = Pc[..., 2]; x = Pc[..., 0] / z; y = Pc[..., 1] / z
    d = 1 + k * (x * x + y * y)
    return np.stack([f * x * d + cx, f * y * d + cy], -1), z


def proj_m(nome, M):
    """coordenadas do prato -> pixel, profundidade"""
    return projetar_plano(nome, plano_de_modelo(M))


def cam_m(nome):
    R, t = pose(nome); c = -R.T @ t
    return modelo_de_plano(np.array([(c - o) @ e1, (c - o) @ e2, (c - o) @ n]))
