"""3D de um item redondo (garrafa, lata, copo) a partir de um vídeo em que ele gira na frente da câmera.

Como funciona:
  1. Forma: o contorno do item num quadro de frente vira um perfil (raio por altura). A perspectiva
     do celular (perto e por cima) é corrigida com um modelo de câmera ajustado à curvatura do rótulo,
     e a escala sai do volume (ex.: 510 ml de água + o espaço vazio).
  2. Rótulo: em cada quadro do giro, a faixa do rótulo é "desenrolada" (cilindro -> retângulo); o giro
     entre quadros é medido pelo deslocamento do desenho, e todas as faixas viram uma volta completa.
  3. Tampa: a lateral sai do quadro de frente e o topo de um quadro tirado de cima.
  4. Corpo de plástico translúcido + rótulo e tampa opacos, num .glb em metros (Y para cima).

Uso:
  python3 scripts/video_giro_para_3d.py scripts/pratos/agua-510ml.json --video caminho/do/video.mp4 --trabalho /tmp/agua
  npx -y @gltf-transform/cli@4 optimize /tmp/agua/garrafa.glb modelos/agua-510ml.glb --compress draco --texture-compress auto --simplify false
O vídeo e os quadros ficam na pasta de trabalho (fora do repositório).
Use --conferir para gerar imagens de conferência (contorno, faixas do rótulo, volta completa).
"""
import argparse
import glob
import io
import json
import os
import subprocess

import cv2
import numpy as np
import trimesh
from PIL import Image
from scipy import ndimage
from scipy.optimize import least_squares
from trimesh.visual.material import PBRMaterial

ap = argparse.ArgumentParser()
ap.add_argument('config'); ap.add_argument('--video', required=True); ap.add_argument('--trabalho', required=True)
ap.add_argument('--conferir', action='store_true')
A = ap.parse_args()
CFG = json.load(open(A.config)); T = A.trabalho; os.makedirs(T, exist_ok=True)


def quadros(nome, inicio, dur, fps):
    d = os.path.join(T, nome)
    if not glob.glob(os.path.join(d, '*.jpg')):
        os.makedirs(d, exist_ok=True)
        subprocess.run(['ffmpeg', '-v', 'error', '-ss', str(inicio), '-t', str(dur), '-i', A.video, '-vf', f'fps={fps}', '-q:v', '2',
                        os.path.join(d, '%04d.jpg')], check=True)        # ffmpeg já aplica a rotação do celular
    return sorted(glob.glob(os.path.join(d, '*.jpg')))


G = CFG['giro']
FQ = quadros('giro', G['inicio_s'], G['fim_s'] - G['inicio_s'], G['fps'])
IM0 = cv2.imread(FQ[CFG['perfil']['quadro']])
ALT, LARG = IM0.shape[:2]

# ---------------- 1. contorno -> perfil em cm ----------------
P = CFG['perfil']
g = cv2.GaussianBlur(cv2.cvtColor(IM0, cv2.COLOR_BGR2GRAY).astype(np.float32), (0, 0), 1.5)
gx = np.abs(cv2.Sobel(g, cv2.CV_32F, 1, 0, ksize=3))
est = np.array(P['estimativa'])                       # (linha, x esquerda, x direita) lidos numa grade
ys = np.arange(P['y_topo'], P['y_base'] + 1)
el = np.interp(ys, est[:, 0], est[:, 1]); er = np.interp(ys, est[:, 0], est[:, 2])
bus = P.get('busca_px', 14)
xl = np.array([a - bus + np.argmax(gx[y, int(a) - bus:int(a) + bus + 1]) for y, a in zip(ys, el)], float)
xr = np.array([b - bus + np.argmax(gx[y, int(b) - bus:int(b) + bus + 1]) for y, b in zip(ys, er)], float)
xl = ndimage.gaussian_filter1d(ndimage.median_filter(xl, 9), 2); xr = ndimage.gaussian_filter1d(ndimage.median_filter(xr, 9), 2)
meia = ndimage.gaussian_filter1d((xr - xl) / 2, 3)

C = CFG['camera']; F = C['foco_px']; CY = ALT / 2; RL = C['raio_rotulo_cm']


def proj(Pw, D, Hc, p):
    Q = Pw - np.array([0, -D, Hc]); fwd = np.array([0, np.cos(p), -np.sin(p)]); up = np.array([0, np.sin(p), np.cos(p)])
    zc = Q @ fwd
    return CY - F * (Q @ up) / zc, F * Q[..., 0] / zc


