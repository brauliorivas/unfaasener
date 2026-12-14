#!/usr/bin/env bash
set -euo pipefail

usage="Usage: $0 [--host-key FILE] [--monitor-key FILE] [--scheduler-key FILE] [--project ID]"
if [[ ${1:-} == --help ]]; then
    echo "$usage"
    exit 0
fi
host_key=
monitor_key=
scheduler_key=
project=serverless-research-espol

while [[ $# -gt 0 ]]; do
    if [[ $# -lt 2 ]]; then echo "$usage"; exit 1; fi
    case "$1" in
        --host-key) host_key=$2 ;;
        --monitor-key) monitor_key=$2 ;;
        --scheduler-key) scheduler_key=$2 ;;
        --project) project=$2 ;;
        *) echo "$usage"; exit 1 ;;
    esac
    shift 2
done

if [[ ! "$project" =~ ^[a-z][a-z0-9-]{4,61}[a-z0-9]$ ]]; then
    echo 'Invalid project ID.' >&2
    exit 1
fi

script_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"

copy_key() {
    local destination="$script_dir/$2"
    if [[ -f "$destination" ]]; then return; fi
    if [[ -z "$1" || ! -f "$1" ]]; then
        echo "Missing $2: supply its key argument." >&2
        exit 1
    fi
    install -m 600 -- "$1" "$destination"
}
copy_key "$host_key" host-agents/execution-agent/vmExeModule.json
copy_key "$monitor_key" scheduler/key/monitoringKey.json
copy_key "$scheduler_key" scheduler/key/schedulerKey.json

cd -- "$script_dir"
export PATH="$HOME/.juliaup/bin:$HOME/google-cloud-sdk/bin:$PATH"
sudo apt-get update
sudo apt-get install -y git curl ca-certificates gnupg build-essential

. /etc/os-release

sudo apt-get install -y software-properties-common

case "$VERSION_ID" in
    22.04)
        sudo add-apt-repository -y ppa:deadsnakes/ppa
        ;;
    24.04)
        sudo add-apt-repository -y universe
        ;;
    *)
        echo "Unsupported Ubuntu version: $VERSION_ID" >&2
        exit 1
        ;;
esac

sudo apt-get update
sudo apt-get install -y python3.12 python3.12-venv

if ! command -v gcloud >/dev/null; then
    curl -fsSL https://packages.cloud.google.com/apt/doc/apt-key.gpg |
        sudo gpg --batch --yes --dearmor -o /usr/share/keyrings/cloud.google.gpg
    echo 'deb [signed-by=/usr/share/keyrings/cloud.google.gpg] https://packages.cloud.google.com/apt cloud-sdk main' |
        sudo tee /etc/apt/sources.list.d/google-cloud-sdk.list >/dev/null
    sudo apt-get update
    sudo apt-get install -y google-cloud-cli
fi

if ! command -v julia >/dev/null; then
    curl -fsSL https://install.julialang.org | sh -s -- --yes
fi

# The CLI uses your user login; the Python agents use their separate JSON keys.
gcloud auth login --no-launch-browser
gcloud config set project "$project"
sed -i "s/^projectid *=.*/projectid = $project/" project-config.ini
if [[ ! -x venv/bin/pip ]]; then
    python3.12 -m venv venv
fi
source venv/bin/activate
bash -e setup.sh
bash -e build.sh
sudo systemctl enable --now docker

echo 'Setup complete. See the README for routing setup and initialDeploy.sh.'
