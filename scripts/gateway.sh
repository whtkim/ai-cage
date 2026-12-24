#!/bin/sh
set -eu
ip4="$PROXY_HOST"
if [ "$ip4" = host.docker.internal ]; then
    ip4=$(awk '$2=="host.docker.internal" && $1 !~ /:/ {print $1; exit}' /etc/hosts)
elif [ "$ip4" = tailscale ]; then
    # Resolve once on the project bridge before Docker DNS is locked down.
    ip4=$(nslookup tailscale 127.0.0.11 | awk '/^Name:/{found=1} found && /^Address/{print $NF; exit}')
    echo "$ip4" | grep -Eq '^([0-9]{1,3}\.){3}[0-9]{1,3}$'
fi
test -n "$ip4"
# Scope every rule to this container network namespace. Only marked
# sing-box sockets and replies to incoming desktop connections leave eth0.
nft -f - <<EOF
table inet cage {
 chain mark_reply {
  type route hook output priority mangle; policy accept;
  ct direction reply meta mark set 77
 }
 chain lockdown {
  type filter hook output priority filter; policy drop;
  ip daddr 127.0.0.11 counter drop
  oifname "lo" accept
  oifname "tun0" accept
  ct direction reply ct state established accept
  meta mark 77 ip daddr $ip4 tcp dport $PROXY_PORT accept
  meta mark 77 ip daddr $ip4 meta l4proto udp accept
  counter drop
 }
}
EOF
ip rule add priority 90 fwmark 77 lookup main
ip rule add priority 100 lookup 107
sed "s/@UPSTREAM@/$ip4/g" /settings.json > /run/config.json
chmod 600 /run/config.json
sing-box check -c /run/config.json
while :; do
    sing-box run -c /run/config.json &
    pid=$!
    while kill -0 "$pid" 2>/dev/null && ! ip link show tun0 >/dev/null 2>&1; do sleep 0.2; done
    if ip link show tun0 >/dev/null 2>&1; then
        ip route replace default dev tun0 table 107
    fi
    wait "$pid" || true
    sleep 2
done
