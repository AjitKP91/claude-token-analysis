#!/bin/bash
# run_benchmark.sh — Convenience wrapper for the token-reduction benchmark
#
# Usage:
#   ./run_benchmark.sh              # Run all techniques
#   ./run_benchmark.sh --quick      # Quick run (1 repeat, techniques 2,5,6)
#   ./run_benchmark.sh --dry-run    # Preview without executing
#   ./run_benchmark.sh 1,3          # Run only techniques 1 and 3

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
cd "$SCRIPT_DIR"

# Colors
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[0;33m'
NC='\033[0m'

# Check prerequisites
if ! command -v claude &>/dev/null; then
    echo -e "${RED}Error: 'claude' CLI not found.${NC}"
    echo "Install Claude Code: https://docs.anthropic.com/en/docs/claude-code"
    exit 1
fi

if ! command -v python3 &>/dev/null; then
    echo -e "${RED}Error: python3 not found.${NC}"
    exit 1
fi

echo -e "${GREEN}Token Reduction Benchmark${NC}"
echo "========================="
echo ""

# Parse arguments
if [[ "${1:-}" == "--quick" ]]; then
    echo -e "${YELLOW}Quick mode: 1 repeat, techniques 2,5,6${NC}"
    python3 run.py --techniques 2,5,6 --repeats 1 --budget 2.0
elif [[ "${1:-}" == "--dry-run" ]]; then
    python3 run.py --dry-run
elif [[ "${1:-}" =~ ^[0-9,]+$ ]]; then
    python3 run.py --techniques "$1" "${@:2}"
else
    python3 run.py "$@"
fi
