"""Geometria do prato (hambúrguer em torno + chão com bandeja e batatas) e o 'assar' das texturas.

O hambúrguer é uma superfície de revolução (perfil em cfg['knots']) com a coroa posicionada à parte
(cfg['coroa'], achada no passo 2) e um deslocamento fino ao longo da normal (passo 3).
O chão é um relevo: bandeja plana + batatas com perfil arredondado tiradas da foto de cima.
As cores vêm das próprias fotos: cada ponto da superfície é projetado nas câmeras que o enxergam.
"""
import os

import numpy as np
import cv2
from scipy import ndimage

from comum import *

carregar_cameras()
from comum import IMG, CAM  # noqa: E402  (definidos por carregar_cameras)
NOMES = sorted(IMG.keys())
LARG, ALT = CAM.width, CAM.height
FOTOS = {nm: cv2.imread(foto(nm))[..., ::-1].astype(np.float32) for nm in NOMES}   # RGB
CAMS = {nm: cam_m(nm) for nm in NOMES}

# ---------------- hambúrguer ----------------
kz = np.array([p[0] for p in CFG['knots']]); kr = np.array([p[1] for p in CFG['knots']])
_off = np.array(CFG.get('offsets', [[kz.min(), 0, 0], [kz.max(), 0, 0]]))
C0 = np.array(CFG['centro'])


def centro(z):
    return C0 + np.stack([np.interp(z, _off[:, 0], _off[:, 1]), np.interp(z, _off[:, 0], _off[:, 2])], -1)


_zz = np.linspace(kz.min(), kz.max(), 600)
prof = np.concatenate([[[0, kz.min()]], np.stack([np.interp(_zz, kz, kr), _zz], -1)])   # (r, z), do centro de baixo ao topo
s = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(prof, axis=0), axis=1))]); L = s[-1]


def perfil_em(sq):
    r = np.interp(sq, s, prof[:, 0]); z = np.interp(sq, s, prof[:, 1])
    ds = 1e-3
    dr = np.interp(sq + ds, s, prof[:, 0]) - np.interp(sq - ds, s, prof[:, 0])
    dz = np.interp(sq + ds, s, prof[:, 1]) - np.interp(sq - ds, s, prof[:, 1])
    nn = np.hypot(dz, dr) + 1e-12
    return r, z, dz / nn, -dr / nn


CO = dict(z=0.89, dx=0, dy=0, ax=0, ay=0, dz=0, bx=0, by=0)
CO.update(CFG.get('coroa', {}))


def _base(theta, sq):
    r, z, nr, nz = perfil_em(sq); c = centro(z)
    wc = np.clip((z - CO['z'] + 0.02) / 0.04, 0, 1)[..., None]          # 0 = recheio, 1 = coroa
    c = c + wc * np.array([CO['dx'], CO['dy']]) + (1 - wc) * np.array([CO['bx'], CO['by']])
    P = np.stack([c[..., 0] + r * np.cos(theta), c[..., 1] + r * np.sin(theta), z], -1)
    P[..., 2] += wc[..., 0] * (CO['dz'] + CO['ax'] * (P[..., 0] - C0[0]) + CO['ay'] * (P[..., 1] - C0[1]))
    return P, np.stack([nr * np.cos(theta), nr * np.sin(theta), nz], -1)


DESL = None
_arq_desl = os.path.join(SAIDA, 'desloc.npz')
if CFG.get('desloc') and os.path.exists(_arq_desl) and not os.environ.get('SEM_DESLOC'):
    _d = np.load(_arq_desl); _dm = _d['d'] * CFG['desloc'].get('forca', 1.0)
    if CFG['desloc'].get('sigma'):
        _p = np.concatenate([_dm[:, -60:], _dm, _dm[:, :60]], 1)
        _dm = ndimage.gaussian_filter(_p, CFG['desloc']['sigma'])[:, 60:-60]
    _m = CFG['desloc'].get('max', 0.1)
    DESL = (np.clip(_dm, -_m, _m), _d['th'], _d['s'])


