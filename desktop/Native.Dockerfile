ARG DESKTOP_IMAGE
FROM ${DESKTOP_IMAGE}
ARG SOFTWARE=base
COPY root/usr/local/share/aicage/layout.py /usr/local/share/aicage/layout.py
COPY install-chrome.sh /usr/local/sbin/aicage-install-chrome
COPY install-vscode.sh /usr/local/sbin/aicage-install-vscode
COPY install-native.sh /usr/local/sbin/aicage-install-native
RUN bash /usr/local/sbin/aicage-install-native "$SOFTWARE"
LABEL io.aicage.distribution="native"
