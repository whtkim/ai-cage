#!/bin/bash
set -euo pipefail
bash /usr/local/sbin/aicage-install-chrome
# Override only the launcher label; keep the vendor's executable and desktop actions.
mkdir -p /usr/local/share/applications /usr/local/share/aicage && \
    sed -E '0,/^Name=Google Chrome$/s/^Name=Google Chrome$/Name=Chrome/; /^Name\[.*\]=Google Chrome$/d' \
    /usr/share/applications/google-chrome.desktop > /usr/local/share/applications/google-chrome.desktop && \
    sed 's|^Exec=/usr/bin/google-chrome-stable %U|Exec=/usr/bin/google-chrome-stable --no-first-run %U|' \
    /usr/local/share/applications/google-chrome.desktop > /usr/local/share/aicage/google-chrome.desktop


bash /usr/local/sbin/aicage-install-vscode
case "$1" in ai|full) bash /usr/local/sbin/aicage-software ai;; esac
rm -rf /var/lib/apt/lists/*
src=/usr/share/applications/com.microsoft.VSCode.desktop; \
    if [ ! -s "$src" ]; then src=/usr/share/applications/code.desktop; fi; \
    sed 's/^Name=Visual Studio Code$/Name=VS Code/' "$src" > /usr/local/share/aicage/code.desktop; \
    dpkg-query -W > /usr/local/share/aicage/packages.tsv
