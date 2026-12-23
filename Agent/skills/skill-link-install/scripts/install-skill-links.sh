#!/usr/bin/env bash
set -euo pipefail

usage() {
  echo "Usage: $0 [--agent ID] DESTINATION_ROOT SOURCE_DIRECTORY [SOURCE_DIRECTORY ...]" >&2
  exit 2
}

agent_args=()
if [[ ${1-} == --agent ]]; then
  case ${2-} in
    codex|claude-code|opencode|agy|deepseek-harness) agent_args=(--agent "$2");;
    *) usage;;
  esac
  shift 2
fi
(( $# >= 2 )) || usage
registrar="$(dirname -- "$(realpath -e -- "${BASH_SOURCE[0]}")")/register-link.py"

destination_input=$1
shift
[[ -n "$destination_input" ]] || usage

canonical_source() {
  realpath -e -- "$1"
}

# Resolve the destination even when it does not exist yet.
destination=$(realpath -m -- "$destination_input")
declare -a sources=()
declare -a names=()
declare -A seen_names=()
declare -A existing_links=()

# Validate all requested sources and conflicts before creating anything.
for input_source in "$@"; do
  source=$(canonical_source "$input_source") || {
    echo "Source directory does not exist: $input_source" >&2
    exit 1
  }
  [[ -d "$source" && -f "$source/SKILL.md" ]] || {
    echo "Skill directory has no SKILL.md: $input_source" >&2
    exit 1
  }

  name=${source##*/}
  [[ -z "${seen_names[$name]+x}" ]] || {
    echo "Duplicate skill directory name: $name" >&2
    exit 1
  }
  seen_names[$name]=1

  if [[ "$destination" == "$source" || "$destination" == "$source/"* ]]; then
    echo "Install directory is inside the skill source: $source" >&2
    exit 1
  fi

  target="$destination/$name"
  if [[ -e "$target" || -L "$target" ]]; then
    if [[ ! -L "$target" ]] || [[ "$(realpath -e -- "$target" 2>/dev/null || true)" != "$source" ]]; then
      echo "A different entry already exists: $target" >&2
      exit 1
    fi
    existing_links[$name]=1
  fi

  sources+=("$source")
  names+=("$name")
done

mkdir -p -- "$destination"

registration_status=0
for index in "${!sources[@]}"; do
  source=${sources[$index]}
  name=${names[$index]}
  target="$destination/$name"
  status=Created

  if [[ -n "${existing_links[$name]+x}" ]]; then
    status=Reused
  else
    ln -s -- "$source" "$target"
  fi

  [[ -L "$target" && "$(realpath -e -- "$target")" == "$source" ]] || {
    echo "Link verification failed: $target" >&2
    exit 1
  }
  cmp -s -- "$source/SKILL.md" "$target/SKILL.md" || {
    echo "Skill manifest verification failed: $target" >&2
    exit 1
  }

  printf '%s\t%s\t%s\n' "$status" "$target" "$source"
  if ! python3 -I "$registrar" "${agent_args[@]}" "$source" "$target"; then
    echo "Link verified but registration failed: $target" >&2
    registration_status=1
  fi
done
exit "$registration_status"