def deslocamento(theta, sq):
    dm, th_, s_ = DESL
    fi = np.mod(theta, 2 * np.pi) / (2 * np.pi) * len(th_) - 0.5
    fj = np.interp(sq, s_, np.arange(len(s_)))
    fade = np.clip((sq - s_[0]) / 0.08, 0, 1) * np.clip((s_[-1] - sq) / 0.08, 0, 1)
    dmp = np.concatenate([dm, dm[:, :1]], 1)
    v = ndimage.map_coordinates(dmp, [fj.ravel(), np.mod(fi.ravel(), len(th_))], order=1, mode='nearest')
    return v.reshape(np.shape(theta)) * fade


def ponto_burger(theta, sq):
    P, N = _base(theta, sq)
    if DESL is None:
        return P, N
    theta = np.asarray(theta, float); sq = np.asarray(sq, float) * np.ones_like(theta)
    P = P + deslocamento(theta, sq)[..., None] * N
    e = 1e-3
    Pa, Na = _base(theta + e, sq); Pa = Pa + deslocamento(theta + e, sq)[..., None] * Na
    Pb, Nb = _base(theta, sq + e); Pb = Pb + deslocamento(theta, sq + e)[..., None] * Nb
    n2 = np.cross(Pb - P, Pa - P); n2 /= np.linalg.norm(n2, axis=-1, keepdims=True) + 1e-12
    n2 = np.where((n2 * N).sum(-1, keepdims=True) < 0, -n2, n2)
    ruim = ~np.isfinite(n2).all(-1) | (np.linalg.norm(Pa - P, axis=-1) < 1e-7)
    n2[ruim] = N[ruim]
    return P, n2


# ---------------- chão: bandeja + batatas ----------------
G = CFG['chao']
GX0, GX1, GY0, GY1 = G['ext']; GR = G['res']
GXX, GYY = np.meshgrid(np.arange(GX0, GX1 + 1e-9, GR), np.arange(GY1, GY0 - 1e-9, -GR))   # linhas: norte -> sul
tx0, tx1, ty0, ty1, trc = G['bandeja']


def ret_arredondado(x, y, x0, x1, y0, y1, rc):
    qx = np.clip(x, x0 + rc, x1 - rc); qy = np.clip(y, y0 + rc, y1 - rc)
    return np.hypot(x - qx, y - qy) <= rc


def poligono(pts):
    pts = np.array(pts); m = np.zeros(GXX.shape, np.uint8)
    pp = np.stack([(pts[:, 0] - GX0) / GR, (GY1 - pts[:, 1]) / GR], -1).round().astype(np.int32)
    cv2.fillPoly(m, [pp], 1)
    return m > 0


m_bandeja = ret_arredondado(GXX, GYY, tx0, tx1, ty0, ty1, trc)
FR = CFG['fritas']


def orto(nome, H):
    uv, _ = proj_m(nome, np.stack([GXX, GYY, H], -1))
    return cv2.remap(FOTOS[nome], uv[..., 0].astype(np.float32), uv[..., 1].astype(np.float32),
                     cv2.INTER_LINEAR, borderValue=(255, 0, 0))


def mascara_fritas(img):
    hsv = cv2.cvtColor(np.clip(img, 0, 255).astype(np.uint8), cv2.COLOR_RGB2HSV).astype(int)
    Hh, S, V = hsv[..., 0], hsv[..., 1], hsv[..., 2]
    m = (Hh >= 10) & (Hh <= 34) & (((S > FR.get('sat_min', 40)) & (V > 105)) | ((S > 22) & (V > 165)))
    m &= poligono(FR['zona'])
    m = ndimage.binary_opening(m, iterations=2); m = ndimage.binary_closing(m, iterations=2)
    lab, nl = ndimage.label(m); sz = ndimage.sum(m, lab, range(1, nl + 1))
    return np.isin(lab, 1 + np.where(sz > 400)[0])


def alturas_fritas(m):
    d = ndimage.distance_transform_edt(m) * GR
    t = np.clip(d / FR['meia_largura'], 0, 1)
    perfil = FR['espessura'] * np.sqrt(1 - (1 - t) ** 2)            # meia-cana: cada batata arredondada
    dens = ndimage.gaussian_filter(m.astype(float), FR['sigma_pilha'] / GR)
    pilha = FR['pilha'] * np.clip((dens - FR['dens_min']) / (FR['dens_cheia'] - FR['dens_min']), 0, 1) ** 1.5
    return ndimage.gaussian_filter(np.where(m, pilha * np.clip(t * 3, 0, 1) + perfil, 0.0), 0.7)


