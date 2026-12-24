#!/bin/sh
set -eu
url=http://$(docker compose port "${AC_PORT_SERVICE:-desktop}" 3000)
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
docker compose exec -T -u abc desktop bash -se <<'CHECK'
export HOME=/config
if command -v google-chrome-stable >/dev/null; then
    google-chrome-stable --version
    code --version | head -1
else
    chromium --version
    test -s /usr/local/share/aicage/code.desktop
fi
test -x /usr/bin/xfce4-terminal
test -s /usr/local/share/aicage/packages.tsv
pgrep -x xfdesktop >/dev/null
pgrep -x xfce4-panel >/dev/null
test -z "$(cat /proc/net/if_inet6)"
if [[ $DNS_IPV4_ONLY == true && -z ${AC_DNS:-} ]]; then
    python3 - <<'DNS'
import socket,struct
# Resolve the Compose service on the local Docker network. No external lookup.
with socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as sock:
    sock.settimeout(5)
    for query in (1,28):
        msg=struct.pack('!6H',123,256,1,0,0,0)+b'\x07desktop\x00'+struct.pack('!HH',query,1)
        sock.sendto(msg,('127.0.0.1',53))
        answer=sock.recv(4096)
        ident,flags,_,count,_,_=struct.unpack('!6H',answer[:12])
        if ident!=123 or flags&15 or (query==1 and not count) or (query==28 and count):
            raise SystemExit('Unexpected Docker DNS answer: %s/%s/%s'%(query,flags&15,count))
print('Docker DNS A/AAAA OK')
DNS
fi
CHECK
