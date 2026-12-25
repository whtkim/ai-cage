#!/bin/bash
set -euo pipefail
bash /usr/local/sbin/aicage-install-chrome
bash /usr/local/sbin/aicage-browser-launchers native

bash /usr/local/sbin/aicage-install-vscode
case "$1" in ai|full) bash /usr/local/sbin/aicage-software ai;; esac
rm -rf /var/lib/apt/lists/*
src=/usr/share/applications/com.microsoft.VSCode.desktop; \
    if [ ! -s "$src" ]; then src=/usr/share/applications/code.desktop; fi; \
    sed 's/^Name=Visual Studio Code$/Name=VS Code/' "$src" > /usr/local/share/aicage/code.desktop; \
    dpkg-query -W > /usr/local/share/aicage/packages.tsv
