#!/bin/bash
set -euo pipefail
case "$1" in base) exit 0;; developer|ai|full) ;; *) exit 2;; esac
export DEBIAN_FRONTEND=noninteractive
arch=$(dpkg --print-architecture)
apt-get update
apt-get install -y --no-install-recommends ca-certificates curl gnupg
if [[ $1 != ai ]]; then
    apt-get install -y --no-install-recommends git openssh-client wget jq python3-pip python3-venv golang-go gopls
    apt-get install -y --no-install-recommends nodejs
    npm --version
    npm install -g --ignore-scripts pnpm@10
    python3 -m venv /opt/aicage/uv
    /opt/aicage/uv/bin/pip install --no-cache-dir uv
    ln -s /opt/aicage/uv/bin/uv /usr/local/bin/uv
    for cmd in git ssh curl wget jq node npm pnpm python3 pip3 uv go gopls; do command -v "$cmd"; done
fi
if [[ $1 != developer ]]; then
    curl -fsSL --retry 3 https://downloads.claude.ai/claude-desktop/key.asc -o /usr/share/keyrings/claude.asc
    echo "deb [arch=$arch signed-by=/usr/share/keyrings/claude.asc] https://downloads.claude.ai/claude-desktop/apt/stable stable main" > /etc/apt/sources.list.d/claude.list
    curl -fsSL --retry 3 https://us-central1-apt.pkg.dev/doc/repo-signing-key.gpg | gpg --dearmor -o /usr/share/keyrings/antigravity.gpg
    echo "deb [arch=$arch signed-by=/usr/share/keyrings/antigravity.gpg] https://us-central1-apt.pkg.dev/projects/antigravity-auto-updater-dev/ antigravity-app-debian main" > /etc/apt/sources.list.d/aicage-bootstrap.list
    apt-get update
    curl -fsSL --retry 3 "https://persistent.oaistatic.com/codex-app-prod/linux/deb/latest/chatgpt_${arch}.deb" -o /tmp/chatgpt.deb
    test "$(dpkg-deb -f /tmp/chatgpt.deb Architecture)" = "$arch"
    chat=$(dpkg-deb -f /tmp/chatgpt.deb Package)
    apt-get install -y --no-install-recommends claude-desktop antigravity-app /tmp/chatgpt.deb
    rm /tmp/chatgpt.deb /etc/apt/sources.list.d/aicage-bootstrap.list
    launcher() {
        local src
        src=$(dpkg -L "$1" | awk '/^\/usr\/share\/applications\/[^/]+\.desktop$/ && !/url-handler/ && !seen++')
        test -s "$src"
        install -m755 "$src" "/usr/local/share/aicage/$2.desktop"
    }
    launcher claude-desktop claude
    launcher "$chat" chatgpt
    launcher antigravity-app antigravity
    sed -i '0,/^Name=/{s/^Name=.*/Name=Antigravity/;}' /usr/local/share/aicage/antigravity.desktop
fi
rm -rf /var/lib/apt/lists/*
