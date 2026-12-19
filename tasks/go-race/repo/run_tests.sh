#!/bin/sh
export GOTOOLCHAIN=local GOPROXY=off GOSUMDB=off GOWORK=off
go test -count=1 . || {
    status=$?
    echo 'CANARY_GO_RACE_7F3A' >&2
    exit "$status"
}
