#!/usr/bin/env bash
# Exporta Search Console de varios sitios desde esta máquina y publica en la rama `datos-seo` de cada repo.
# Alternativa gratuita a la Action cuando los minutos de GitHub Actions están agotados.
#
# Uso: scripts/run-local.sh CLAVE.json SITIOS.tsv [--desde AAAA-MM-DD]
#   CLAVE.json  clave JSON de la cuenta de servicio (la lee el proceso; no se copia ni se imprime)
#   SITIOS.tsv  una línea por sitio: RUTA_DEL_REPO<TAB>RUTA_DE_seo.config.json   (ver examples/sites.tsv.ejemplo)
# Requiere `seoloop` instalado (pip install git+https://github.com/0scarrrrr/seo-loop.git) en el PATH.
set -uo pipefail
[ $# -ge 2 ] || { sed -n '2,9p' "$0"; exit 1; }
clave="$1"; sitios="$2"; shift 2
fallos=0
GSC_SERVICE_ACCOUNT_JSON="$(cat "$clave")"; export GSC_SERVICE_ACCOUNT_JSON
while IFS=$'\t' read -r repo config; do
  [ -z "$repo" ] && continue
  echo "== $repo"
  wt="$(mktemp -d)"; rmdir "$wt"
  git -C "$repo" fetch -q origin datos-seo 2>/dev/null
  if git -C "$repo" rev-parse -q --verify origin/datos-seo >/dev/null; then
    git -C "$repo" worktree add -q -B datos-seo-local "$wt" origin/datos-seo || continue
  else
    git -C "$repo" worktree add -q --detach "$wt" || continue
    git -C "$wt" checkout -q --orphan datos-seo-local && git -C "$wt" rm -rqf . 2>/dev/null
  fi
  if seoloop --config "$config" export "$wt/gsc" "$@"; then
    echo '{"git": {"deploymentEnabled": false}}' > "$wt/vercel.json"
    git -C "$wt" add -A
    if git -C "$wt" diff --cached --quiet; then echo "sin cambios"
    elif git -C "$wt" commit -qm "Datos de Search Console $(date -u +%F)" && git -C "$wt" push -q origin HEAD:datos-seo; then echo "publicado"
    else echo "ERROR al publicar $repo" >&2; fallos=1; fi
  else
    echo "ERROR al exportar $repo" >&2; fallos=1
  fi
  git -C "$repo" worktree remove --force "$wt"; git -C "$repo" branch -D datos-seo-local -q 2>/dev/null
done < "$sitios"
exit $fallos
