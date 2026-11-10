#!/bin/bash
# One-click installer for yoraito-model-diff
# Usage: curl -sSL https://raw.githubusercontent.com/YoraitoAI/yoraito-model-diff/main/install.sh | bash

set -e

INSTALL_DIR="$HOME/.yoraito-model-diff"
PYTHON=""

# Find Python
for cmd in python3.11 python3.10 python3.9 python3; do
    if command -v "$cmd" &>/dev/null; then
        PYTHON="$cmd"
        break
    fi
done

if [ -z "$PYTHON" ]; then
    echo "Python 3.9+ is required. Please install Python first."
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
"$INSTALL_DIR/venv/bin/pip" install yoraito-model-diff[all]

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
