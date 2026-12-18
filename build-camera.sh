#!/bin/sh
set -eu
cd "$(dirname "$0")"
cc -O2 -Wall camera.c pointer.c -o bee-camera.new $(pkg-config --cflags --libs sdl2 wayland-client libvncclient)
mv bee-camera.new bee-camera
