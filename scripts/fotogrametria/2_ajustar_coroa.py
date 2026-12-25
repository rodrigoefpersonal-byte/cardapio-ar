"""Passo 2: posiciona a coroa (pão de cima) e o recheio pela concordância entre as fotos.

Move/inclina a coroa até que as fotos 'concordem' sobre o que está em cada ponto dela
(correlação de pequenos recortes entre as 3 câmeras que veem cada ponto melhor). Grava em cfg['coroa'].
"""
import os
os.environ['SEM_DESLOC'] = '1'          # o deslocamento fino depende desta posição; refaça o passo 3 depois
import numpy as np
import cv2
from scipy.optimize import minimize

import modelo as M
from comum import CFG, salvar_cfg

CINZA = {nm: cv2.cvtColor(M.FOTOS[nm].astype(np.uint8)[..., ::-1], cv2.COLOR_BGR2GRAY).astype(np.float32) for nm in M.NOMES}
OFFP = np.array([(a, b) for a in range(-3, 4) for b in range(-3, 4)], float) * 0.012


def amostras(zmin, zmax, nth=140, ns=50):
    ok = (M.prof[:, 1] >= zmin) & (M.prof[:, 1] <= zmax) & (M.prof[:, 0] > 0.25)
    return np.meshgrid((np.arange(nth) + 0.5) / nth * 2 * np.pi, np.linspace(M.s[ok].min(), M.s[ok].max(), ns))


def pontuar(x, chaves, T, SQ, vistas=None):
    for kk, v in zip(chaves, x):
        M.CO[kk] = v
    P, N = M._base(T, SQ)
    T1 = np.stack([-np.sin(T), np.cos(T), np.zeros_like(T)], -1)
    T2 = np.cross(N, T1); T2 /= np.linalg.norm(T2, axis=-1, keepdims=True) + 1e-12
    patch = P[..., None, :] + OFFP[:, 0, None] * T1[..., None, :] + OFFP[:, 1, None] * T2[..., None, :]
    if vistas is None:
        W = []
        for nm in M.NOMES:
            uv, _ = M.proj_m(nm, P)
            dentro = (uv[..., 0] > 5) & (uv[..., 0] < M.LARG - 5) & (uv[..., 1] > 5) & (uv[..., 1] < M.ALT - 5)
            V = M.CAMS[nm] - P; V /= np.linalg.norm(V, axis=-1, keepdims=True)
            W.append(np.clip((N * V).sum(-1), 0, 1) ** 2 * dentro)
        W = np.stack(W); best = np.argsort(-W, 0)[:3]; vistas = (best, np.take_along_axis(W, best, 0))
    best, wsel = vistas
    am = []
    for nm in M.NOMES:
        uv, _ = M.proj_m(nm, patch)
        am.append(cv2.remap(CINZA[nm], uv[..., 0].astype(np.float32).reshape(P.shape[0], -1),
                            uv[..., 1].astype(np.float32).reshape(P.shape[0], -1), cv2.INTER_LINEAR).reshape(P.shape[0], P.shape[1], -1))
    sel = np.take_along_axis(np.stack(am), best[..., None], 0)
    sel = sel - sel.mean(-1, keepdims=True); nr = np.sqrt((sel ** 2).sum(-1)) + 1e-3
    acc = wa = 0
    for a in range(3):
        for b in range(a + 1, 3):
            w = wsel[a] * wsel[b]
            acc = acc + ((sel[a] * sel[b]).sum(-1) / (nr[a] * nr[b]) * w).sum(); wa = wa + w.sum()
    return acc / wa, vistas


def ajustar(chaves, zmin, zmax, escala):
    T, SQ = amostras(zmin, zmax)
    x0 = np.array([M.CO[kk] for kk in chaves], float)
    s0, vist = pontuar(x0, chaves, T, SQ)
    r = minimize(lambda x: -pontuar(x0 + x * escala, chaves, T, SQ, vist)[0], np.zeros(len(chaves)),
                 method='Powell', options=dict(xtol=0.02, ftol=1e-4, maxfev=400))
    x = x0 + r.x * escala
    for kk, v in zip(chaves, x):
        M.CO[kk] = float(v)
    print(f'{chaves}: concordância {s0:.3f} -> {-r.fun:.3f}')


ajustar(['dx', 'dy', 'dz', 'ax', 'ay'], M.CO['z'], 9, np.array([0.05, 0.05, 0.04, 0.1, 0.1]))
ajustar(['dx', 'dy', 'dz', 'ax', 'ay'], M.CO['z'], 9, np.array([0.03, 0.03, 0.02, 0.05, 0.05]))
ajustar(['bx', 'by'], 0.0, M.CO['z'] - 0.02, np.array([0.05, 0.05]))
CFG['coroa'] = {kk: round(float(M.CO[kk]), 4) for kk in ['z', 'dx', 'dy', 'dz', 'ax', 'ay', 'bx', 'by']}
salvar_cfg(); print('coroa:', CFG['coroa'])
