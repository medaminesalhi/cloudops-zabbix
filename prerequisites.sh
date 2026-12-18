#!/usr/bin/env bash
# Installation facultative des outils hôte. Ne remplace pas une installation existante de VirtualBox ou Vagrant.
set -euo pipefail
source /etc/os-release
[[ $ID == ubuntu && $VERSION_ID == 24.04 && $(uname -m) == x86_64 ]] || { echo 'Script prévu pour Ubuntu 24.04 amd64'; exit 1; }
sudo apt-get update
sudo apt-get install -y ansible-core openssh-client curl ca-certificates gnupg openssl unzip
if ! command -v VBoxManage >/dev/null; then
  sudo apt-get install -y virtualbox virtualbox-dkms "linux-headers-$(uname -r)"
fi
if ! command -v vagrant >/dev/null; then
  tmp=$(mktemp -d)
  trap 'rm -rf "$tmp"' EXIT
  curl -fsSL https://apt.releases.hashicorp.com/gpg -o "$tmp/key"
  gpg --dearmor -o "$tmp/hashicorp.gpg" "$tmp/key"
  sudo install -m 0644 "$tmp/hashicorp.gpg" /usr/share/keyrings/cloudops-hashicorp.gpg
  echo 'deb [arch=amd64 signed-by=/usr/share/keyrings/cloudops-hashicorp.gpg] https://apt.releases.hashicorp.com noble main' | sudo tee /etc/apt/sources.list.d/cloudops-hashicorp.list
  sudo apt-get update
  sudo apt-get install -y vagrant
fi
VBoxManage --version
vagrant --version
ansible-playbook --version