TOPO = CFG['foto_de_cima']
ORTO_TOPO = orto(TOPO, np.zeros_like(GXX))
mf = mascara_fritas(ORTO_TOPO)
H = alturas_fritas(mf)
m_chao = m_bandeja | ndimage.binary_dilation(mf, iterations=6)

# ---------------- visibilidade: mapas de profundidade por splats ----------------
DEPB = DEPG = SIL = None


def preparar_visibilidade():
    global DEPB, DEPG, SIL
    th = np.linspace(0, 2 * np.pi, 1400, endpoint=False); sq = np.linspace(0, L, 900)
    T, Sq = np.meshgrid(th, sq); Pb, Nb = ponto_burger(T, Sq)
    Pd = (Pb + Nb * np.array([1, 1, 0]) * CFG.get('folga_oclusao', 0.04)).reshape(-1, 3); Pb = Pb.reshape(-1, 3)
    Hf = ndimage.zoom(H, 2, order=1)
    X, Y = np.meshgrid(np.linspace(GX0, GX1, Hf.shape[1]), np.linspace(GY1, GY0, Hf.shape[0]))
    mk = ndimage.zoom(m_chao.astype(float), 2, order=0) > 0.5
    Pg = np.stack([X[mk], Y[mk], Hf[mk]], -1)

    def zbuf(nm, nuvens):
        zb = np.full((ALT, LARG), np.inf, np.float32)
        for P in nuvens:
            uv, z = proj_m(nm, P); u = np.round(uv[:, 0]).astype(int); v = np.round(uv[:, 1]).astype(int)
            ok = (u >= 0) & (u < LARG) & (v >= 0) & (v < ALT) & (z > 0)
            np.minimum.at(zb, (v[ok], u[ok]), z[ok].astype(np.float32))
        return ndimage.grey_erosion(zb, size=(5, 5))
    DEPB, DEPG, SIL = {}, {}, {}
    for nm in NOMES:
        DEPB[nm] = zbuf(nm, (Pb, Pg)); DEPG[nm] = zbuf(nm, (Pd, Pg))
        mb = np.zeros((ALT, LARG), np.uint8)
        uv, _ = proj_m(nm, Pb); u = np.round(uv[:, 0]).astype(int); v = np.round(uv[:, 1]).astype(int)
        ok = (u >= 0) & (u < LARG) & (v >= 0) & (v < ALT); mb[v[ok], u[ok]] = 1
        mb = cv2.dilate(cv2.morphologyEx(mb, cv2.MORPH_CLOSE, np.ones((9, 9), np.uint8)), np.ones((61, 61), np.uint8))
        SIL[nm] = mb > 0


def amostrar(nm, P, dep):
    uv, z = proj_m(nm, P)
    u = uv[..., 0].astype(np.float32); v = uv[..., 1].astype(np.float32)
    cor = cv2.remap(FOTOS[nm], u, v, cv2.INTER_LINEAR, borderValue=(0, 0, 0))
    ui = np.clip(np.round(u).astype(int), 0, LARG - 1); vi = np.clip(np.round(v).astype(int), 0, ALT - 1)
    vis = (u >= 2) & (u < LARG - 3) & (v >= 2) & (v < ALT - 3) & (z <= dep[nm][vi, ui] * 1.012 + 0.01)
    return cor, vis, (ui, vi)


def assar(P, N, dep, pesos_extra=None, potencia=4, nmelhores=3, evitar_burger=False):
    """Cor de cada ponto = média das melhores fotos que o veem de frente."""
    W, CORES = [], []
    for nm in NOMES:
        cor, vis, (ui, vi) = amostrar(nm, P, dep)
        V = CAMS[nm] - P; V /= np.linalg.norm(V, axis=-1, keepdims=True)
        w = np.clip((N * V).sum(-1), 0, 1) ** potencia * vis
        if evitar_burger:
            w = w * np.where(SIL[nm][vi, ui], 0.002, 1.0)
        if pesos_extra:
            w = w * pesos_extra.get(nm, 1.0)
        W.append(w); CORES.append(cor)
    W = np.stack(W); CORES = np.stack(CORES)
    if nmelhores < len(NOMES):
        np.put_along_axis(W, np.argsort(-W, axis=0)[nmelhores:], 0, axis=0)
    W = W ** 2
    soma = W.sum(0)
    return (W[..., None] * CORES).sum(0) / np.maximum(soma, 1e-9)[..., None], soma
