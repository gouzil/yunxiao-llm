#!/bin/sh
set -eu

for command in yunxiao uv; do
    if ! command -v "$command" >/dev/null 2>&1; then
        printf 'error: required command not found: %s\n' "$command" >&2
        exit 1
    fi
done

repo_dir=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
temp_dir=$(mktemp -d "${TMPDIR:-/tmp}/yunxiao-llm-smoke.XXXXXX")
trap 'rm -rf "$temp_dir"' EXIT HUP INT TERM
export YUNXIAO_CONFIG_DIR="$temp_dir/config"

yunxiao extension install "$repo_dir" --yes
yunxiao extension list --plain | grep -q '^llm[[:space:]]'
yunxiao llm --help >/dev/null

probe_dir="$temp_dir/yunxiao-pat-probe"
mkdir -p "$probe_dir"
cat >"$probe_dir/yunxiao-pat-probe" <<'EOF'
#!/bin/sh
if [ "${YUNXIAO_TOKEN+x}" = x ]; then
    printf 'error: YUNXIAO_TOKEN leaked into extension environment\n' >&2
    exit 1
fi
EOF
chmod +x "$probe_dir/yunxiao-pat-probe"

yunxiao extension install "$probe_dir" --yes
YUNXIAO_TOKEN=yunxiao-llm-smoke-sentinel yunxiao extension exec pat-probe
