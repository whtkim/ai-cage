ARG BASE_IMAGE=lscr.io/linuxserver/webtop:debian-xfce@sha256:d4b36ba29240d24191821d9a45adb44dbed7a6130df3c7a599b38c729adb07a5
FROM ${BASE_IMAGE} AS builder
RUN apt-get -o Acquire::Retries=3 update && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends gcc libc6-dev pkg-config libgtk-3-dev libx11-dev
COPY input-sync/ /src/
RUN gcc -Wall -O2 -shared -fPIC /src/im-aicage.c -o /im-aicage.so $(pkg-config --libs --cflags gtk+-3.0 x11)

FROM ${BASE_IMAGE}
LABEL org.opencontainers.image.title="AICage Desktop"
RUN apt-get -o Acquire::Retries=3 update && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
    fonts-noto-cjk fonts-noto-core fonts-noto-color-emoji fontconfig \
    fcitx5 fcitx5-chinese-addons fcitx5-frontend-gtk3 fcitx5-frontend-gtk4 \
    fcitx5-frontend-qt5 fcitx5-config-qt mousepad x11-utils xclip \
    && rm -rf /var/lib/apt/lists/*
# Webtop may prune CJK files while retaining dpkg's installed flag.
RUN set -e; if [ -f /etc/dpkg/dpkg.cfg.d/selkies-fonts ]; then sed -i '/^path-exclude=.*Noto.*CJK/d' /etc/dpkg/dpkg.cfg.d/selkies-fonts; fi; \
    if ! test -s /usr/share/fonts/opentype/noto/NotoSerifCJK-Regular.ttc; then \
    apt-get -o Acquire::Retries=3 update && apt-get install -y --reinstall fonts-noto-cjk && rm -rf /var/lib/apt/lists/*; fi; \
    test -s /usr/share/fonts/opentype/noto/NotoSerifCJK-Regular.ttc
COPY --from=builder /im-aicage.so /tmp/
RUN set -eu; query=$(find /usr/lib -name gtk-query-immodules-3.0 -type f | head -1); \
    test -x "$query"; install -m644 /tmp/im-aicage.so "$(ls -d /usr/lib/*/gtk-3.0/3.0.0 | head -1)/immodules/"; \
    "$query" --update-cache; grep -q '"aicage"' "$(ls -d /usr/lib/*/gtk-3.0/3.0.0 | head -1)/immodules.cache"; \
    rm /tmp/im-aicage.so; mv /defaults/startwm.sh /defaults/aicage-base.sh
RUN sed -i 's|http://deb.debian.org/debian |https://ftp.debian.org/debian |g' /etc/apt/sources.list
RUN printf 'Acquire::ForceIPv4 "true";\nAcquire::Retries "4";\n' > /etc/apt/apt.conf.d/90-aicage-ipv4
COPY install-chrome.sh /usr/local/sbin/aicage-install-chrome
RUN bash /usr/local/sbin/aicage-install-chrome && rm -rf /var/lib/apt/lists/*

# Override only the launcher label; keep the vendor's executable and desktop actions.
RUN mkdir -p /usr/local/share/applications /usr/local/share/aicage && \
    sed -E '0,/^Name=Google Chrome$/s/^Name=Google Chrome$/Name=Chrome/; /^Name\[.*\]=Google Chrome$/d' \
    /usr/share/applications/google-chrome.desktop > /usr/local/share/applications/google-chrome.desktop && \
    sed 's|^Exec=/usr/bin/google-chrome-stable %U|Exec=/usr/bin/google-chrome-stable --no-first-run %U|' \
    /usr/local/share/applications/google-chrome.desktop > /usr/local/share/aicage/google-chrome.desktop

COPY install-vscode.sh /usr/local/sbin/aicage-install-vscode
RUN bash /usr/local/sbin/aicage-install-vscode && rm -rf /var/lib/apt/lists/*


# Locale data and a loopback-only DNS forwarder for the desktop.
RUN set -e; for host in ftp.debian.org deb.debian.org mirrors.kernel.org; do \
    sed -i -E "s|https://[^/]+/debian |https://$host/debian |g" /etc/apt/sources.list; \
    apt-get update && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends dnsmasq-base && break; \
    done; test -x /usr/sbin/dnsmasq \
    && rm -rf /var/lib/apt/lists/* && localedef -i zh_CN -f UTF-8 zh_CN.UTF-8
COPY --chmod=755 runtime/system-init /custom-cont-init.d/20-aicage-system
COPY --chmod=755 runtime/dns /etc/s6-overlay/s6-rc.d/svc-aicage-dns/run
RUN set -eu; cd /etc/s6-overlay/s6-rc.d; mkdir -p svc-aicage-dns/dependencies.d /var/lib/aicage; \
    echo longrun >svc-aicage-dns/type; touch svc-aicage-dns/dependencies.d/init-services user/contents.d/svc-aicage-dns; \
    rm -f /etc/machine-id /var/lib/dbus/machine-id; touch /etc/machine-id

COPY root/ /
RUN set -eu; rm -f /etc/xdg/autostart/org.fcitx.Fcitx5.desktop; fc-cache -f && chmod +x /defaults/startwm.sh /usr/local/bin/aicage-* && \
    for s in 1 2; do dir=/opt/aicage/web-$s; mkdir -p "$dir"; \
    cp -al /usr/share/selkies/web/. "$dir/"; unlink "$dir/index.html"; \
    sed "s|<head>|<head><script>Object.defineProperty(window,'devicePixelRatio',{configurable:true,value:$s})</script>|" /usr/share/selkies/web/index.html > "$dir/index.html"; \
    grep -q devicePixelRatio "$dir/index.html" || exit 1; done

COPY runtime/paste.js runtime/transfers.js runtime/patch-client.py /tmp/
RUN python3 /tmp/patch-client.py && rm /tmp/paste.js /tmp/transfers.js /tmp/patch-client.py
COPY runtime/fileboard.py /usr/local/bin/aicage-fileboard

ARG SOFTWARE=base
COPY install-software.sh /usr/local/sbin/aicage-software
RUN case "$SOFTWARE" in developer|full) bash /usr/local/sbin/aicage-software developer;; ai|base) :;; *) exit 2;; esac
RUN case "$SOFTWARE" in ai|full) bash /usr/local/sbin/aicage-software ai;; esac
LABEL io.aicage.software="$SOFTWARE"
ARG APP_VERSION=0.9.4
LABEL org.opencontainers.image.version="${APP_VERSION}"
RUN set -eu; src=/usr/share/applications/com.microsoft.VSCode.desktop; \
    if [ ! -s "$src" ]; then src=/usr/share/applications/code.desktop; fi; \
    sed 's/^Name=Visual Studio Code$/Name=VS Code/' "$src" > /usr/local/share/aicage/code.desktop; \
    dpkg-query -W > /usr/local/share/aicage/packages.tsv