def resid(x):
    D, Hc, p, zt, zb = x
    (yft, _), (yst, _) = proj(np.array([0, -RL, zt]), D, Hc, p), proj(np.array([RL, 0, zt]), D, Hc, p)
    (yfb, _), (ysb, _) = proj(np.array([0, -RL, zb]), D, Hc, p), proj(np.array([RL, 0, zb]), D, Hc, p)
    _, wm = proj(np.array([RL, 0, (zt + zb) / 2]), D, Hc, p)
    (ft, fb), (lt, lb) = C['rotulo_frente_y'], C['rotulo_lado_y']
    return [yft - ft, yst - lt, yfb - fb, ysb - lb, (wm - C['meia_largura_rotulo_px']) * 0.5]


D, Hc, pitch, _, _ = least_squares(resid, [25, 0, 0.3, -2, -6]).x
def z_de_linha(y):
    t = (CY - y) / F
    return Hc + D * (t * np.cos(pitch) - np.sin(pitch)) / (np.cos(pitch) + t * np.sin(pitch))
zp = z_de_linha(ys); zc = D * np.cos(pitch) - (zp - Hc) * np.sin(pitch)
rp = meia * zc / F
z0 = zp.min(); zp = zp - z0
ordem = np.argsort(zp); zp, rp, ysp = zp[ordem], rp[ordem], ys[ordem]
# escala pelo volume (abaixo do gargalo)
zg = z_de_linha(P['y_gargalo']) - z0
m = zp < zg
k = (CFG['volume_ml'] / np.trapezoid(np.pi * rp[m] ** 2, zp[m])) ** (1 / 3)
zp *= k; rp *= k
z_linha = lambda y: (z_de_linha(y) - z0) * k
print(f'câmera a {D * k:.0f} cm, inclinada {np.degrees(pitch):.0f}°; escala x{k:.3f}: altura {zp.max():.1f} cm, '
      f'diâmetro máx. {2 * rp.max():.1f} cm')

# ---------------- 2. rótulo: faixas desenroladas e volta completa ----------------
R = CFG['rotulo']; NV = 256; PH = np.radians(np.arange(-55, 55.01, 0.5))


def mascara_rotulo(im):
    hsv = cv2.cvtColor(cv2.GaussianBlur(im, (5, 5), 0), cv2.COLOR_BGR2HSV)
    h0, h1 = R['matiz']
    # só a frente: o verso do rótulo, visto através da água, é mais claro (menos saturado)
    mm = (hsv[..., 0] > h0) & (hsv[..., 0] < h1) & (hsv[..., 1] > R['saturacao_min']) & (hsv[..., 2] > 30)
    mm = cv2.morphologyEx(mm.astype(np.uint8), cv2.MORPH_CLOSE, np.ones((21, 21), np.uint8))
    mm = cv2.morphologyEx(mm, cv2.MORPH_OPEN, np.ones((7, 7), np.uint8))
    n, lab, st, _ = cv2.connectedComponentsWithStats(mm)
    i = 1 + np.argmax(st[1:, 4])
    return lab == i, st[i]


def bordas(im):
    mm, (x, y, w, h, a) = mascara_rotulo(im)
    c = x + w / 2; Rp = w / 2 * 1.015
    xs = np.arange(int(c - 0.8 * Rp), int(c + 0.8 * Rp))
    top = np.array([np.argmax(mm[:, xx]) for xx in xs], float)
    bot = np.array([mm.shape[0] - 1 - np.argmax(mm[::-1, xx]) for xx in xs], float)
    cs = np.sqrt(np.clip(1 - ((xs - c) / Rp) ** 2, 0, 1))
    Am = np.stack([np.ones_like(cs), cs, (xs - c) / Rp], 1)      # deslocamento, elipse, inclinação

    def ajuste(yv):
        p = np.linalg.lstsq(Am, yv, rcond=None)[0]
        for _ in range(3):
            r = np.abs(Am @ p - yv); ok = r < max(3, np.percentile(r, 70))
            p = np.linalg.lstsq(Am[ok], yv[ok], rcond=None)[0]
        return p
    return c, Rp, ajuste(top), ajuste(bot)


def desenrolar(im, prm):
    c, Rp, (at, bt, ct), (ab, bb, cb) = prm
    v = np.linspace(0, 1, NV)[:, None]
    X = c + Rp * np.sin(PH)[None, :] + 0 * v
    Y = (at + v * (ab - at)) + (bt + v * (bb - bt)) * np.cos(PH)[None, :] + (ct + v * (cb - ct)) * np.sin(PH)[None, :]
    return cv2.remap(im, X.astype(np.float32), Y.astype(np.float32), cv2.INTER_LINEAR)


def passa_alta(s):
    q = cv2.cvtColor(s, cv2.COLOR_BGR2GRAY).astype(np.float32)
    return q - ndimage.gaussian_filter(q, 6)


