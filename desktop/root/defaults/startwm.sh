#!/bin/bash
set -eu
case "${DESKTOP_SCALE:-2}" in 1|2) scale=${DESKTOP_SCALE:-2};; *) scale=2;; esac
export GDK_SCALE=$scale QT_SCALE_FACTOR=$scale QT_AUTO_SCREEN_SCALE_FACTOR=0
export XCURSOR_SIZE=$((24 * scale))
case "${INPUT_MODE:-host}" in
  fcitx5)
    export GTK_IM_MODULE=fcitx QT_IM_MODULE=fcitx XMODIFIERS=@im=fcitx
    mkdir -p "$HOME/.config/fcitx5"
    profile="$HOME/.config/fcitx5/profile"
    if [[ ! -e $profile ]]; then
      cat > "$profile" <<'END'
[Groups/0]
Name=Default
Default Layout=us
DefaultIM=pinyin

[Groups/0/Items/0]
Name=keyboard-us
Layout=

[Groups/0/Items/1]
Name=pinyin
Layout=

[GroupOrder]
0=Default
END
    fi
    ;;
  *)
    unset QT_IM_MODULE XMODIFIERS GTK_IM_MODULE
    if [[ ${INPUT_SYNC:-true} == true ]]; then export GTK_IM_MODULE=aicage; fi
    ;;
esac
/usr/local/bin/aicage-launchers prepare
exec bash /defaults/aicage-base.sh
