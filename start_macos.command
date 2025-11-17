#!/bin/bash

# Excel-SQLite Web Application - macOS Launcher
# Auto-detects and installs dependencies

cd "$(dirname "$0")"

clear
echo "=========================================="
echo "   Excel-SQLite Web Application"
echo "   macOS Launcher"
echo "=========================================="
echo ""

# Color codes
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

# Check Python 3
echo -e "${BLUE}[1/5]${NC} Checking Python 3..."
if ! command -v python3 &> /dev/null; then
    echo -e "${RED}✗ Python 3 not found${NC}"
    echo "Please install Python 3.7+ from https://www.python.org/downloads/"
    echo "Or use Homebrew: brew install python3"
    read -p "Press Enter to exit..."
    exit 1
fi

PYTHON_VERSION=$(python3 --version 2>&1 | cut -d' ' -f2)
echo -e "${GREEN}✓ Python ${PYTHON_VERSION}${NC}"

# Check pip
echo -e "${BLUE}[2/5]${NC} Checking pip..."
if ! python3 -m pip --version &> /dev/null; then
    echo -e "${RED}✗ pip not found${NC}"
    echo "Installing pip..."
    python3 -m ensurepip --upgrade
fi
echo -e "${GREEN}✓ pip ready${NC}"

# Install production dependencies
echo -e "${BLUE}[3/5]${NC} Installing production dependencies..."
PACKAGES=("flask" "pandas" "openpyxl" "xlrd" "requests")

for package in "${PACKAGES[@]}"; do
    if ! python3 -c "import ${package}" 2>/dev/null; then
        echo -e "${YELLOW}  Installing ${package}...${NC}"
        python3 -m pip install "$package" --quiet
        if [ $? -eq 0 ]; then
            echo -e "${GREEN}  ✓ ${package} installed${NC}"
        else
            echo -e "${RED}  ✗ Failed to install ${package}${NC}"
            read -p "Press Enter to exit..."
            exit 1
        fi
    else
        echo -e "${GREEN}  ✓ ${package} already installed${NC}"
    fi
done

# Create required directories
echo -e "${BLUE}[4/5]${NC} Setting up directories..."
mkdir -p databases uploads
echo -e "${GREEN}✓ Directories ready${NC}"

# Start application
echo -e "${BLUE}[5/5]${NC} Starting application..."
echo ""
echo -e "${GREEN}=========================================="
echo "   Application is running!"
echo "=========================================="
echo ""
echo -e "Open your browser and visit:"
echo -e "${YELLOW}http://127.0.0.1:5001${NC}"
echo ""
echo "Press Ctrl+C to stop the server"
echo -e "==========================================${NC}"
echo ""

# Start Flask app in background
python3 app.py &
APP_PID=$!

# Wait for application to be ready
echo -e "${BLUE}Waiting for application to start...${NC}"
MAX_WAIT=30
WAIT_COUNT=0
APP_URL="http://127.0.0.1:5001"

while [ $WAIT_COUNT -lt $MAX_WAIT ]; do
    if curl -s -o /dev/null -w "%{http_code}" "$APP_URL" 2>/dev/null | grep -q "200\|302\|404"; then
        echo -e "${GREEN}✓ Application started successfully${NC}"
        sleep 1
        # Open browser automatically
        echo -e "${BLUE}Opening browser...${NC}"
        open "$APP_URL"
        break
    fi
    sleep 1
    WAIT_COUNT=$((WAIT_COUNT + 1))
done

if [ $WAIT_COUNT -ge $MAX_WAIT ]; then
    echo -e "${YELLOW}⚠ Application may not have started properly${NC}"
    echo -e "${YELLOW}Please check http://127.0.0.1:5001 manually${NC}"
fi

# Wait for the Flask app process
wait $APP_PID
EXIT_CODE=$?

if [ $EXIT_CODE -ne 0 ]; then
    echo ""
    echo -e "${RED}✗ Application stopped with error${NC}"
    echo "Please check the error messages above"
    read -p "Press Enter to exit..."
    exit 1
fi
