#!/usr/bin/env bash

set -e

cd "$(dirname "$0")"

helm upgrade --install webapp ./helm/webapp \
    --namespace saxhsh \
    --create-namespace \
    "$@"

helm status webapp --namespace saxhsh
