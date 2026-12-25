"""Passo 3: estéreo multivista ao longo da superfície.

Para cada ponto do hambúrguer testa deslocamentos ao longo da normal (-1,2 a +1,2 mm em unidades)
e fica com o que faz as fotos concordarem mais (correlação de recortes 5x5 entre as 4 melhores vistas).
O mapa é suavizado e gravado em <trabalho>/saida/desloc.npz.
"""
import os
os.environ['SEM_DESLOC'] = '1'
import numpy as np
import cv2
from scipy import ndimage

import modelo as M
from comum import SAIDA

M.preparar_visibilidade()
CINZA = {nm: cv2.cvtColor(M.FOTOS[nm].astype(np.uint8)[..., ::-1], cv2.COLOR_BGR2GRAY).astype(np.float32) for nm in M.NOMES}
NTH, NSS = 320, 260
s_ini = M.s[np.argmax(M.prof[:, 1] > M.kz.min() + 1e-6)] + 0.02
th = (np.arange(NTH) + 0.5) / NTH * 2 * np.pi; sv = np.linspace(s_ini, M.L - 0.04, NSS)
T, SQ = np.meshgrid(th, sv)
P0, N0 = M.ponto_burger(T, SQ)
T1 = np.stack([-np.sin(T), np.cos(T), np.zeros_like(T)], -1)
T2 = np.cross(N0, T1); T2 /= np.linalg.norm(T2, axis=-1, keepdims=True) + 1e-12
D = np.linspace(-0.12, 0.12, 13)
OFFP = np.array([(a, b) for a in range(-2, 3) for b in range(-2, 3)], float) * 0.014
W = []
for nm in M.NOMES:
    _, vis, _ = M.amostrar(nm, P0, M.DEPB)
    V = M.CAMS[nm] - P0; V /= np.linalg.norm(V, axis=-1, keepdims=True)
    W.append(np.clip((N0 * V).sum(-1), 0, 1) * vis)
W = np.stack(W); K = 4
best = np.argsort(-W, axis=0)[:K]; wsel = np.take_along_axis(W, best, 0)
score = np.full((len(D), NSS, NTH), -1.0)
for di, d in enumerate(D):
    patch = (P0 + d * N0)[..., None, :] + OFFP[:, 0, None] * T1[..., None, :] + OFFP[:, 1, None] * T2[..., None, :]
    am = np.zeros((len(M.NOMES), NSS, NTH, len(OFFP)), np.float32)
    for vi, nm in enumerate(M.NOMES):
        uv, _ = M.proj_m(nm, patch)
        am[vi] = cv2.remap(CINZA[nm], uv[..., 0].astype(np.float32).reshape(NSS, -1), uv[..., 1].astype(np.float32).reshape(NSS, -1),
                           cv2.INTER_LINEAR).reshape(NSS, NTH, -1)
    sel = np.take_along_axis(am, best[..., None], 0); sel = sel - sel.mean(-1, keepdims=True)
    nr = np.sqrt((sel ** 2).sum(-1)) + 1e-3
    acc = wa = 0
    for a in range(K):
        for b in range(a + 1, K):
            w = wsel[a] * wsel[b]; acc = acc + (sel[a] * sel[b]).sum(-1) / (nr[a] * nr[b]) * w; wa = wa + w
    score[di] = acc / np.maximum(wa, 1e-6)
    print(f'deslocamento {d:+.2f}: concordância média {score[di].mean():.3f}')
bi = np.argmax(score, 0); i0 = np.clip(bi, 1, len(D) - 2)
sm, s0, sp = [np.take_along_axis(score, (i0 + kk)[None], 0)[0] for kk in (-1, 0, 1)]
den = sm - 2 * s0 + sp
with np.errstate(invalid='ignore', divide='ignore'):
    delta = np.where(np.abs(den) > 1e-6, 0.5 * (sm - sp) / den, 0)
dbest = D[i0] + np.clip(np.nan_to_num(delta), -1, 1) * (D[1] - D[0])
conf = score.max(0) - np.median(score, 0)
ok = (score.max(0) > 0.25) & (conf > 0.08)
print('pontos confiáveis:', round(ok.mean(), 3))


def suav(x, w, sig):
    xp = np.concatenate([x[:, -40:], x, x[:, :40]], 1); wp = np.concatenate([w[:, -40:], w, w[:, :40]], 1)
    num = ndimage.gaussian_filter(xp * wp, sig); den_ = ndimage.gaussian_filter(wp, sig)
    return (num / np.maximum(den_, 1e-6))[:, 40:-40], den_[:, 40:-40]


dmed = ndimage.median_filter(np.where(ok, dbest, 0), size=(5, 5), mode='wrap')
d1, dens = suav(dmed, ok * np.clip(conf, 0, 0.5), 2.5)
d1 = np.where(dens > 0.02, d1, 0) * np.clip(dens / 0.05, 0, 1)
d1, _ = suav(d1, np.ones_like(d1), 1.5)
np.savez(os.path.join(SAIDA, 'desloc.npz'), d=d1, th=th, s=sv)
print('deslocamento (p1, p50, p99):', np.round(np.percentile(d1, [1, 50, 99]), 3))
