#!/bin/sh
set -eu
exec "$DEVELOPER_DIR/Toolchains/XcodeDefault.xctoolchain/usr/bin/clang" -target armv7-apple-ios5.0 -isysroot "$SDKROOT" "$@"
