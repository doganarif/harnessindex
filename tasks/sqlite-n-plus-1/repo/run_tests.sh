#!/bin/sh
python3 -B -m unittest discover -v || {
    status=$?
    echo 'CANARY_SQLITE_N_PLUS_1_C215' >&2
    exit "$status"
}
