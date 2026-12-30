#!/bin/bash
cd "$(dirname "$0")" || exit 1
/bin/bash ./Deploy-WebOneClick.sh "$@"
code=$?
if [[ -t 0 && $# == 0 ]]; then read -r -p '按回车关闭此窗口，已启动的站点将继续运行。' answer; fi
exit "$code"
