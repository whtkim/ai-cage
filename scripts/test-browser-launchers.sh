#!/bin/bash
# Run against an existing native or public desktop image, without network access.
set -euo pipefail
cd "$(dirname "$0")/.."
docker run --rm -i --network none --entrypoint /bin/bash \
    -v "$PWD/desktop:/src:ro" "${1:?desktop image required}" -se <<'TEST'
set -o pipefail
export HOME=/tmp/browser-test
state=$HOME/.config/aicage
target=$HOME/Desktop/google-chrome.desktop
template=/usr/local/share/aicage/google-chrome.desktop
mkdir -p "$state" "$HOME/Desktop"
touch "$HOME/Desktop/other"
install -m755 /src/root/usr/local/bin/aicage-{browser,launchers} /usr/local/bin/
install /src/root/usr/local/sbin/aicage-browser-launchers /usr/local/sbin/
cp "$template" /tmp/original.desktop
if [[ -x /usr/bin/google-chrome-stable ]]; then
    bash /usr/local/sbin/aicage-browser-launchers native
    browser=/usr/bin/google-chrome-stable
else
    bash /src/install-web.sh full
    browser=/usr/bin/chromium
    grep -qx "Exec=/usr/local/bin/aicage-browser $browser --no-first-run --app=https://claude.ai/" \
        /usr/local/share/aicage/claude.desktop
fi
grep -qx "Exec=/usr/local/bin/aicage-browser $browser --no-first-run %U" "$template"
for entry in "$template" /usr/local/share/applications/*chrom*.desktop; do
    desktop-file-validate "$entry"
    grep -q '^Exec=/usr/local/bin/aicage-browser ' "$entry"
    ! grep -Eq '^Exec=.*(no-sandbox|user-data-dir|wrapped-chromium)' "$entry" || exit 1
done
[[ $(aicage-browser /bin/echo --incognito 'two words') == '--ignore-gpu-blocklist --incognito two words' ]]
[[ $(GRAPHICS_MODE=default aicage-browser /bin/echo --incognito) == '--incognito' ]]
if GRAPHICS_MODE=hardware aicage-browser /bin/true; then exit 1; fi
if SOFTWARE_RENDER_THREADS=0 aicage-browser /bin/true; then exit 1; fi
printf '%s\n' '#!/bin/sh' 'test "$LP_NUM_THREADS" = 1 && test "$LIBGL_ALWAYS_SOFTWARE" = 1' > /tmp/check-threads
chmod +x /tmp/check-threads
GRAPHICS_MODE=software SOFTWARE_RENDER_THREADS=1 aicage-browser /tmp/check-threads

touch "$state/launchers-v1"
sed 's|^Exec=/usr/local/bin/aicage-browser |Exec=|' "$template" > "$target"
aicage-launchers prepare
cmp "$template" "$target"
printf '# customized\n' >> "$target"
aicage-launchers prepare
grep -qx '# customized' "$target"
rm "$target"
aicage-launchers prepare
[[ ! -e $target ]]
ln -s /tmp/original.desktop "$target"
aicage-launchers prepare
[[ -L $target ]]
rm "$target"
touch "$state/launchers-v2"
cp /tmp/original.desktop "$target"
sha256sum "$target" | cut -d' ' -f1 > "$state/google-chrome.desktop.sha256"
aicage-launchers prepare
cmp "$template" "$target"
printf 'Browser launcher checks passed for %s\n' "$browser"
TEST
