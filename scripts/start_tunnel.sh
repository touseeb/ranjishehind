#!/usr/bin/env bash
# Quick Cloudflare Tunnel to expose Ranjish-e-Hind to the internet
set -e

PORT=${1:-8000}
echo "Starting Cloudflare Tunnel pointing to http://localhost:$PORT..."
echo "Press Ctrl+C to stop the tunnel."
cloudflared tunnel --url "http://localhost:$PORT"