TIRAS = [desenrolar(cv2.imread(f), bordas(cv2.imread(f))) for f in FQ]
ang = [0.0]
for a_, b_ in zip(TIRAS[:-1], TIRAS[1:]):
    a, b = passa_alta(a_), passa_alta(b_); melhor = None
    for d in range(-40, 41):
        x1 = a[:, 40 + max(d, 0):180 + min(d, 0)]; x2 = b[:, 40 - min(d, 0):180 - max(d, 0)]
        e = np.mean((x1 - x2) ** 2)
        if melhor is None or e < melhor[0]:
            melhor = (e, d)
    ang.append(ang[-1] + melhor[1] * 0.5)
ang = np.array(ang) * R['correcao_volta']           # medida no próprio vídeo: o código de barras se repete após 360°
print(f'giro medido: {ang[-1]:.0f}° em {len(FQ)} quadros')
TW = 2048; TH = 512
grade = (np.arange(TW) + 0.5) / TW * 360
acc = np.zeros((NV, TW, 3)); ws = np.zeros(TW)
for tira, a in zip(TIRAS, ang):
    for volta in (-360, 0, 360):
        th = a + np.degrees(PH) + volta                  # ponto do rótulo no ângulo t aparece em phi = t - giro
        xi = np.interp(grade, th, np.arange(len(PH), dtype=float), left=-1, right=-1)
        ok = xi >= 0
        if not ok.any():
            continue
        amostra = cv2.remap(tira.astype(np.float32), np.tile(xi.astype(np.float32), (NV, 1)),
                            np.tile(np.arange(NV, dtype=np.float32)[:, None], (1, TW)), cv2.INTER_LINEAR)
        w = np.interp(xi, np.arange(len(PH)), np.cos(PH) ** 60) * ok     # quase só o quadro mais de frente: sem fantasmas
        acc += amostra * w[None, :, None]; ws += w
tex_rotulo = cv2.resize((acc / np.maximum(ws, 1e-9)[None, :, None]).astype(np.uint8), (TW, TH), interpolation=cv2.INTER_CUBIC)
tex_rotulo = np.roll(tex_rotulo, int(TW * R.get('girar_graus', 0) / 360), axis=1)     # escolhe o lado que fica de frente
cv2.imwrite(os.path.join(T, 'rotulo.jpg'), tex_rotulo)
z_rot = sorted([z_linha(y) for y in C['rotulo_lado_y']])

# ---------------- 3. tampa ----------------
TP = CFG['tampa']
x0, y0, x1, y1 = TP['caixa_lado']; ctx, rpx = TP['centro_x'], TP['raio_px']
fi = np.radians(np.linspace(-60, 60, 240))
Xs = np.tile(ctx + rpx * np.sin(fi), (y1 - y0, 1)); Ys = np.tile(np.arange(y0, y1, dtype=float)[:, None], (1, len(fi)))
lado = cv2.remap(IM0, Xs.astype(np.float32), Ys.astype(np.float32), cv2.INTER_LINEAR)
lado = np.hstack([lado] * 3)                          # estrias da tampa se repetem: a frente dá a volta inteira
cv2.imwrite(os.path.join(T, 'tampa_lado.jpg'), lado)
TT = TP['topo']
imt = cv2.imread(quadros('topo', TT['tempo_s'], 0.3, 4)[0])
(ex, ey), (ea, eb), eang = TT['elipse']
N = 512; u, v = np.meshgrid(np.linspace(-1, 1, N), np.linspace(-1, 1, N))
ca, sa = np.cos(np.radians(eang)), np.sin(np.radians(eang))
Xt = ex + (u * ea / 2) * ca - (v * eb / 2) * sa; Yt = ey + (u * ea / 2) * sa + (v * eb / 2) * ca
topo = cv2.remap(imt, Xt.astype(np.float32), Yt.astype(np.float32), cv2.INTER_LINEAR)
topo = cv2.warpAffine(topo, cv2.getRotationMatrix2D((N / 2, N / 2), TT.get('rotacao_graus', 0), 1), (N, N), borderMode=cv2.BORDER_REFLECT)
cv2.imwrite(os.path.join(T, 'tampa_topo.jpg'), topo)
z_tampa = sorted([z_linha(y) for y in TP['linhas_y']])
r_tampa = np.median(rp[(zp > z_tampa[0] + 0.2) & (zp < z_tampa[1] - 0.2)])

