#!/bin/bash
set -euo pipefail
export DEBIAN_FRONTEND=noninteractive
key=/usr/share/keyrings/aicage-microsoft.gpg
curl -fsSL --retry 3 https://packages.microsoft.com/keys/microsoft.asc | gpg --batch --yes --dearmor -o "$key"
chmod 644 "$key"
cat > /etc/apt/sources.list.d/vscode.sources <<REPO
Types: deb
URIs: https://packages.microsoft.com/repos/code
Suites: stable
Components: main
Architectures: $(dpkg --print-architecture)
Signed-By: $key
REPO
echo 'code code/add-microsoft-repo boolean false' | debconf-set-selections
apt-get -o Acquire::Retries=3 update
apt-get -o Acquire::Retries=3 install -y --no-install-recommends code
dpkg-query -W code
test -x /usr/bin/code
