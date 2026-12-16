#!/bin/zsh
# Start, stop and inspect the collector.
# Usage: ops/collector_ctl.sh start | stop | status | logs | nohup-start | nohup-stop

set -u
ROOT="${0:A:h:h}"
LABEL="com.beaprogram.hfx-transit-collector"
DOMAIN="gui/$(id -u)"
LOCK="${HFX_DATA_DIR:-$ROOT/data/raw}/state/collector.lock"
PYTHON="$ROOT/.venv/bin/python"

is_loaded() { launchctl print "$DOMAIN/$LABEL" > /dev/null 2>&1 }

# Print the process id from the lock file, but only if it still belongs to a collector.
collector_pid() {
    local pid
    pid="$(cat "$LOCK" 2> /dev/null)"
    if [[ -n "$pid" ]] && ps -o command= -p "$pid" | grep -q "hfx_transit collect"; then
        echo "$pid"
    fi
}

# launchd refuses job files stored on a drive where macOS ignores file ownership, which is the
# default for external drives. It reads the file only once, so a temporary copy is enough.
load_job() {
    local folder python site_packages result
    python="$("$PYTHON" -c 'import os, sys; print(os.path.realpath(sys.executable))')"
    site_packages="$("$PYTHON" -c 'import sysconfig; print(sysconfig.get_path("purelib"))')"
    folder="$(mktemp -d /tmp/hfx-transit-plist.XXXXXX)"
    sed -e "s|__LABEL__|$LABEL|g" -e "s|__ROOT__|$ROOT|g" -e "s|__PYTHON__|$python|g" \
        -e "s|__SITE_PACKAGES__|$site_packages|g" \
        "$ROOT/ops/collector.plist.template" > "$folder/$LABEL.plist"
    chmod 644 "$folder/$LABEL.plist"
    launchctl bootstrap "$DOMAIN" "$folder/$LABEL.plist"
    result=$?
    rm -r "$folder"
    return $result
}

require_env() {
    if [[ ! -x "$PYTHON" ]]; then
        echo "The Python environment is missing. Run: make setup"
        exit 1
    fi
}

case "${1:-}" in
    start)
        require_env
        if is_loaded && [[ -n "$(collector_pid)" ]]; then
            echo "The collector is already running."
            exit 0
        elif is_loaded; then
            # Already loaded but possibly finished or waiting to retry. Start it if it is idle.
            launchctl kickstart "$DOMAIN/$LABEL"
        else
            if [[ -n "$(collector_pid)" ]]; then
                echo "A collector is already running outside launchd. Run: make collector-nohup-stop"
                exit 1
            fi
            load_job || exit 1
        fi
        echo "Started. Check it with: make collector-status"
        ;;
    stop)
        if is_loaded; then
            # bootout returns before the final save is done, so wait for the job to disappear.
            launchctl bootout "$DOMAIN/$LABEL"
            echo "Saving the last few minutes of data..."
            for _ in {1..75}; do
                is_loaded || break
                sleep 1
            done
            if is_loaded; then
                echo "Still stopping. Check again with: make collector-status"
                exit 1
            fi
            echo "Stopped. It will stay off until you run: make collector-start"
        else
            echo "The launchd job is not loaded."
        fi
        ;;
    status)
        require_env
        if is_loaded; then
            launch_state=$(launchctl print "$DOMAIN/$LABEL" | awk '/^\tstate = /{sub(/^\tstate = /, ""); print; exit}')
            echo "launchd      loaded, $launch_state"
        else
            echo "launchd      not loaded"
        fi
        "$PYTHON" -m hfx_transit status
        ;;
    logs)
        tail -n 40 -f "$ROOT/logs/collector.log"
        ;;
    nohup-start)
        require_env
        if is_loaded || [[ -n "$(collector_pid)" ]]; then
            echo "The collector is already running or loaded in launchd."
            exit 1
        fi
        mkdir -p "$ROOT/logs"
        cd "$ROOT" || exit 1
        nohup "$PYTHON" -m hfx_transit collect > /dev/null 2>> "$ROOT/logs/collector.stderr.log" &
        echo "Started with nohup. Check it with: make collector-status"
        ;;
    nohup-stop)
        if is_loaded; then
            echo "The collector is managed by launchd. Run: make collector-stop"
            exit 1
        fi
        pid="$(collector_pid)"
        if [[ -z "$pid" ]]; then
            echo "No collector is running."
        else
            kill -TERM "$pid"
            echo "Stop requested for pid $pid. The final save can take a few seconds."
        fi
        ;;
    *)
        sed -n '2,3p' "$0"
        exit 2
        ;;
esac
