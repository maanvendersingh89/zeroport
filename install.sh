#!/bin/zsh
set -e

APP_DIR="${0:A:h}"
export PATH="/opt/homebrew/bin:/usr/local/bin:$HOME/.local/bin:$PATH"

# 1. Install Homebrew if not available
if ! command -v brew >/dev/null 2>&1; then
  echo "Homebrew not found. Installing Homebrew..."
  NONINTERACTIVE=1 /bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)"
  if [ -x /opt/homebrew/bin/brew ]; then
    eval "$(/opt/homebrew/bin/brew shellenv)"
  elif [ -x /usr/local/bin/brew ]; then
    eval "$(/usr/local/bin/brew shellenv)"
  fi
fi

# 2. Install Python 3 (with tkinter) if not available
if ! command -v python3 >/dev/null 2>&1 || ! python3 -c "import tkinter" >/dev/null 2>&1; then
  echo "Python 3 (with tkinter) not found. Installing via Homebrew..."
  brew install python python-tk
fi

# 3. Install Caddy and Cloudflared
echo "Installing Caddy and Cloudflared..."
python3 "$APP_DIR/app.py" install all || brew install caddy cloudflared

if [ "$1" = "--install-only" ]; then
  echo "Installation complete."
  exit 0
fi

# 4. Launch Host Manager
exec python3 "$APP_DIR/app.py"

