#!/usr/bin/env bash
# bash, not zsh: it runs on a customer PC, where zsh is often not installed.
set -euo pipefail

usage() {
  cat << 'EOF'
usage: ./install.sh [--venv DIR] [--manus-sdk ARCHIVE|DIR] [--prohand-sdk DIR]
       ./install.sh --check [--venv DIR]

Install proception-hand-manus from this release folder.

  --venv DIR         virtual environment to install into (default: $PROHAND_MANUS_VENV if set, else .venv
                     in this folder; a relative $PROHAND_MANUS_VENV is relative to this folder)
  --manus-sdk ARCHIVE|DIR
                     the MANUS SDK archive for Linux that you downloaded from MANUS
                     (MANUS_Core_<version>_SDK_Linux.tar.gz, the version that README.md names): checks its
                     SHA-256 and copies the MANUS SDK library for this PC from it to
                     bridge/<platform>/lib/libManusSDK.so. Also accepted: the folder where you unpacked
                     the archive, or its ManusSDK folder (C++/SDKClient/ManusSDK)
  --prohand-sdk DIR  your ProHand SDK release (the folder with sdk/prohand_sdk/python): installs the SDK
                     from it in editable mode. Only teleop needs it. pip gets setuptools and wheel
                     from PyPI.
  --check            report the package, the glove bridge and the ProHand SDK; install nothing
  -h, --help         print this help

It installs the wheel python/proception_hand_manus-*-py3-none-any.whl, else the source in python/,
and replaces the proception-hand-manus that is installed. On Python 3.10, pip also gets tomli from PyPI.
<platform> is linux-x64 on an x86_64 PC and linux-arm64 on an aarch64 PC.
EOF
}

words() {
  printf '%s\n' "$@" | sort -u | paste -sd ' ' -
}

exists() {
  [[ -e "$1" || -L "$1" ]]
}

manus_value() {
  if [[ -f "$manus_env" ]]; then
    sed -n "s/^$1=//p" "$manus_env"
  fi
}

sha256_of() {
  if command -v sha256sum > /dev/null; then
    sha256sum < "$1" | cut -d ' ' -f 1
  else
    shasum -a 256 < "$1" | cut -d ' ' -f 1
  fi
}

manus_sdk_hint() {
  echo "Give $manus_archive_name, the folder where you unpacked it, or its ManusSDK folder (${manus_lib_in_archive%/lib/*})." >&2
  echo "Download $manus_archive_name from $manus_page" >&2
}

