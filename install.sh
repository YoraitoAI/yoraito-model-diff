#!/bin/bash
# One-click installer for yoraito-model-diff
# Usage: curl -sSL https://raw.githubusercontent.com/YoraitoAI/yoraito-model-diff/main/install.sh | bash

set -e

INSTALL_DIR="$HOME/.yoraito-model-diff"
PYTHON=""

# Find Python
for cmd in python3.13 python3.12 python3.11 python3 python; do
    if command -v "$cmd" &>/dev/null && "$cmd" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 11) else 1)' 2>/dev/null; then
        PYTHON="$cmd"
        break
    fi
done

if [ -z "$PYTHON" ]; then
    echo "Python 3.11+ is required. Please install Python first."
    echo "Download from: https://www.python.org/downloads/"
    exit 1
fi

echo "Using Python: $PYTHON"
echo "Installing to: $INSTALL_DIR"

# Create virtual environment
mkdir -p "$INSTALL_DIR"
$PYTHON -m venv "$INSTALL_DIR/venv"

# Install the package
"$INSTALL_DIR/venv/bin/pip" install --upgrade pip
# Not on PyPI yet: install the source archive of the main branch (no git needed).
"$INSTALL_DIR/venv/bin/pip" install "yoraito-model-diff[all] @ https://github.com/YoraitoAI/yoraito-model-diff/archive/refs/heads/main.zip"

# Create launcher script
cat > "$INSTALL_DIR/yoraito-model-diff" << 'LAUNCHER'
#!/bin/bash
DIR="$(cd "$(dirname "$0")" && pwd)"
"$DIR/venv/bin/yoraito-model-diff" "$@"
LAUNCHER
chmod +x "$INSTALL_DIR/yoraito-model-diff"

# Create web launcher
cat > "$INSTALL_DIR/yoraito-model-diff-web" << 'LAUNCHER'
#!/bin/bash
DIR="$(cd "$(dirname "$0")" && pwd)"
"$DIR/venv/bin/yoraito-model-diff-web" "$@"
LAUNCHER
chmod +x "$INSTALL_DIR/yoraito-model-diff-web"

# Add to PATH
SHELL_RC=""
if [ -f "$HOME/.zshrc" ]; then
    SHELL_RC="$HOME/.zshrc"
elif [ -f "$HOME/.bashrc" ]; then
    SHELL_RC="$HOME/.bashrc"
elif [ -f "$HOME/.bash_profile" ]; then
    SHELL_RC="$HOME/.bash_profile"
fi

if [ -n "$SHELL_RC" ]; then
    if ! grep -q "yoraito-model-diff" "$SHELL_RC"; then
        echo "" >> "$SHELL_RC"
        echo "# yoraito-model-diff" >> "$SHELL_RC"
        echo "export PATH=\"\$HOME/.yoraito-model-diff:\$PATH\"" >> "$SHELL_RC"
        echo "Added to PATH in $SHELL_RC"
    fi
fi

echo ""
echo "Installation complete!"
echo ""
echo "Usage:"
echo "  yoraito-model-diff a.xlsx b.xlsx          # CLI diff"
echo "  yoraito-model-diff-web                     # Web app (opens browser)"
echo ""
echo "Restart your terminal or run: source $SHELL_RC"
