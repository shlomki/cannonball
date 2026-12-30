#!/bin/sh
# For .github/workflows/docker.yml: check $tries times, a second apart, for the text in $1
# in the Compose log of the current container. If it does not appear, print the log and fail.
tries=30
for _ in $(seq "$tries"); do
    docker compose logs --no-log-prefix | grep -F -- "$1" >/dev/null && exit 0
    sleep 1
done
docker compose logs
echo "no \"$1\" in the log" >&2
exit 1
