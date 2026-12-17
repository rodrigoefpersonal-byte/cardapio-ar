#!/usr/bin/env bash
# Otimiza um prato escaneado para abrir rápido no celular.
#   Uso: scripts/otimizar-modelo.sh entrada.glb modelos/nome-do-prato.glb
# O que faz: simplifica a malha (escaneamentos costumam ter milhões de triângulos),
# limita texturas a 2048 px e comprime a geometria com Draco. Meta: até 8 MB.
# Não mexe na escala: confira o tamanho real no painel (admin.html) depois.
set -euo pipefail

if [ $# -ne 2 ]; then
  echo "Uso: $0 entrada.glb saida.glb" >&2
  exit 1
fi
entrada="$1"; saida="$2"
mkdir -p "$(dirname "$saida")"

npx -y @gltf-transform/cli@4 optimize "$entrada" "$saida" \
  --compress draco \
  --texture-compress auto \
  --texture-size 2048 \
  --simplify-error 0.001 \
  --palette false

antes=$(du -k "$entrada" | cut -f1); depois=$(du -k "$saida" | cut -f1)
echo
echo "Antes: ${antes} KB  ->  depois: ${depois} KB"
npx -y @gltf-transform/cli@4 inspect "$saida" --format md 2>/dev/null | sed -n '/MESHES/,/MATERIALS/p' | head -20 || true
if [ "$depois" -gt 8192 ]; then
  echo "Ainda acima de 8 MB: tente --texture-size 1024 ou aumente --simplify-error (ex.: 0.002)." >&2
fi
