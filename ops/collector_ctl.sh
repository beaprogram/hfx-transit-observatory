#!/bin/zsh
# Start, stop and inspect the collector.
# Usage: ops/collector_ctl.sh start | stop | status | logs | nohup-start | nohup-stop

set -u
ROOT="${0:A:h:h}"
# The overrides allow a test job to run next to the real one.
LABEL="${HFX_LAUNCHD_LABEL:-com.beaprogram.hfx-transit-collector}"
AGENT="${HFX_AGENT_DIR:-$HOME/Library/LaunchAgents}/$LABEL.plist"
DOMAIN="gui/$(id -u)"
STATE="${HFX_DATA_DIR:-$ROOT/data/raw}/state"
LOCK="$STATE/collector.lock"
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

# Leave a note that this stop comes from the user. Without it, the collector assumes that macOS is
# shutting down or logging out.
note_user_stop() {
    mkdir -p "$STATE" && printf '{"at": %s}\n' "$(date +%s)" > "$STATE/stop_requested.json"
}

# Install the LaunchAgent and load it. The plist is the only project file outside the SSD. macOS
# loads it at every login, so the collector survives a restart. `stop` removes it again.
load_job() {
    local python site_packages
    python="$("$PYTHON" -c 'import os, sys; print(os.path.realpath(sys.executable))')"
    site_packages="$("$PYTHON" -c 'import sysconfig; print(sysconfig.get_path("purelib"))')"
    mkdir -p "${AGENT:h}" || return 1
    sed -e "s|__LABEL__|$LABEL|g" -e "s|__ROOT__|$ROOT|g" -e "s|__PYTHON__|$python|g" \
        -e "s|__SITE_PACKAGES__|$site_packages|g" \
        "$ROOT/ops/collector.plist.template" > "$AGENT" || return 1
    chmod 644 "$AGENT"
    plutil -lint -s "$AGENT" || return 1
    launchctl bootstrap "$DOMAIN" "$AGENT"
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
        # Remove the plist first. Otherwise the next login would start the collector again.
        if [[ -e "$AGENT" ]]; then
            rm "$AGENT" || exit 1
        fi
        if is_loaded; then
            note_user_stop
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
            echo "Stopped. It stays off, also after a restart, until you run: make collector-start"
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
        if [[ -e "$AGENT" ]]; then
            echo "Autostart    on, at login and when a drive is connected"
        else
            echo "Autostart    off"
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
            note_user_stop
            kill -TERM "$pid"
            echo "Stop requested for pid $pid. The final save can take a few seconds."
        fi
        ;;
    *)
        sed -n '2,3p' "$0"
        exit 2
        ;;
esac
