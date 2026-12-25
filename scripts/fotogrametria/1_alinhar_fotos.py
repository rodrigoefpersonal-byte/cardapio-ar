"""Passo 1: acha a posição de cada câmera (fotogrametria com COLMAP) e o plano da mesa.

Cada foto tem, em cfg['fotos'], um polígono em volta da bandeja: só ali procuramos pontos,
porque o fundo (mesa, pessoas, outras bandejas) muda de foto para foto quando a bandeja é girada.
Saída: <trabalho>/sfm/out/0 (câmeras), <trabalho>/sfm/base.npz (plano da mesa) e
<trabalho>/saida/orto_previa.jpg: a mesa vista de cima, com grade, para medir a bandeja e
preencher cfg['quadro'] (centro e direção da bandeja) e cfg['chao']['bandeja'].
Requer: pip install pycolmap
"""
import os
import shutil

import numpy as np
import cv2
import pycolmap

from comum import CFG, SFM, SAIDA, foto

os.makedirs(os.path.join(SFM, 'imgs'), exist_ok=True); os.makedirs(os.path.join(SFM, 'masks'), exist_ok=True)
for nome, pol in CFG['fotos'].items():
    shutil.copy(foto(nome), os.path.join(SFM, 'imgs', nome + '.jpg'))
    im = cv2.imread(foto(nome)); m = np.zeros(im.shape[:2], np.uint8)
    cv2.fillPoly(m, [np.array(pol, np.int32)], 255)
    cv2.imwrite(os.path.join(SFM, 'masks', nome + '.jpg.png'), m)

db = os.path.join(SFM, 'db.db')
if os.path.exists(db):
    os.remove(db)
ro = pycolmap.ImageReaderOptions(); ro.mask_path = os.path.join(SFM, 'masks'); ro.camera_model = 'SIMPLE_RADIAL'
eo = pycolmap.FeatureExtractionOptions(); eo.num_threads = 4
eo.sift.max_num_features = 16000; eo.sift.estimate_affine_shape = True; eo.sift.domain_size_pooling = True
eo.sift.peak_threshold = 0.004
pycolmap.extract_features(db, os.path.join(SFM, 'imgs'), camera_mode=pycolmap.CameraMode.SINGLE,
                          reader_options=ro, extraction_options=eo)
mo = pycolmap.FeatureMatchingOptions(); mo.guided_matching = True
try:
    mo.sift.max_ratio = 0.85
except AttributeError:
    pass
pycolmap.match_exhaustive(db, matching_options=mo)
op = pycolmap.IncrementalPipelineOptions(); op.min_num_matches = 12; op.ba_refine_principal_point = False
m = op.mapper
m.init_min_num_inliers = 25; m.abs_pose_min_num_inliers = 12; m.abs_pose_min_inlier_ratio = 0.1
m.init_max_error = 6; m.abs_pose_max_error = 16; m.init_min_tri_angle = 4
out = os.path.join(SFM, 'out'); shutil.rmtree(out, ignore_errors=True); os.makedirs(out)
recs = pycolmap.incremental_mapping(db, os.path.join(SFM, 'imgs'), out, options=op)
rec = max(recs.values(), key=lambda r: r.num_reg_images())
print(rec.summary())
if rec.num_reg_images() < len(CFG['fotos']):
    print('ATENÇÃO: nem todas as fotos foram alinhadas; ajuste os polígonos ou tire mais fotos com sobreposição.')
if len(recs) > 1 or list(recs.keys())[0] != 0:
    rec.write(os.path.join(out, '0'))

# plano da mesa: RANSAC nos pontos 3D (a bandeja é a maior superfície plana)
P = np.array([p.xyz for p in rec.points3D.values()])
rng = np.random.default_rng(0); melhor = None
thr = np.median(np.abs(P - P.mean(0))) * 0.03
for _ in range(3000):
    a = P[rng.choice(len(P), 3, replace=False)]; nrm = np.cross(a[1] - a[0], a[2] - a[0])
    if np.linalg.norm(nrm) < 1e-9:
        continue
    nrm /= np.linalg.norm(nrm); d = -nrm @ a[0]
    inl = (np.abs(P @ nrm + d) < thr).sum()
    if melhor is None or inl > melhor[0]:
        melhor = (inl, nrm, d)
_, nrm, d = melhor
centros = np.array([-im.cam_from_world().rotation.matrix().T @ im.cam_from_world().translation for im in rec.images.values()])
if (centros @ nrm + d).mean() < 0:
    nrm, d = -nrm, -d
baixo = np.abs(P @ nrm + d) < 0.1
Qp = P[baixo] - P[baixo].mean(0); Qp -= np.outer(Qp @ nrm, nrm)
e1 = np.linalg.svd(Qp, full_matrices=False)[2][0]; e1 -= (e1 @ nrm) * nrm; e1 /= np.linalg.norm(e1)
e2 = np.cross(nrm, e1)
o = P[baixo].mean(0); o = o - (o @ nrm + d) * nrm
np.savez(os.path.join(SFM, 'base.npz'), o=o, e1=e1, e2=e2, n=nrm)

# prévia ortogonal da mesa, com grade em unidades do plano (para medir a bandeja)
import comum
comum.carregar_cameras()
nome = CFG.get('foto_de_cima') or sorted(comum.IMG)[0]
x0, x1, y0, y1, S = -4.5, 3.5, -3.5, 2.5, 200
G = np.stack(np.meshgrid(np.linspace(x0, x1, int((x1 - x0) * S)), np.linspace(y1, y0, int((y1 - y0) * S))), -1)
G = np.concatenate([G, np.zeros(G.shape[:2] + (1,))], -1)
uv, _ = comum.projetar_plano(nome, G)
img = cv2.remap(cv2.imread(foto(nome)), uv[..., 0].astype(np.float32), uv[..., 1].astype(np.float32), cv2.INTER_LINEAR)
for i, x in enumerate(np.arange(x0, x1 + 1e-9, 0.5)):
    c = int((x - x0) * S); cv2.line(img, (c, 0), (c, img.shape[0]), (255, 0, 255) if x == int(x) else (255, 255, 0), 1)
    cv2.putText(img, f'{x:g}', (c + 2, 14), 0, 0.45, (0, 255, 255), 1)
for y in np.arange(y0, y1 + 1e-9, 0.5):
    r = int((y1 - y) * S); cv2.line(img, (0, r), (img.shape[1], r), (255, 0, 255) if y == int(y) else (255, 255, 0), 1)
    cv2.putText(img, f'{y:g}', (2, r - 3), 0, 0.45, (0, 255, 255), 1)
cv2.imwrite(os.path.join(SAIDA, 'orto_previa.jpg'), img)
print('ok: meça a bandeja em', os.path.join(SAIDA, 'orto_previa.jpg'))
