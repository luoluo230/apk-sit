#!/usr/bin/env bash
# One entry for macOS and Linux. No shell profile, root privileges or global pip required.
set -euo pipefail
umask 077
root="$(cd "$(dirname "$0")" && pwd -P)"
entry="$root/scripts/deploy_web.py"
[[ -f "$entry" ]] || { echo "请从完整的源码目录运行" >&2; exit 1; }
cache="${XDG_DATA_HOME:-$HOME/.local/share}/ApkSite/bootstrap"
export UV_PYTHON_INSTALL_DIR="$cache/python"
usable() {
    "$1" -I -c 'import sys, ensurepip, venv; sys.exit(not (3,11) <= sys.version_info[:2] <= (3,14))' >/dev/null 2>&1
}
candidates=("$cache"/python/cpython-3.12.*/bin/python3)
if [[ "${APK_SITE_MANAGED_PYTHON:-0}" != 1 ]]; then
    candidates+=(python3.11 python3.12 python3.13 python3.14 python3)
fi
for exe in "${candidates[@]}"; do
    command -v "$exe" >/dev/null 2>&1 || continue
    if [[ "$OSTYPE" == darwin* && "$(command -v "$exe")" == /usr/bin/python3 ]] && ! xcode-select -p >/dev/null 2>&1; then
        continue
    fi
    if usable "$exe"; then
        exec "$exe" -I -X utf8 "$entry" "$@"
    fi
done
for arg in "$@"; do
    case "$arg" in
        status|stop|check|logs|autostart|disable-autostart|--wheelhouse*|-h|--help)
            echo '需要带 venv 的 Python 3.11–3.14，当前操作不会自动联网安装。' >&2
            exit 1 ;;
    esac
done

# Verify the pinned uv archive against the upstream release digests before execution.
case "$(uname -m)" in
    arm64|aarch64) cpu=aarch64 ;;
    x86_64|amd64) cpu=x86_64 ;;
    *) echo '请手动安装 Python 3.12' >&2; exit 1 ;;
esac
case "$(uname -s)" in
    Darwin) platform=apple-darwin ;;
    Linux) platform=unknown-linux-gnu
        if ldd --version 2>&1 | grep -qi musl; then platform=unknown-linux-musl; fi ;;
    *) echo '该脚本仅支持 macOS 和 Linux' >&2; exit 1 ;;
esac
target="uv-$cpu-$platform"
case "$target" in
    uv-aarch64-apple-darwin) digest=ae738b5661a900579ec621d3918c0ef17bdec0da2a8a6d8b161137cd15f25414 ;;
    uv-x86_64-apple-darwin) digest=17443e293f2ae407bb2d8d34b875ebfe0ae01cf1296de5647e69e7b2e2b428f0 ;;
    uv-aarch64-unknown-linux-gnu) digest=0ed7d20f49f6b9b60d45fdfcac28f3ac01a671a6ef08672401ed2833423fea2a ;;
    uv-x86_64-unknown-linux-gnu) digest=ec72570c9d1f33021aa80b176d7baba390de2cfeb1abcbefca346d563bf17484 ;;
    uv-aarch64-unknown-linux-musl) digest=55bd1c1c10ec8b95a8c184f5e18b566703c6ab105f0fc118aaa4d748aabf28e4 ;;
    uv-x86_64-unknown-linux-musl) digest=adccf40b5d1939a5e0093081ec2307ea24235adf7c2d96b122c561fa37711c46 ;;
esac
mkdir -p "$cache"
temp="$(mktemp -d "$cache/download.XXXXXX")"
trap 'rm -f "$temp/uv.tgz" "$temp/uv"; rmdir "$temp"' EXIT
echo '正在安装当前用户专用的 Python 3.12 …'
curl --proto '=https' --proto-redir '=https' -fsSL --retry 2 \
    "https://github.com/astral-sh/uv/releases/download/0.10.12/$target.tar.gz" -o "$temp/uv.tgz"
if command -v sha256sum >/dev/null; then
    hash="$(sha256sum "$temp/uv.tgz")"
else
    hash="$(shasum -a 256 "$temp/uv.tgz")"
fi
[[ "${hash%% *}" == "$digest" ]] || { echo '安装包校验失败' >&2; exit 1; }
tar -xOf "$temp/uv.tgz" "$target/uv" > "$temp/uv"
chmod 700 "$temp/uv"
"$temp/uv" python install 3.12 --no-bin
exe="$("$temp/uv" python find --managed-python 3.12)"
usable "$exe" || { echo 'Python 环境不可用' >&2; exit 1; }
"$exe" -I -X utf8 "$entry" "$@"
