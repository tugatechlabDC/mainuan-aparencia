#!/bin/sh
# Builds dist/mainuan-aparencia_<version>_all.deb from the package/ folder.
# Needs: dpkg-deb (dpkg), gzip, find, md5sum.
set -eu
cd "$(dirname "$0")"

VERSION=$(sed -n 's/^Version: //p' package/DEBIAN/control)
OUT="dist/mainuan-aparencia_${VERSION}_all.deb"
BUILD=$(mktemp -d)
trap 'rm -rf "$BUILD"' EXIT

cp -a package "$BUILD/pkg"
find "$BUILD/pkg" -name __pycache__ -prune -exec rm -rf {} +

# Permissions: folders 755, files 644, scripts 755.
find "$BUILD/pkg" -type d -exec chmod 755 {} +
find "$BUILD/pkg" -type f -exec chmod 644 {} +
chmod 755 "$BUILD/pkg/DEBIAN/postinst" "$BUILD/pkg/DEBIAN/postrm" \
          "$BUILD/pkg/usr/bin/mainuan-aparencia" "$BUILD/pkg/usr/lib/mainuan-aparencia/helper.py"

# Installed-Size and md5sums.
SIZE=$(du -sk --exclude=DEBIAN "$BUILD/pkg" | cut -f1)
sed -i "s/^Installed-Size:.*/Installed-Size: $SIZE/" "$BUILD/pkg/DEBIAN/control"
(cd "$BUILD/pkg" && find . -path ./DEBIAN -prune -o -type f -print | sed 's|^\./||' | sort \
    | xargs -d '\n' md5sum > DEBIAN/md5sums)

mkdir -p dist
dpkg-deb -Zxz --root-owner-group --build "$BUILD/pkg" "$OUT"
sha256sum "$OUT" > "$OUT.sha256"
echo "Built $OUT"
cat "$OUT.sha256"
