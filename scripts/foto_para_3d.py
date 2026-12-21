"""
Monta o 3D de um prato a partir de UMA foto tirada de cima ("relevo fotográfico").

Como funciona:
 1. Endireita a foto: a borda do prato (uma elipse na foto) vira um círculo,
    como se a foto tivesse sido tirada exatamente de cima.
 2. Cada alimento é marcado por um polígono na config, com sua altura real em cm.
 3. Gera um relevo com essas alturas, por cima de um prato de louça em escala real,
    e "veste" o relevo com a própria foto. Visto de cima, é idêntico à foto;
    de lado, as alturas são aproximadas (a foto não mostra as laterais).

Uso:
  python3 scripts/foto_para_3d.py scripts/pratos/pf-lasanha.json --foto caminho/da/foto.jpg
      -> endireita a foto, salva só o prato em fotos/<id>-topo.jpg e gera modelos/<id>.glb
  python3 scripts/foto_para_3d.py scripts/pratos/pf-lasanha.json
      -> reaproveita fotos/<id>-topo.jpg (para ajustar alturas sem a foto original)
  --grade : salva fotos/<id>-grade.jpg com a grade de coordenadas e os polígonos, para editar a config.
"""
import argparse
import json
import math
import sys
from pathlib import Path

import cv2
import numpy as np
import trimesh
from PIL import Image
from trimesh.visual.material import PBRMaterial

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))
from gerar_pratos_exemplo import material, prato_ceramica  # noqa: E402  (mesmo prato de louça do risoto)

N = 2048          # lado da imagem endireitada (px)
R_PX = 1000.0     # raio do prato na imagem endireitada (px)
GRADE = 340       # resolução da malha do relevo (pontos por lado)


