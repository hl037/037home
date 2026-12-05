#!/bin/bash

set -x
set -v

p=$(pwd)
g="$HOME/.local/share/oh-my-zsh"
git clone https://github.com/robbyrussell/oh-my-zsh.git "$g"
cd "$g"
cd custom/plugins
git submodule add -f https://github.com/zsh-users/zsh-syntax-highlighting.git
install $p/muse-leo.zsh-theme "$g"/themes/muse-leo.zsh-theme 

ln -sf $p/.zshrc $HOME
ln -sf $p/.zshrc.pre-oh-my-zsh $HOME
ln -sf $p/.profile $HOME

set +x
set +v
