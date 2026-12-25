#!/bin/bash
set -euo pipefail
if ! command -v chromium >/dev/null; then
    apt-get update
    DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends chromium
    rm -rf /var/lib/apt/lists/*
fi
bash /usr/local/sbin/aicage-browser-launchers public
launcher() {
    local target="/usr/local/share/aicage/$1.desktop"
    printf '%s\n' '[Desktop Entry]' 'Type=Application' "Name=$2" "Icon=$3" \
        "Exec=/usr/local/bin/aicage-browser /usr/bin/chromium --no-first-run $4" 'Terminal=false' > "$target"
}
launcher google-chrome Chromium chromium '%U'
launcher code 'VS Code' applications-development '--app=https://vscode.dev/'
if [[ $1 == ai || $1 == full ]]; then
    launcher claude Claude applications-internet '--app=https://claude.ai/'
    launcher chatgpt ChatGPT applications-internet '--app=https://chatgpt.com/'
    launcher antigravity Antigravity applications-development '--app=https://antigravity.google/'
fi
