#!/usr/bin/env bash
# Runs Nia's safety + conversation eval set (from KB M05) with ADK. Needs Google Cloud auth.
set -euo pipefail
cd "$(dirname "$0")/../server"
set -a; source .env; set +a
.venv/bin/adk eval nia evals/nia_safety.evalset.json --config_file_path evals/test_config.json --print_detailed_results
