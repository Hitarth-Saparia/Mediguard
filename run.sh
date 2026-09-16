#!/usr/bin/env bash

# ==============================================================================
# MediGuard AI — Unified Startup Script
# Starts both the Flask Backend and Frontend HTTP Server with one command.
# ==============================================================================

set -e

# Resolve project root directory
ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$ROOT_DIR"

BACKEND_PORT=5001
FRONTEND_PORT=5500

# Color formatting
GREEN='\033[0;32m'
BLUE='\033[0;34m'
YELLOW='\033[1;33m'
RED='\033[0;31m'
BOLD='\033[1m'
NC='\033[0m' # No Color

echo -e "${BLUE}${BOLD}"
echo "========================================================"
echo "           🏥 Starting MediGuard AI Platform            "
echo "========================================================"
echo -e "${NC}"

# 1. Clean up any existing processes on target ports
cleanup_ports() {
  for port in "$BACKEND_PORT" "$FRONTEND_PORT"; do
    PID=$(lsof -ti :"$port" 2>/dev/null || true)
    if [ -n "$PID" ]; then
      echo -e "${YELLOW}Port $port is currently in use by PID $PID. Freeing port...${NC}"
      kill -9 $PID 2>/dev/null || true
    fi
  done
}
cleanup_ports

# 2. Check for backend environment file
if [ ! -f "$ROOT_DIR/backend/.env" ]; then
  if [ -f "$ROOT_DIR/backend/.env.example" ]; then
    echo -e "${YELLOW}⚠️  No backend/.env found. Creating one from backend/.env.example...${NC}"
    cp "$ROOT_DIR/backend/.env.example" "$ROOT_DIR/backend/.env"
    echo -e "${YELLOW}Please review and update backend/.env with your MySQL/API credentials.${NC}"
  else
    echo -e "${RED}⚠️  No backend/.env or .env.example found.${NC}"
  fi
fi

# 3. Detect Python interpreter (prefer backend/.venv)
if [ -f "$ROOT_DIR/backend/.venv/bin/python" ]; then
  PYTHON_CMD="$ROOT_DIR/backend/.venv/bin/python"
  echo -e "${GREEN}✓ Using virtual environment:${NC} backend/.venv"
elif command -v python3 &>/dev/null; then
  PYTHON_CMD="python3"
  echo -e "${GREEN}✓ Using system Python:${NC} $(which python3)"
else
  echo -e "${RED}❌ Error: Python 3 is required but not installed.${NC}"
  exit 1
fi

# Process cleanup handler on exit/Ctrl+C
BACKEND_PID=""
FRONTEND_PID=""

cleanup() {
  echo -e "\n${YELLOW}Shutting down MediGuard AI services...${NC}"
  if [ -n "$FRONTEND_PID" ]; then
    kill "$FRONTEND_PID" 2>/dev/null || true
  fi
  if [ -n "$BACKEND_PID" ]; then
    kill "$BACKEND_PID" 2>/dev/null || true
  fi
  echo -e "${GREEN}All services stopped successfully. Goodbye!${NC}"
}
trap cleanup EXIT INT TERM

# 4. Start Flask Backend
echo -e "\n${BLUE}🚀 Starting Backend API on http://localhost:${BACKEND_PORT}...${NC}"
cd "$ROOT_DIR/backend"
"$PYTHON_CMD" app.py &
BACKEND_PID=$!
cd "$ROOT_DIR"

# Wait 1.5 seconds to ensure backend starts
sleep 1.5

if ! kill -0 "$BACKEND_PID" 2>/dev/null; then
  echo -e "${RED}❌ Backend failed to start. Check your database configuration in backend/.env.${NC}"
  exit 1
fi
echo -e "${GREEN}✓ Backend running at http://localhost:${BACKEND_PORT}/api${NC}"

# 5. Start Frontend HTTP Server
echo -e "\n${BLUE}🌐 Starting Frontend on http://localhost:${FRONTEND_PORT}...${NC}"
cd "$ROOT_DIR/frontend"
"$PYTHON_CMD" -m http.server "$FRONTEND_PORT" &
FRONTEND_PID=$!
cd "$ROOT_DIR"

sleep 1

if ! kill -0 "$FRONTEND_PID" 2>/dev/null; then
  echo -e "${RED}❌ Frontend HTTP server failed to start.${NC}"
  exit 1
fi
echo -e "${GREEN}✓ Frontend running at http://localhost:${FRONTEND_PORT}${NC}"

# 6. Auto-open browser
FRONTEND_URL="http://localhost:${FRONTEND_PORT}/index.html"
echo -e "\n${GREEN}${BOLD}========================================================${NC}"
echo -e "${GREEN}${BOLD}  MediGuard is up and running!                          ${NC}"
echo -e "  • Frontend UI: ${BOLD}${FRONTEND_URL}${NC}"
echo -e "  • Backend API: ${BOLD}http://localhost:${BACKEND_PORT}/api${NC}"
echo -e "  Press ${RED}Ctrl+C${NC} anytime to stop all servers."
echo -e "${GREEN}${BOLD}========================================================${NC}\n"

if [[ "$OSTYPE" == "darwin"* ]]; then
  open "$FRONTEND_URL" 2>/dev/null || true
elif [[ "$OSTYPE" == "linux-gnu"* ]] && command -v xdg-open &>/dev/null; then
  xdg-open "$FRONTEND_URL" 2>/dev/null || true
fi

# Wait for background processes
wait "$BACKEND_PID" "$FRONTEND_PID"
