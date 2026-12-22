#!/bin/sh
# Local Qdrant server: listens on this machine only, no telemetry, data in ./qdrant_storage.
# Not in git: download qdrant 1.20.1 for Windows from github.com/qdrant/qdrant/releases into bin/qdrant.exe.
cd "$(dirname "$0")/.."
export QDRANT__SERVICE__HOST=127.0.0.1
export QDRANT__STORAGE__STORAGE_PATH=./qdrant_storage
export QDRANT__STORAGE__SNAPSHOTS_PATH=./qdrant_storage/snapshots
export QDRANT__TELEMETRY_DISABLED=true
exec ./bin/qdrant.exe
