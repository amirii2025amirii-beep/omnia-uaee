set -e
cd "$HOME/JARVIS_INFINITY/jarvis-infinity-v0.5-OMNIA"
F="$HOME/storage/shared/omnia-backup-$(date +%Y%m%d-%H%M%S).bundle"
git bundle create "$F" --all
git bundle verify "$F"
