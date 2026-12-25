"""Passo 4: 'assa' as texturas do hambúrguer e do chão a partir das fotos."""
import os
import numpy as np
from scipy import ndimage
from PIL import Image

import modelo as M
from comum import CFG, SAIDA

M.preparar_visibilidade()
# hambúrguer: textura 2048x2048, u = volta, v = comprimento do perfil (de baixo para o topo)
TW = TH = 2048
T, SQ = np.meshgrid((np.arange(TW) + 0.5) / TW * 2 * np.pi, (np.arange(TH) + 0.5) / TH * M.L)
P, N = M.ponto_burger(T, SQ)
tex, w = M.assar(P, N, M.DEPB, CFG.get('pesos_burger'))
falta = w < 1e-6           # fundo do pão (apoiado no papel) e pontos que nenhuma foto vê
print('texels do hambúrguer sem foto:', round(falta.mean(), 3))
if falta.any():
    idx = ndimage.distance_transform_edt(falta, return_distances=False, return_indices=True)
    tex = tex[idx[0], idx[1]]
Image.fromarray(np.clip(tex, 0, 255).astype(np.uint8)).save(os.path.join(SAIDA, 'tex_hamburguer.jpg'), quality=92)

# chão: bandeja + batatas, vistos de cima (a foto de cima manda, as outras cobrem o que o pão esconde)
Pg = np.stack([M.GXX, M.GYY, M.H + 0.004], -1); Ng = np.zeros_like(Pg); Ng[..., 2] = 1
tex, w = M.assar(Pg, Ng, M.DEPG, CFG.get('pesos_chao'), potencia=2, nmelhores=2, evitar_burger=True)
if (w < 1e-6).any():
    idx = ndimage.distance_transform_edt(w < 1e-6, return_distances=False, return_indices=True)
    tex = tex[idx[0], idx[1]]
anel = ndimage.binary_dilation(M.mf, iterations=5) & ~M.mf          # cor da batata desce pelas laterais arredondadas
idx = ndimage.distance_transform_edt(~M.mf, return_distances=False, return_indices=True)
tex[anel] = tex[idx[0][anel], idx[1][anel]]
fora = ~ndimage.binary_dilation(M.m_chao, iterations=8)              # nada além da bandeja vai para o arquivo
tex[fora] = np.median(tex[M.m_bandeja & ~ndimage.binary_dilation(M.mf, iterations=10)], axis=0)
Image.fromarray(np.clip(tex, 0, 255).astype(np.uint8)).save(os.path.join(SAIDA, 'tex_chao.jpg'), quality=92)
print('ok')
