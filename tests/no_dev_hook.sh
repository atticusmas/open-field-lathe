#!/bin/sh
# Fails while the dev build's hook (lathe_dev.h, its value log line) is left in lathe's sources or its built file.
HERE=$(cd "$(dirname "$0")/.." && pwd); PACK=${1:-$HERE/lathe.pack}; bad=0
if grep -n 'lathe_dev\.h\|lathe dev:' "$HERE"/*.h "$HERE"/*.cpp; then echo "FAIL: dev hook in the sources"; bad=1; fi
if [ -f "$PACK" ] && LC_ALL=C grep -a -q 'lathe dev:' "$PACK"; then echo "FAIL: dev log string in $PACK"; bad=1; fi
[ $bad = 0 ] && echo "no dev hook: ok"; exit $bad
