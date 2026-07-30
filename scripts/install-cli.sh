#!/bin/sh
set -eu

script_dir=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
project_dir=$(CDPATH= cd -- "$script_dir/.." && pwd)
install_root=${WXMD_INSTALL_ROOT:-"$HOME/.local/share/wxmd"}
venv_dir="$install_root/venv"
python_bin=${PYTHON_BIN:-python3}

if [ -d /opt/homebrew/bin ] && [ -w /opt/homebrew/bin ]; then
  command_dir=/opt/homebrew/bin
elif [ -d /usr/local/bin ] && [ -w /usr/local/bin ]; then
  command_dir=/usr/local/bin
else
  command_dir="$HOME/.local/bin"
  mkdir -p "$command_dir"
fi

mkdir -p "$install_root"
"$python_bin" -m venv "$venv_dir"
"$venv_dir/bin/python" -m pip install --upgrade "$project_dir"

command_path="$command_dir/wxmd"
expected_target="$venv_dir/bin/wxmd"
project_target="$project_dir/.venv/bin/wxmd"

if [ -e "$command_path" ] || [ -L "$command_path" ]; then
  current_target=$(readlink "$command_path" 2>/dev/null || true)
  case "$current_target" in
    "$expected_target"|"$project_target")
      unlink "$command_path"
      ;;
    *)
      echo "拒绝覆盖已有命令：$command_path" >&2
      exit 1
      ;;
  esac
fi

ln -s "$expected_target" "$command_path"

echo "wxmd 已安装：$command_path"
echo "版本：$("$command_path" --version)"

case ":$PATH:" in
  *":$command_dir:"*) ;;
  *)
    echo "提示：请把 $command_dir 加入 PATH。" >&2
    ;;
esac
