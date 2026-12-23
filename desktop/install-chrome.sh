#!/bin/bash
set -euo pipefail
export DEBIAN_FRONTEND=noninteractive
arch=$(dpkg --print-architecture)
key=/usr/share/keyrings/aicage-google.gpg
curl --retry 3 -fsSL https://dl.google.com/linux/linux_signing_key.pub | gpg --batch --yes --dearmor -o "$key"
chmod 644 "$key"
printf 'deb [arch=%s signed-by=%s] https://dl.google.com/linux/chrome/deb/ stable main\n' "$arch" "$key" > /etc/apt/sources.list.d/google-chrome.list
mkdir -p /etc/default
touch /etc/default/google-chrome
grep -q '^repo_add_once=' /etc/default/google-chrome || echo 'repo_add_once="false"' >> /etc/default/google-chrome
apt-get -o Acquire::Retries=3 update
apt-get -o Acquire::Retries=3 install -y --no-install-recommends google-chrome-stable
google-chrome-stable --version
