#!/usr/bin/env bash
# Linux 打包：PyInstaller 单文件 + .deb + AppImage（检测到 appimagetool 时）
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
OUT="$ROOT/dist/linux"
SPEC="$ROOT/packaging/pyinstaller/mijia-api-app.spec"
VERSION="1.0.0"

mkdir -p "$OUT"
echo "[1/4] 安装 Python 依赖 ..."
python3 -m pip install -q -r "$ROOT/requirements.txt" pyinstaller

echo "[2/4] PyInstaller 构建 ..."
cd "$ROOT"
python3 -m PyInstaller --noconfirm --clean --distpath "$OUT/bin" --workpath "$ROOT/build/linux" "$SPEC"

SRC="$OUT/bin/mijia-api-app"
if [[ ! -f "$SRC" ]]; then echo "未找到 $SRC" >&2; exit 1; fi

ARCH="$(uname -m)"
case "$ARCH" in
  x86_64) DEB_ARCH=amd64 ; APPIMAGE_ARCH=x86_64 ;;
  aarch64|arm64) DEB_ARCH=arm64 ; APPIMAGE_ARCH=aarch64 ;;
  *) DEB_ARCH="$ARCH" ; APPIMAGE_ARCH="$ARCH" ;;
esac

echo "[3/4] 生成 .deb 键盘..."
PKG="$OUT/mijiaapiapp_${VERSION}_${DEB_ARCH}"
rm -rf "$PKG"
mkdir -p "$PKG/DEBIAN" "$PKG/usr/bin" "$PKG/etc/systemd/system"
install -m 0755 "$SRC" "$PKG/usr/bin/mijia-api-app"
cat > "$PKG/DEBIAN/control" <<EOF
Package: mijiaapiapp
Version: $VERSION
Section: utils
Priority: optional
Architecture: $DEB_ARCH
Maintainer: MijiaApiApp <i@do1e.cn>
Description: Cross-platform HTTP API service for mijia-api
 Exposes a local REST API to control Xiaomi Mijia devices.
 Installs a systemd service listening on 127.0.0.1:8787.
EOF
cat > "$PKG/etc/systemd/system/mijia-api-app.service" <<EOF
[Unit]
Description=MijiaApiApp - Mijia HTTP API
After=network-online.target
Wants=network-online.target

[Service]
Type=simple
ExecStart=/usr/bin/mijia-api-app serve
Restart=on-failure
RestartSec=5

[Install]
WantedBy=multi-user.target
EOF
cat > "$PKG/DEBIAN/postinst" <<'EOF'
#!/bin/sh
set -e
systemctl daemon-reload || true
systemctl enable mijia-api-app || true
systemctl start mijia-api-app || true
exit 0
EOF
chmod 0755 "$PKG/DEBIAN/postinst"
dpkg-deb --build "$PKG" "$OUT/mijiaapiapp_${VERSION}_${DEB_ARCH}.deb"

echo "[4/4] 生成 AppImage ..."
APPDIR="$OUT/MijiaApiApp.AppDir"
rm -rf "$APPDIR"
mkdir -p "$APPDIR/usr/bin"
cp "$SRC" "$APPDIR/usr/bin/mijia-api-app"
cat > "$APPDIR/AppRun" <<'EOF'
#!/bin/sh
exec "$APPDIR/usr/bin/mijia-api-app" serve "$@"
EOF
chmod +x "$APPDIR/AppRun"
cat > "$APPDIR/mijia-api-app.desktop" <<'EOF'
[Desktop Entry]
Name=MijiaApiApp
Exec=mijia-api-app serve
Type=Application
Categories=Utility;
EOF
cp "$APPDIR/mijia-api-app.desktop" "$APPDIR/.DirIcon" 2>/dev/null || true
if command -v appimagetool >/dev/null 2>&1; then
  appimagetool "$APPDIR" "$OUT/MijiaApiApp-${VERSION}-${APPIMAGE_ARCH}.AppImage"
else
  echo "跳过 AppImage（未安装 appimagetool）。可下载后放入 PATH 重新运行。"
fi

echo "完成：$OUT"
ls -lh "$OUT"
