# shellcheck shell=bash
# Meant to be sourced (bash 3.2 compatible), not run: bash/source tests/git-no-maintenance.sh
# E179: on macOS CI git starts detached background maintenance after commits; it races with the tests' shutil.rmtree
# of their temporary repos and fails at random with FileNotFoundError: 'maintenance.lock'. This turns it off for every
# git the tests spawn, through git's environment config, appended after any entries already there.
if [ "${GW_GIT_NO_MAINTENANCE:-}" != "1" ]; then
  _gw_n=${GIT_CONFIG_COUNT:-0}
  export "GIT_CONFIG_KEY_${_gw_n}=maintenance.auto" "GIT_CONFIG_VALUE_${_gw_n}=false"
  export "GIT_CONFIG_KEY_$((_gw_n + 1))=gc.auto" "GIT_CONFIG_VALUE_$((_gw_n + 1))=0"
  export GIT_CONFIG_COUNT=$((_gw_n + 2))
  export GW_GIT_NO_MAINTENANCE=1
  unset _gw_n
fi
