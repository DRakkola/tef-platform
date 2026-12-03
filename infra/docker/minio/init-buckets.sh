#!/bin/sh
set -eu

mc alias set local "http://$MINIO_HOST:9000" "$MINIO_ROOT_USER" "$MINIO_ROOT_PASSWORD"
mc mb --ignore-existing "local/$STORAGE_BUCKET_NAME"
