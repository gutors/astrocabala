#!/usr/bin/env bash
set -euo pipefail

# Backup seguro (online) do atendimentos.sqlite para um bucket S3 via IAM Role da EC2.
# Uso:
#   BACKUP_S3_BUCKET=rotainterna-portal-backups ./scripts/backup_sqlite_s3.sh

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"

if [[ -f "${PROJECT_DIR}/.env" ]]; then
    # Carrega apenas BACKUP_S3_BUCKET se ainda nao estiver definido no ambiente
    if [[ -z "${BACKUP_S3_BUCKET:-}" ]]; then
        BACKUP_S3_BUCKET="$(grep -E '^BACKUP_S3_BUCKET=' "${PROJECT_DIR}/.env" | cut -d '=' -f 2- | tr -d '"' | tr -d "'")"
    fi
fi

DB_PATH="${1:-${PROJECT_DIR}/data/atendimentos.sqlite}"
BUCKET="${BACKUP_S3_BUCKET:-}"

if [[ -z "${BUCKET}" ]]; then
    echo "Erro: defina BACKUP_S3_BUCKET no ambiente ou no .env." >&2
    exit 1
fi

if [[ ! -f "${DB_PATH}" ]]; then
    echo "Erro: banco SQLite nao encontrado em ${DB_PATH}." >&2
    exit 1
fi

TIMESTAMP="$(date -u +%Y-%m-%d_%H%M%SZ)"
TMP_DIR="$(mktemp -d)"
SNAPSHOT="${TMP_DIR}/atendimentos_${TIMESTAMP}.sqlite"
ARCHIVE="${SNAPSHOT}.gz"

cleanup() {
    rm -rf "${TMP_DIR}"
}
trap cleanup EXIT

sqlite3 "${DB_PATH}" ".backup '${SNAPSHOT}'"
gzip -9 "${SNAPSHOT}"

aws s3 cp "${ARCHIVE}" "s3://${BUCKET}/atendimentos/atendimentos_${TIMESTAMP}.sqlite.gz" --only-show-errors

echo "Backup concluido: s3://${BUCKET}/atendimentos/atendimentos_${TIMESTAMP}.sqlite.gz"

DATA_DIR="$(dirname "${DB_PATH}")"
AUDIOS_DIR="${DATA_DIR}/audios"
if [[ -d "${AUDIOS_DIR}" ]]; then
    AUDIOS_ARCHIVE="${TMP_DIR}/audios_${TIMESTAMP}.tar.gz"
    tar -czf "${AUDIOS_ARCHIVE}" -C "${DATA_DIR}" audios
    aws s3 cp "${AUDIOS_ARCHIVE}" "s3://${BUCKET}/atendimentos/audios_${TIMESTAMP}.tar.gz" --only-show-errors
    echo "Backup de audios concluido: s3://${BUCKET}/atendimentos/audios_${TIMESTAMP}.tar.gz"
fi
