#!/bin/sh
python3 -B -m unittest discover -v || {
    status=$?
    echo 'CANARY_TENANT_ISOLATION_B904' >&2
    exit "$status"
}