installed() {
  [[ "$(dpkg-query -W -f="\${db:Status-Status}" "$1:$dpkg_arch" 2> /dev/null)" == installed ]]
}

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
venv="${PROHAND_MANUS_VENV:-$here/.venv}"
if [[ "$venv" != /* ]]; then
  venv="$here/$venv"
fi
manus_sdk=""
prohand_sdk=""
check_only=0

while (($#)); do
  case "$1" in
    --venv | --manus-sdk | --prohand-sdk)
      if (($# < 2)); then
        echo "$1 needs a value" >&2
        exit 2
      fi
      case "$1" in
        --venv) venv="$2" ;;
        --manus-sdk) manus_sdk="$2" ;;
        --prohand-sdk) prohand_sdk="$2" ;;
      esac
      shift 2
      ;;
    --check)
      check_only=1
      shift
      ;;
    -h | --help)
      usage
      exit 0
      ;;
    *)
      echo "unknown option: $1" >&2
      usage >&2
      exit 2
      ;;
  esac
done
if ((check_only)) && [[ -n "$manus_sdk$prohand_sdk" ]]; then
  echo "--check installs nothing: give --manus-sdk and --prohand-sdk without --check" >&2
  exit 2
fi

machine="$(uname -m)"
case "$machine" in
  x86_64) platform=linux-x64 ;;
  aarch64 | arm64) platform=linux-arm64 ;;
  *)
    echo "This PC is $machine: the glove bridge of this release runs on x86_64 (bridge/linux-x64) and aarch64 (bridge/linux-arm64) only." >&2
    exit 1
    ;;
esac
bin="$here/bridge/$platform/bin"
lib="$here/bridge/$platform/lib"
manus_env="$here/bridge/$platform/manus-sdk.env"
manus_version="$(manus_value MANUS_SDK_VERSION)"
manus_archive_name="$(manus_value MANUS_SDK_ARCHIVE)"
manus_archive_sha256="$(manus_value MANUS_SDK_ARCHIVE_SHA256)"
manus_lib_in_archive="$(manus_value MANUS_SDK_LIB_IN_ARCHIVE)"
manus_lib_sha256="$(manus_value MANUS_SDK_LIB_SHA256)"
for value in "$manus_version" "$manus_archive_name" "$manus_archive_sha256" "$manus_lib_in_archive" "$manus_lib_sha256"; do
  if [[ -z "$value" ]]; then
    echo "$manus_env is missing or not complete. Get the release again." >&2
    exit 1
  fi
done
manus_page="https://docs.manus-meta.com/$manus_version/Resources/"
manus_lib_in_sdk="lib/${manus_lib_in_archive#*/lib/}"

manus_archive=""
manus_lib=""
if [[ -f "$manus_sdk" ]]; then
  manus_archive="$manus_sdk"
  actual_sha256="$(sha256_of "$manus_archive")"
  if [[ "$actual_sha256" != "$manus_archive_sha256" ]]; then
    echo "$manus_archive is not $manus_archive_name: its SHA-256 is $actual_sha256, not $manus_archive_sha256." >&2
    echo "Download $manus_archive_name again from $manus_page" >&2
    exit 1
  fi
elif [[ -n "$manus_sdk" ]]; then
  for candidate in "$manus_sdk/$manus_lib_in_sdk" "$manus_sdk/$manus_lib_in_archive"; do
    if [[ -f "$candidate" ]]; then
      manus_lib="$candidate"
      break
    fi
  done
  if [[ -z "$manus_lib" ]]; then
    if [[ -d "$manus_sdk" ]]; then
      echo "$manus_sdk has no $manus_lib_in_sdk for this $machine PC." >&2
    else
      echo "$manus_sdk not found." >&2
    fi
    manus_sdk_hint
    exit 1
  fi
  actual_sha256="$(sha256_of "$manus_lib")"
  if [[ "$actual_sha256" != "$manus_lib_sha256" ]]; then
    echo "$manus_lib is not the MANUS SDK $manus_version library: its SHA-256 is $actual_sha256, not $manus_lib_sha256." >&2
    manus_sdk_hint
    exit 1
  fi
fi
prohand_sdk_python="$prohand_sdk/sdk/prohand_sdk/python"
if [[ -n "$prohand_sdk" && ! -d "$prohand_sdk_python" ]]; then
  echo "$prohand_sdk_python not found: give the ProHand SDK release folder that has sdk/prohand_sdk/python" >&2
  exit 2
fi
shopt -s nullglob
wheels=("$here"/python/proception_hand_manus-*-py3-none-any.whl)
shopt -u nullglob
if ((!check_only && ${#wheels[@]} > 1)); then
  echo "$here/python has more than one wheel: ${wheels[*]##*/}. Keep one, then run ./install.sh again." >&2
  exit 1
fi

if [[ -e "$venv/pyvenv.cfg" && ! -e "$venv/bin/activate" ]]; then
  echo "$venv is a partial virtual environment: it has pyvenv.cfg but no bin/activate." >&2
  echo "Run python3 -m venv --clear $venv, or give another folder with --venv." >&2
  exit 1
fi
missing_packages=()
if ((!check_only)) && command -v dpkg-query > /dev/null; then
  dpkg_arch="$(dpkg --print-architecture)"
  for package in libudev1 libusb-1.0-0 zlib1g libzmq5 libgomp1; do
    if ! installed "$package"; then
      missing_packages+=("$package")
    fi
  done
  if ! installed libcurl4t64 && ! installed libcurl4; then
    if apt-cache show libcurl4t64 > /dev/null 2>&1; then
      missing_packages+=(libcurl4t64)
    else
      missing_packages+=(libcurl4)
    fi
  fi
  if [[ ! -x "$venv/bin/python" ]] && ! python3 -c 'import ensurepip' > /dev/null 2>&1; then
    missing_packages+=(python3-venv)
  fi
fi
if ((${#missing_packages[@]})); then
  echo "Installing the missing system packages: ${missing_packages[*]}"
  if ! sudo apt install "${missing_packages[@]}"; then
    echo "Cannot install them. Run: sudo apt install ${missing_packages[*]}" >&2
    exit 1
  fi
fi
if [[ ! -x "$venv/bin/python" ]]; then
  if ((check_only)); then
    echo "No virtual environment at $venv. Run ./install.sh first." >&2
    exit 1
  fi
  new_dir=""
  if ! exists "$venv"; then
    new_dir="$venv"
    while ! exists "$(dirname "$new_dir")"; do
      new_dir="$(dirname "$new_dir")"
    done
  fi
  echo "Making the virtual environment $venv"
  if ! python3 -m venv "$venv"; then
    echo "Cannot make a virtual environment. On Ubuntu: sudo apt install python3-venv" >&2
    if [[ -n "$new_dir" ]]; then
      rm -rf "$new_dir"
    elif [[ -e "$venv/pyvenv.cfg" ]]; then
      echo "Then run python3 -m venv --clear $venv, or give another folder with --venv." >&2
    fi
    exit 1
  fi
fi
python="$venv/bin/python"
if ! "$python" -c 'import sys; sys.exit(sys.version_info < (3, 10))'; then
  echo "$python is older than Python 3.10" >&2
  exit 1
fi
if "$python" -m pip --version > /dev/null 2>&1; then
  pip_install=("$python" -m pip install --disable-pip-version-check)
  reinstall=(--force-reinstall --no-deps)
elif command -v uv > /dev/null; then
  pip_install=(uv pip install --python "$python")
  reinstall=(--reinstall-package proception-hand-manus --no-deps)
else
  echo "$venv has no pip, and uv is not installed" >&2
  exit 1
fi

if ((!check_only)); then
  if [[ -n "$manus_archive" ]]; then
    mkdir -p "$lib"
    "$python" -I - "$manus_archive" "$manus_lib_in_archive" "$manus_lib_sha256" "$lib/libManusSDK.so" << 'EOF'
import hashlib
import sys
import tarfile
from pathlib import Path

archive, name, sha256, out = sys.argv[1:]
target = Path(out)
part = target.with_name(f"{target.name}.part")
with tarfile.open(archive, "r|gz") as tar:
    member = next((member for member in tar if member.name == name), None)
    if member is None:
        sys.exit(f"{archive} has no {name}")
    if not member.isreg():
        sys.exit(f"{name} in {archive} is not a regular file")
    source = tar.extractfile(member)
    digest = hashlib.sha256()
    with part.open("wb") as file:
        while block := source.read(1 << 20):
            digest.update(block)
            file.write(block)
if digest.hexdigest() != sha256:
    part.unlink()
    sys.exit(f"{name} in {archive} has SHA-256 {digest.hexdigest()}, not {sha256}")
part.replace(target)
EOF
    echo "Copied $manus_lib_in_archive from $manus_archive to $lib/libManusSDK.so"
  elif [[ -n "$manus_lib" ]]; then
    mkdir -p "$lib"
    cp "$manus_lib" "$lib/libManusSDK.so.part"
    mv -f "$lib/libManusSDK.so.part" "$lib/libManusSDK.so"
    echo "Copied $manus_lib to $lib/libManusSDK.so"
  fi

  package="${wheels[0]:-$here/python}"
  echo "Installing proception-hand-manus from $package into $venv"
  if ! "${pip_install[@]}" --quiet "$package" || ! "${pip_install[@]}" --quiet "${reinstall[@]}" "$package"; then
    needs=()
    if [[ "$package" == "$here/python" ]]; then
      needs+=(hatchling)
    fi
    if "$python" -c 'import sys; sys.exit(sys.version_info >= (3, 11))'; then
      needs+=(tomli)
    fi
    echo "Cannot install proception-hand-manus from $package." >&2
    if ((${#needs[@]})); then
      echo "It needs ${needs[*]} from PyPI: check the internet connection." >&2
    fi
    exit 1
  fi
  if [[ -n "$prohand_sdk" ]]; then
    echo "Installing the ProHand SDK from $prohand_sdk_python into $venv (editable)"
    if ! "${pip_install[@]}" --quiet -e "$prohand_sdk_python"; then
      echo "Cannot install the ProHand SDK from $prohand_sdk_python." >&2
      echo "It needs setuptools and wheel from PyPI: check the internet connection." >&2
      exit 1
    fi
  fi
  ln -sf "$bin/manus-bridge" "$venv/bin/manus-bridge"
fi

echo
failed=0
if version="$("$venv/bin/proception-hand-manus" --version 2> /dev/null)"; then
  echo "proception-hand-manus: $version"
else
  echo "proception-hand-manus: not installed in $venv"
  failed=1
fi

bridge="$bin/manus-bridge"
bridge_ready=0
manus_missing=0
system_missing=0
runtime_old=0
if "$bridge" --help > /dev/null 2>&1; then
  echo "manus-bridge: ready"
  bridge_ready=1
elif [[ ! -x "$bridge" ]]; then
  echo "manus-bridge: cannot start, $bridge is missing or not executable"
else
  version_re="version \`([^']+)' not found \(required by ([^)]+)\)"
  missing_re="^[[:space:]]*([^[:space:]]+) => not found"
  ldd_ok=1
  out="$(ldd "$bridge" 2>&1)" || ldd_ok=0
  needs=()
  missing=()
  while IFS= read -r line; do
    if [[ $line =~ $version_re ]]; then
      needs+=("${BASH_REMATCH[2]##*/} needs ${BASH_REMATCH[1]}")
    elif [[ $line =~ $missing_re ]]; then
      missing+=("${BASH_REMATCH[1]}")
    fi
  done <<< "$out"
  if ((${#needs[@]})); then
    runtime_old=1
    while IFS= read -r need; do
      echo "manus-bridge: cannot start, $need, which this system does not have"
    done < <(printf '%s\n' "${needs[@]}" | sort -u)
  fi
  if ((${#missing[@]})); then
    echo "manus-bridge: cannot start, missing $(words "${missing[@]}")"
    for name in "${missing[@]}"; do
      case "$name" in
        libManusSDK*) manus_missing=1 ;;
        *) system_missing=1 ;;
      esac
    done
  fi
  if ((!${#needs[@]} && !${#missing[@]})); then
    if ((!ldd_ok)); then
      echo "manus-bridge: cannot start, $bridge is not a program for this $machine PC"
    else
      echo "manus-bridge: cannot start, run $bridge --help to see why"
    fi
  fi
fi

sdk_ready=0
if "$python" -c 'import prohand_sdk' > /dev/null 2>&1; then
  echo "ProHand SDK: found"
  sdk_ready=1
elif [[ -n "$prohand_sdk" ]]; then
  echo "ProHand SDK: installed from $prohand_sdk_python, but import prohand_sdk fails."
  echo "Run $python -c 'import prohand_sdk' to see why."
  failed=1
else
  echo "ProHand SDK: not found in $venv. teleop needs it; gloves, monitor and calibrate do not."
  echo "To install it, run ./install.sh again with --prohand-sdk <prohand-sdk-release>."
fi

echo
if ((!bridge_ready)); then
  echo "The glove bridge cannot start." >&2
  failed=1
fi
if ((runtime_old)); then
  echo "The glove bridge needs a newer system than this one: use Ubuntu 22.04 or 24.04."
fi
if ((manus_missing)); then
  echo "Missing MANUS SDK library: run ./install.sh again with --manus-sdk <$manus_archive_name>."
  echo "Download $manus_archive_name from $manus_page"
fi
if ((system_missing)); then
  echo "Missing system libraries: install them with the system package manager (apt on Ubuntu)."
fi
if ((failed)); then
  exit 1
fi
if ((!check_only)); then
  echo "Done. Next:"
  echo "  source $venv/bin/activate"
  echo "  proception-hand-manus gloves --manus-mode remote    # or --manus-mode integrated"
  if ((sdk_ready)); then
    echo "  proception-hand-manus teleop --hands both --manus-mode remote"
  fi
fi
