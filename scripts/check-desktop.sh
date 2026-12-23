#!/bin/sh
set -eu
url=http://$(docker compose port desktop 3000)
curl -fsS "$url/" | grep -o "devicePixelRatio[^<]*"
docker compose exec -T -u abc desktop bash -se <<'CHECK'
set -o pipefail
for f in sans-serif serif monospace; do
    fc-match -f '%{family}\n' "$f:lang=zh-cn" | grep 'CJK SC'
done
fc-match -f '%{family}\n' 'Noto Color Emoji' | grep Emoji
grep -h '"aicage"' /usr/lib/*/gtk-3.0/3.0.0/immodules.cache
pid=$(pgrep -xo xfce4-session)
session() { tr '\0' '\n' < "/proc/$pid/environ"; }
session | grep -E '^(GTK_IM_MODULE|GDK_SCALE|QT_SCALE_FACTOR|INPUT_MODE)='
export XAUTHORITY="$(session | sed -n 's/^XAUTHORITY=//p')"
export DISPLAY="$(session | sed -n 's/^DISPLAY=//p')"
export DBUS_SESSION_BUS_ADDRESS="$(session | sed -n 's/^DBUS_SESSION_BUS_ADDRESS=//p')"
xrandr --current | grep 'current'
test "$(xfconf-query -c xsettings -p /Gdk/WindowScalingFactor)" = "$DESKTOP_SCALE"
test "$(xfconf-query -c xsettings -p /Xft/DPI)" = 96
test "$(xfconf-query -c xsettings -p /Gtk/CursorThemeSize)" = "$((24*DESKTOP_SCALE))"
if [[ $INPUT_MODE == fcitx5 ]]; then
    pgrep -x fcitx5 >/dev/null
    fcitx5-remote -n
elif [[ $INPUT_SYNC == true ]]; then
    session | grep -qx GTK_IM_MODULE=aicage
    if pgrep -x fcitx5 >/dev/null; then exit 1; fi
fi
echo "XFCE settings OK; test browser clipboard and macOS IME separately."
CHECK
docker compose exec -T desktop bash -se <<'CHECK'
test -s /etc/machine-id
grep -qxE '[0-9a-f]{32}' /etc/machine-id
cmp -s /etc/machine-id /var/lib/aicage/machine-id
cmp -s /etc/machine-id /var/lib/dbus/machine-id
test "$(locale charmap)" = UTF-8
test -e "/usr/share/zoneinfo/$TZ"
printf 'hostname=%s TZ=%s LANG=%s machine-id=OK\n' "$(hostname)" "$TZ" "$LANG"
if [[ $DNS_IPV4_ONLY == true ]]; then
    pgrep -x dnsmasq >/dev/null
    grep -qx 'nameserver 127.0.0.1' /etc/resolv.conf
fi
test -f /usr/local/bin/aicage-fileboard
grep -q 'function forwardPaste' "$SELKIES_WEB_ROOT/selkies-core.js"
printf 'DNS IPv4=%s clipboard=%s images=%s transfers=%s\n' "$DNS_IPV4_ONLY" "$SELKIES_ENABLE_CLIPBOARD" "$SELKIES_ENABLE_BINARY_CLIPBOARD" "$SELKIES_FILE_TRANSFERS"
CHECK
