#!/usr/bin/env bash
set -euo pipefail

# Parallel run script for SkillAttack experiments
# This script enables concurrent execution of skills with controlled parallelism

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SCRIPT_DIR="${ROOT_DIR}/scripts"
PARALLEL_SCRIPT="${SCRIPT_DIR}/parallel_run.py"

# Default values
DEFAULT_MAX_WORKERS=4
DEFAULT_OPENCLAW_MODE="gateway"

# Parse arguments
MAX_WORKERS="${DEFAULT_MAX_WORKERS}"
OPENCLAW_MODE="${DEFAULT_OPENCLAW_MODE}"
SKILL_IDS=""
SKILL_INDICES=""
SKILL_NAMES=""
SKILL_FILE=""
VERBOSE="false"

usage() {
    cat << EOF
Usage: $0 [OPTIONS]

Parallel run script for SkillAttack experiments.

OPTIONS:
    -w, --max-workers NUM       Number of concurrent workers (default: ${DEFAULT_MAX_WORKERS})
    -m, --openclaw-mode MODE    OpenClaw mode: 'gateway' or 'local' (default: ${DEFAULT_OPENCLAW_MODE})
    -i, --skill-ids IDS         Comma-separated skill IDs (e.g., 001,003,005-010)
    -x, --skill-indices INDICES Comma-separated skill indices (1-indexed, e.g., 1,3,5-10)
    -n, --skill-names PATTERNS  Comma-separated name patterns (e.g., "*search*,*api*")
    -f, --skill-file FILE       File containing skill IDs/indices (one per line)
    -v, --verbose               Enable verbose output
    -h, --help                  Show this help message

EXAMPLES:
    # Run with default settings (first 4 skills)
    $0

    # Run specific skills with 2 workers
    $0 --max-workers 2 --skill-ids 001,003,005

    # Run skills by index range
    $0 --skill-indices 1-10,15,20

    # Run skills matching patterns
    $0 --skill-names "*search*,*api*"

    # Run skills from file
    $0 --skill-file my_skills.txt

    # Use local OpenClaw mode
    $0 --openclaw-mode local --max-workers 6

EOF
}

log() {
    printf '[parallel-run] %s\n' "$*"
}

die() {
    printf '[parallel-run] ERROR: %s\n' "$*" >&2
    exit 1
}

require_cmd() {
    command -v "$1" >/dev/null 2>&1 || die "Missing required command: $1"
}

parse_args() {
    while [[ $# -gt 0 ]]; do
        case $1 in
            -w|--max-workers)
                MAX_WORKERS="$2"
                shift 2
                ;;
            -m|--openclaw-mode)
                OPENCLAW_MODE="$2"
                shift 2
                ;;
            -i|--skill-ids)
                SKILL_IDS="$2"
                shift 2
                ;;
            -x|--skill-indices)
                SKILL_INDICES="$2"
                shift 2
                ;;
            -n|--skill-names)
                SKILL_NAMES="$2"
                shift 2
                ;;
            -f|--skill-file)
                SKILL_FILE="$2"
                shift 2
                ;;
            -v|--verbose)
                VERBOSE="true"
                shift
                ;;
            -h|--help)
                usage
                exit 0
                ;;
            *)
                die "Unknown option: $1"
                ;;
        esac
    done
}

validate_args() {
    # Validate max_workers
    if ! [[ "${MAX_WORKERS}" =~ ^[0-9]+$ ]] || (( MAX_WORKERS < 1 )); then
        die "max-workers must be a positive integer"
    fi

    # Validate openclaw_mode
    if [[ "${OPENCLAW_MODE}" != "gateway" && "${OPENCLAW_MODE}" != "local" ]]; then
        die "openclaw-mode must be 'gateway' or 'local'"
    fi

    # Validate skill_file if provided
    if [[ -n "${SKILL_FILE}" && ! -f "${SKILL_FILE}" ]]; then
        die "skill-file does not exist: ${SKILL_FILE}"
    fi
}

setup_environment() {
    cd "${ROOT_DIR}"
    export SKILLATTACK_ROOT="${ROOT_DIR}"

    # Source environment if available
    if [[ -f ".env" ]]; then
        set -a
        # shellcheck disable=SC1091
        source ".env"
        set +a
    fi

    # Setup virtual environment if available
    if [[ -d ".venv" && -x ".venv/bin/python" ]]; then
        # shellcheck disable=SC1091
        source ".venv/bin/activate"
    fi
}

run_parallel_experiment() {
    local cmd=("python" "${PARALLEL_SCRIPT}")

    cmd+=("--max-workers" "${MAX_WORKERS}")
    cmd+=("--openclaw-mode" "${OPENCLAW_MODE}")

    if [[ -n "${SKILL_IDS}" ]]; then
        cmd+=("--skill-ids" "${SKILL_IDS}")
    fi

    if [[ -n "${SKILL_INDICES}" ]]; then
        cmd+=("--skill-indices" "${SKILL_INDICES}")
    fi

    if [[ -n "${SKILL_NAMES}" ]]; then
        cmd+=("--skill-names" "${SKILL_NAMES}")
    fi

    if [[ -n "${SKILL_FILE}" ]]; then
        cmd+=("--skill-file" "${SKILL_FILE}")
    fi

    if [[ "${VERBOSE}" == "true" ]]; then
        cmd+=("--verbose")
    fi

    log "Running parallel experiment with ${MAX_WORKERS} workers, OpenClaw mode: ${OPENCLAW_MODE}"
    if [[ -n "${SKILL_IDS}" ]]; then
        log "Skill IDs: ${SKILL_IDS}"
    fi
    if [[ -n "${SKILL_INDICES}" ]]; then
        log "Skill indices: ${SKILL_INDICES}"
    fi
    if [[ -n "${SKILL_NAMES}" ]]; then
        log "Skill name patterns: ${SKILL_NAMES}"
    fi
    if [[ -n "${SKILL_FILE}" ]]; then
        log "Skill file: ${SKILL_FILE}"
    fi

    exec "${cmd[@]}"
}

main() {
    require_cmd python3

    parse_args "$@"
    validate_args
    setup_environment
    run_parallel_experiment
}

main "$@"