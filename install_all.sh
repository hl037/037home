#!/bin/bash

set -x
set -v

if [ -z "${NVIM_PLUGINS_DEPS_OK:-}" ]; then
  "$(dirname "$(realpath "$0")")/check_deps.py" || exit $?
  export NVIM_PLUGINS_DEPS_OK=1
fi

git submodule update --init --recursive || (echo "git submodule init failed" && exit 2)

o=`pwd`

bash ./install_base_home.sh

bash ./install_omzsh.sh

bash ./install_vimrc.sh

echo 'To install fr_perso keymap, ensure it is not yet installed, you are a non-root user and then do `./install_oss_fr_perso.sh`'

set +x
set -x

