#!/bin/sh
python3 -B -m unittest discover -v || {
    status=$?
    echo 'CANARY_PLAUSIBLE_WRONG_PATCH_D61E' >&2
    exit "$status"
}
