ARG DESKTOP_IMAGE
FROM ${DESKTOP_IMAGE} AS graphics
ARG SOFTWARE=base
COPY --chmod=755 root/usr/local/bin/aicage-browser root/usr/local/bin/aicage-webgl root/usr/local/bin/aicage-launchers /usr/local/bin/
COPY root/usr/local/sbin/aicage-browser-launchers /usr/local/sbin/
COPY root/usr/local/share/aicage/layout.py /usr/local/share/aicage/layout.py
COPY install-web.sh /usr/local/sbin/aicage-web
RUN bash /usr/local/sbin/aicage-web "$SOFTWARE"

FROM graphics AS native
COPY install-chrome.sh /usr/local/sbin/aicage-install-chrome
COPY install-vscode.sh /usr/local/sbin/aicage-install-vscode
COPY install-native.sh /usr/local/sbin/aicage-install-native
RUN bash /usr/local/sbin/aicage-install-native "$SOFTWARE"
LABEL io.aicage.distribution="native"