def endireitar(foto, elipse):
    im = cv2.imread(str(foto))
    if im is None:
        sys.exit(f"Não consegui abrir {foto}")
    (cx, cy), (a, b), ang = elipse["centro"], elipse["eixos"], elipse["angulo"]
    t = np.deg2rad(ang)
    rot = lambda th: np.array([[np.cos(th), -np.sin(th), 0], [np.sin(th), np.cos(th), 0], [0, 0, 1]])
    m = (np.array([[1, 0, N / 2], [0, 1, N / 2], [0, 0, 1]]) @ rot(t)
         @ np.diag([R_PX / (a / 2), R_PX / (b / 2), 1]) @ rot(-t)
         @ np.array([[1, 0, -cx], [0, 1, -cy], [0, 0, 1]]))[:2]
    topo = cv2.warpAffine(im, m, (N, N), flags=cv2.INTER_CUBIC, borderValue=(235, 235, 235))
    # Só o prato: o que fica fora do círculo (toalha, mesa, pessoas) é apagado.
    fora = np.zeros((N, N), np.uint8)
    cv2.circle(fora, (N // 2, N // 2), int(R_PX * 1.01), 255, -1)
    topo[fora == 0] = (235, 235, 235)
    return topo


def mascara_poligono(pts):
    m = np.zeros((N, N), np.uint8)
    cv2.fillPoly(m, [np.array(pts, np.int32)], 255)
    return m > 0


def mascara_da_louca(topo):
    """Louça aparecendo (furo dos anéis, entre as fritas). Na foto a louça é clara e levemente
    azulada, enquanto o arroz é branco neutro: a diferença azul - vermelho separa os dois."""
    hsv = cv2.cvtColor(topo, cv2.COLOR_BGR2HSV).astype(np.float32)
    t = topo.astype(np.float32)
    azul = cv2.blur(t[..., 0] - t[..., 2], (7, 7))
    louca = (hsv[..., 2] > 140) & (hsv[..., 1] < 90) & (azul > 24)
    return cv2.morphologyEx(louca.astype(np.uint8), cv2.MORPH_OPEN, np.ones((5, 5), np.uint8)) > 0


def mascara_da_regiao(reg, louca):
    area = mascara_poligono(reg["poligono"]) & ~louca
    return cv2.morphologyEx(area.astype(np.uint8), cv2.MORPH_OPEN, np.ones((5, 5), np.uint8)) > 0


def mascara_do_bloco(reg, louca):
    """Um bloco (ex.: lasanha) é uma peça só: maior pedaço da região, sem furos."""
    area = mascara_da_regiao(reg, louca).astype(np.uint8)
    n, lab, st, _ = cv2.connectedComponentsWithStats(area)
    area = (lab == 1 + np.argmax(st[1:, 4])).astype(np.uint8)
    cs, _ = cv2.findContours(area, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
    cheio = np.zeros_like(area)
    cv2.drawContours(cheio, cs, -1, 1, -1)
    return cheio > 0


def microrrelevo(topo):
    cinza = cv2.cvtColor(topo, cv2.COLOR_BGR2GRAY).astype(np.float32)
    return np.clip((cinza - cv2.GaussianBlur(cinza, (0, 0), 6)) / 255.0, -0.15, 0.15)


def mapa_de_alturas(topo, regioes, louca):
    """Altura (m) de cada pixel da imagem endireitada (regiões comuns, sem os blocos)."""
    altura = np.zeros((N, N), np.float32)
    comida = np.zeros((N, N), bool)
    for reg in regioes:
        if reg.get("tipo") == "bloco":
            continue
        area = mascara_da_regiao(reg, louca)
        dist = cv2.distanceTransform(area.astype(np.uint8), cv2.DIST_L2, 5)
        x = np.clip(dist / float(reg["borda_px"]), 0, 1)
        if reg.get("perfil") == "redondo":                # seção arredondada: anéis, batatas
            perfil = np.sqrt(1 - (1 - x) ** 2)
        else:                                             # monte: sobe suave da borda até a altura cheia
            perfil = x * x * (3 - 2 * x)
        altura = np.maximum(altura, perfil * reg["altura_cm"] / 100.0)
        comida |= area

    # Microrrelevo a partir da própria foto: grãos, empanado, farofa.
    altura += np.where(comida, microrrelevo(topo) * 0.012, 0)
    altura = cv2.GaussianBlur(altura, (0, 0), 1.5)
    altura[~comida] = 0
    return np.maximum(altura, 0), comida


def superficie_do_prato(r_m, raio_m, aba_m):
    """Altura (m) da face de cima do prato de louça no raio r (mesmo perfil de prato_ceramica)."""
    rr = [0.0, raio_m * 0.55, raio_m * 0.70, raio_m * 0.80, raio_m * 0.995]
    zz = [0.006, 0.006, 0.009, aba_m * 0.75, aba_m]
    return np.interp(r_m, rr, zz)


def malha_do_relevo(altura, comida, raio_m, aba_m, excluir=None, folga=1.5):
    passo = N / (GRADE - 1)
    us = np.arange(GRADE) * passo
    U, V = np.meshgrid(us, us)                            # U = coluna (x), V = linha (y) na imagem
    ui, vi = np.clip(U.astype(int), 0, N - 1), np.clip(V.astype(int), 0, N - 1)
    perto = cv2.dilate(comida.astype(np.uint8), np.ones((int(passo * folga) + 1,) * 2, np.uint8)) > 0
    if excluir is not None:
        perto &= ~excluir
    usar = perto[vi, ui]

    escala = raio_m / R_PX
    X = (U - N / 2) * escala
    Y = -(V - N / 2) * escala                              # linha da imagem cresce "para a frente"
    r = np.hypot(X, Y)
    usar &= r < raio_m * 0.985
    h = altura[vi, ui]
    Z = superficie_do_prato(r, raio_m, aba_m) + np.where(h > 0.0002, h + 0.0006, -0.0012)

    idx = -np.ones(U.shape, np.int64)
    idx[usar] = np.arange(usar.sum())
    verts = np.column_stack([X[usar], Y[usar], Z[usar]])
    uv = np.column_stack([U[usar] / N, 1 - V[usar] / N])

    a, b, c, d = idx[:-1, :-1], idx[:-1, 1:], idx[1:, :-1], idx[1:, 1:]
    ok = (a >= 0) & (b >= 0) & (c >= 0) & (d >= 0)
    faces = np.vstack([np.column_stack([a[ok], c[ok], b[ok]]), np.column_stack([b[ok], c[ok], d[ok]])])
    return verts, faces, uv


def contorno_do_bloco(mascara):
    cs, _ = cv2.findContours(mascara.astype(np.uint8), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
    c = max(cs, key=len)[:, 0, :].astype(np.float64)
    return c[::6]                                                # um ponto a cada ~0,8 mm


def tampa_do_bloco(mascara, altura_topo, raio_m, aba_m):
    """Tampa do bloco triangulada até o contorno exato, para encaixar na parede sem fresta."""
    from scipy.spatial import Delaunay
    c = contorno_do_bloco(mascara)
    passo = N / (GRADE - 1)
    miolo = cv2.erode(mascara.astype(np.uint8), np.ones((9, 9), np.uint8)) > 0
    g = np.arange(0, N, passo)
    gu, gv = np.meshgrid(g, g)
    dentro = miolo[gv.astype(int).clip(0, N - 1), gu.astype(int).clip(0, N - 1)]
    pts = np.vstack([c, np.column_stack([gu[dentro], gv[dentro]])])
    tri = Delaunay(pts).simplices
    contorno = c.astype(np.float32).reshape(-1, 1, 2)
    centros = pts[tri].mean(axis=1)
    ok = np.array([cv2.pointPolygonTest(contorno, (float(x), float(y)), False) >= 0 for x, y in centros])
    tri = tri[ok]
    escala = raio_m / R_PX
    X, Y = (pts[:, 0] - N / 2) * escala, -(pts[:, 1] - N / 2) * escala
    pi = np.clip(pts.astype(int), 0, N - 1)
    Z = superficie_do_prato(np.hypot(X, Y), raio_m, aba_m) + altura_topo[pi[:, 1], pi[:, 0]]
    verts = np.column_stack([X, Y, Z])
    uv = np.column_stack([pts[:, 0] / N, 1 - pts[:, 1] / N])
    m = trimesh.Trimesh(verts, tri, process=False)
    if np.mean(m.face_normals[:, 2]) < 0:                        # tampa virada para cima
        tri = tri[:, ::-1]
    return verts, tri, uv


def parede_do_bloco(mascara, altura_topo, raio_m, aba_m, lateral_m):
    """Lateral do bloco: contorno da região descendo até a louça, com a textura lateral repetida."""
    c = contorno_do_bloco(mascara)
    escala = raio_m / R_PX
    X, Y = (c[:, 0] - N / 2) * escala, -(c[:, 1] - N / 2) * escala
    r = np.hypot(X, Y)
    z0 = superficie_do_prato(r, raio_m, aba_m) - 0.001
    ci = np.clip(c.astype(int), 0, N - 1)
    z1 = superficie_do_prato(r, raio_m, aba_m) + altura_topo[ci[:, 1], ci[:, 0]]
    seg = np.hypot(np.diff(X, append=X[0]), np.diff(Y, append=Y[0]))
    u = np.concatenate([[0], np.cumsum(seg)])[:-1] / lateral_m
    n = len(c)
    verts = np.vstack([np.column_stack([X, Y, z0]), np.column_stack([X, Y, z1])])
    uv = np.vstack([np.column_stack([u, np.zeros(n)]), np.column_stack([u, np.ones(n)])])
    # fecha o laço duplicando o primeiro ponto (para a textura não "voltar" no fim)
    verts = np.vstack([verts, [verts[0]], [verts[n]]])
    uv = np.vstack([uv, [[u[-1] + seg[-1] / lateral_m, 0]], [[u[-1] + seg[-1] / lateral_m, 1]]])
    i = np.arange(n)
    j = np.where(i + 1 < n, i + 1, 2 * n)                        # próximo ponto (o último liga na cópia)
    jt = np.where(i + 1 < n, i + 1 + n, 2 * n + 1)
    faces = np.vstack([np.column_stack([i, j, i + n]), np.column_stack([j, jt, i + n])])
    # Normais para fora: o contorno do OpenCV pode vir em qualquer sentido.
    area = 0.5 * np.sum(X * np.roll(Y, -1) - np.roll(X, -1) * Y)   # > 0: anti-horário
    if area < 0:
        faces = faces[:, ::-1]
    return verts, faces, uv


def cor_da_louca(topo, louca):
    """Cor da louça para o prato 3D: a da foto, clareada (a foto já traz a sombra do ambiente,
    e o visualizador ilumina de novo). As cores da comida não são alteradas."""
    bgr = np.median(topo[louca].astype(np.float32), axis=0)
    rgb = 0.45 * bgr[::-1] + 0.55 * 250
    return tuple(int(v) for v in rgb)


def jpeg(img, qualidade=88):
    """Texturas em JPEG dentro do .glb (PNG deixaria o arquivo ~5x maior)."""
    import io
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=qualidade)
    buf.seek(0)
    return Image.open(buf)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("config")
    ap.add_argument("--foto", help="foto original (só na primeira vez)")
    ap.add_argument("--grade", action="store_true")
    args = ap.parse_args()

    cfg = json.loads(Path(args.config).read_text(encoding="utf-8"))
    pid = cfg["id"]
    caminho_topo = RAIZ / "fotos" / f"{pid}-topo.jpg"
    if args.foto:
        topo = endireitar(args.foto, cfg["elipse_do_prato"])
        caminho_topo.parent.mkdir(exist_ok=True)
        cv2.imwrite(str(caminho_topo), topo, [cv2.IMWRITE_JPEG_QUALITY, 92])
    else:
        topo = cv2.imread(str(caminho_topo))

    if args.grade:
        vis = topo.copy()
        for i in range(0, N, 128):
            cv2.line(vis, (i, 0), (i, N), (255, 255, 255), 1)
            cv2.line(vis, (0, i), (N, i), (255, 255, 255), 1)
            cv2.putText(vis, str(i), (i + 4, 34), cv2.FONT_HERSHEY_SIMPLEX, 1.1, (0, 200, 255), 3)
            cv2.putText(vis, str(i), (4, i + 34), cv2.FONT_HERSHEY_SIMPLEX, 1.1, (0, 200, 255), 3)
        for reg in cfg["regioes"]:
            cv2.polylines(vis, [np.array(reg["poligono"], np.int32)], True, (0, 255, 0), 4)
        cv2.imwrite(str(RAIZ / "fotos" / f"{pid}-grade.jpg"), cv2.resize(vis, (1024, 1024)))

    raio_m = cfg["diametro_prato_cm"] / 200.0
    aba_m = 0.018
    louca = mascara_da_louca(topo)
    altura, comida = mapa_de_alturas(topo, cfg["regioes"], louca)
    textura = jpeg(Image.fromarray(cv2.cvtColor(topo, cv2.COLOR_BGR2RGB)))
    mat_foto = PBRMaterial(name="foto", baseColorTexture=textura, metallicFactor=0.0, roughnessFactor=0.65)

    pecas = []
    blocos = np.zeros((N, N), bool)
    for reg in cfg["regioes"]:
        if reg.get("tipo") != "bloco":
            continue
        m = mascara_do_bloco(reg, louca)
        blocos |= m
        dist = cv2.distanceTransform(m.astype(np.uint8), cv2.DIST_L2, 5)
        x = np.clip(dist / float(reg["borda_px"]), 0, 1)
        h = reg["altura_cm"] / 100.0
        # Calculada também fora da máscara (borda = 88% da altura), para o desfoque não rebaixar a borda.
        topo_h = h * (0.88 + 0.12 * x * x * (3 - 2 * x)) + microrrelevo(topo) * 0.015
        topo_h = cv2.GaussianBlur(topo_h.astype(np.float32), (0, 0), 1.2)
        v, f, uv = tampa_do_bloco(m, topo_h, raio_m, aba_m)
        tampa = trimesh.Trimesh(v, f, process=False)
        tampa.visual = trimesh.visual.TextureVisuals(uv=uv, material=mat_foto)
        pecas.append((f"{reg['nome']}_topo", tampa))
        lat = jpeg(Image.open(RAIZ / reg["textura_lateral"]).convert("RGB"))
        v, f, uv = parede_do_bloco(m, topo_h, raio_m, aba_m, reg.get("lateral_cm", 7) / 100.0)
        parede = trimesh.Trimesh(v, f, process=False)
        parede.visual = trimesh.visual.TextureVisuals(
            uv=uv, material=PBRMaterial(name=f"{reg['nome']}_lateral", baseColorTexture=lat,
                                        metallicFactor=0.0, roughnessFactor=0.6))
        pecas.append((f"{reg['nome']}_lateral", parede))

    # O resto da comida para por baixo do bloco (não precisa existir lá dentro).
    dentro = cv2.erode(blocos.astype(np.uint8), np.ones((9, 9), np.uint8)) > 0
    verts, faces, uv = malha_do_relevo(altura, comida, raio_m, aba_m, excluir=dentro, folga=2.0)
    relevo = trimesh.Trimesh(verts, faces, process=False)
    relevo.visual = trimesh.visual.TextureVisuals(uv=uv, material=mat_foto)
    pecas.insert(0, ("comida", relevo))

    prato = prato_ceramica(raio_m, aba_m)
    prato.visual = trimesh.visual.TextureVisuals(material=material("louca", cor_da_louca(topo, louca), 0.2))
    pecas.insert(0, ("prato", prato))

    cena = trimesh.Scene()
    para_y_up = trimesh.transformations.rotation_matrix(-math.pi / 2, [1, 0, 0])
    for nome, malha in pecas:
        malha.apply_transform(para_y_up)  # sem .copy(): a cópia faria a textura JPEG virar PNG
        cena.add_geometry(malha, node_name=nome, geom_name=nome)
    saida = RAIZ / "modelos" / f"{pid}.glb"
    saida.write_bytes(trimesh.exchange.gltf.export_glb(cena, include_normals=True))
    e = cena.extents
    print(f"{saida.relative_to(RAIZ)}: {e[0]*100:.1f} x {e[2]*100:.1f} cm, altura {e[1]*100:.1f} cm, "
          f"{sum(len(m.faces) for _, m in pecas)} triângulos, {saida.stat().st_size/1024:.0f} KB")


if __name__ == "__main__":
    main()