if A.conferir:
    o = IM0.copy()
    for y, a, b in zip(ys, xl, xr):
        o[y, int(a)] = (0, 0, 255); o[y, int(b)] = (0, 0, 255)
    cv2.imwrite(os.path.join(T, 'conf_contorno.jpg'), o)
    cv2.imwrite(os.path.join(T, 'conf_tiras.jpg'), np.hstack(TIRAS[::max(1, len(TIRAS) // 6)]))

# ---------------- 4. malhas ----------------
def jpeg(arr_bgr, q=90):
    b = io.BytesIO(); Image.fromarray(arr_bgr[..., ::-1]).save(b, 'JPEG', quality=q); b.seek(0)
    return Image.open(b)


def revolucao(zs, rs, nt=128, uv_v=None):
    th = np.linspace(0, 2 * np.pi, nt + 1)
    TT_, ZZ = np.meshgrid(th, zs); RR = np.tile(rs[:, None], (1, nt + 1))
    V = np.stack([RR * np.cos(TT_), RR * np.sin(TT_), ZZ], -1).reshape(-1, 3)
    a = np.arange(len(zs) - 1)[:, None] * (nt + 1) + np.arange(nt)[None, :]
    Fc = np.concatenate([np.stack([a, a + 1, a + nt + 2], -1).reshape(-1, 3), np.stack([a, a + nt + 2, a + nt + 1], -1).reshape(-1, 3)])
    vv = np.linspace(0, 1, len(zs)) if uv_v is None else uv_v      # v=1 -> linha 0 da imagem (topo)
    UV = np.stack([np.tile(th / (2 * np.pi), len(zs)), np.repeat(vv, nt + 1)], -1)
    return V, Fc, UV


def disco(z, r, nt=128, para_cima=True):
    th = np.linspace(0, 2 * np.pi, nt, endpoint=False)
    V = np.concatenate([[[0, 0, z]], np.stack([r * np.cos(th), r * np.sin(th), np.full(nt, z)], -1)])
    Fc = np.array([[0, 1 + i, 1 + (i + 1) % nt] for i in range(nt)])
    if not para_cima:
        Fc = Fc[:, ::-1]
    UV = np.concatenate([[[0.5, 0.5]], np.stack([0.5 + 0.5 * np.cos(th), 0.5 + 0.5 * np.sin(th)], -1)])
    return V, Fc, UV


def malha(V, Fc, UV, mat):
    return trimesh.Trimesh(V / 100, Fc, process=False, visual=trimesh.visual.TextureVisuals(uv=UV, material=mat))


# corpo (plástico + água): do fundo até a tampa, translúcido
zz = np.linspace(0, z_tampa[0], 300); rr = np.interp(zz, zp, ndimage.gaussian_filter1d(rp, CFG['corpo'].get('suavizar', 12)))   # tira o tremido do contorno
bc = CFG['corpo']['raio_canto_fundo_cm']
rr = np.where(zz < bc, rr - bc + np.sqrt(np.clip(bc ** 2 - (bc - zz) ** 2, 0, None)), rr)   # canto arredondado do fundo
cor = CFG['corpo']
mat_corpo = PBRMaterial(name='plastico', baseColorFactor=cor['cor'], roughnessFactor=cor['rugosidade'], metallicFactor=0.0,
                        alphaMode='BLEND', doubleSided=False)
V, Fc, UV = revolucao(zz, rr)
corpo = malha(V, Fc, UV, mat_corpo)
V, Fc, UV = disco(0.0, rr[0], para_cima=False); fundo = malha(V, Fc, UV, mat_corpo)
# rótulo: faixa opaca rente ao corpo
zr = np.linspace(z_rot[0], z_rot[1], 60); rr_ = np.interp(zr, zz, rr) + 0.03
V, Fc, UV = revolucao(zr, rr_, nt=256)
rotulo = malha(V, Fc, UV, PBRMaterial(name='rotulo', baseColorTexture=jpeg(tex_rotulo), roughnessFactor=0.45, metallicFactor=0.0))
# tampa
zt_ = np.linspace(z_tampa[0], z_tampa[1], 30)
V, Fc, UV = revolucao(zt_, np.full(len(zt_), r_tampa), nt=128)
tampa = malha(V, Fc, UV, PBRMaterial(name='tampa', baseColorTexture=jpeg(lado), roughnessFactor=0.5, metallicFactor=0.0))
V, Fc, UV = disco(z_tampa[1], r_tampa)
tampa_t = malha(V, Fc, UV, PBRMaterial(name='tampa_topo', baseColorTexture=jpeg(topo), roughnessFactor=0.5, metallicFactor=0.0))

cena = trimesh.Scene()
gira = trimesh.transformations.rotation_matrix(-np.pi / 2, [1, 0, 0])
for nome, mm in [('rotulo', rotulo), ('tampa', tampa), ('tampa_topo', tampa_t), ('corpo', corpo), ('fundo', fundo)]:
    mm.apply_transform(gira); cena.add_geometry(mm, node_name=nome)
arq = os.path.join(T, 'garrafa.glb')
open(arq, 'wb').write(trimesh.exchange.gltf.export_glb(cena, include_normals=True))
e = cena.bounds[1] - cena.bounds[0]
print(f'{arq}: {os.path.getsize(arq) / 1e6:.1f} MB, {e[0] * 100:.1f} x {e[2] * 100:.1f} cm, {e[1] * 100:.1f} cm de altura')
