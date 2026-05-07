#!/bin/bash
# Free-Code One-Command Installer
# Usage: curl -fsSL https://raw.githubusercontent.com/Alishahryar1/free-code/main/setup.sh | bash
# Or:    git clone https://github.com/Alishahryar1/free-code.git ~/free-code && cd ~/free-code && bash setup.sh

set -euo pipefail

BOLD="\033[1m"
GREEN="\033[32m"
CYAN="\033[36m"
DIM="\033[2m"
RESET="\033[0m"

INSTALL_DIR="${HOME}/free-code"

echo -e "${BOLD}${CYAN}"
echo "╔══════════════════════════════════════╗"
echo "║     Free-Code One-Command Setup      ║"
echo "║   Free Claude Code in 60 seconds     ║"
echo "╚══════════════════════════════════════╝"
echo -e "${RESET}"

# Check for uv or pip
if command -v uv &>/dev/null; then
    PKG_MGR="uv"
elif command -v pip &>/dev/null; then
    PKG_MGR="pip"
else
    echo -e "${DIM}Installing uv (fast Python package manager)...${RESET}"
    curl -LsSf https://astral.sh/uv/install.sh | sh
    export PATH="$HOME/.local/bin:$PATH"
    PKG_MGR="uv"
fi

echo -e "${GREEN}✓${RESET} Package manager: ${PKG_MGR}"

# Clone if not already in the directory
if [ ! -f "${INSTALL_DIR}/pyproject.toml" ]; then
    if [ ! -d "${INSTALL_DIR}" ]; then
        echo -e "${DIM}Cloning free-code...${RESET}"
        git clone https://github.com/Alishahryar1/free-code.git "${INSTALL_DIR}"
    fi
fi

cd "${INSTALL_DIR}"

# Install dependencies
echo -e "${DIM}Installing dependencies...${RESET}"
if [ "$PKG_MGR" = "uv" ]; then
    uv sync
else
    pip install -e .
fi

echo -e "${GREEN}✓${RESET} Dependencies installed"

# Run setup wizard
echo ""
echo -e "${BOLD}Launching setup wizard...${RESET}"
echo ""

if [ "$PKG_MGR" = "uv" ]; then
    uv run free-code-setup
else
    free-code-setup
fi

echo ""
echo -e "${BOLD}${GREEN}Setup complete!${RESET}"
echo ""
echo -e "  Start the proxy:  ${CYAN}cd ~/free-code && uv run free-code${RESET}"
echo -e "  Launch Claude:    ${CYAN}~/run-free-code.sh${RESET}"
echo ""