#!/bin/bash
# Rebuild the browser version of the H8 interface.
#
# Takes the current UI from toolchain/qml_UI9 plus the harness mocks and stubs,
# compiles them into a WebAssembly binary with Qt 5.15.2 (the same Qt the
# machine runs), and assembles site/ ready to serve.
#
#   ./build.sh            full rebuild
#   ./build.sh --quick    skip re-staging the QML (only webmain.cpp changed)
set -e
cd "$(dirname "$0")"
source ./env.sh

TOOLCHAIN=../../toolchain

if [ "${1:-}" != "--quick" ]; then
    echo "staging the UI..."
    rm -rf app
    mkdir -p app
    cp -R "$TOOLCHAIN/qml_UI9" app/qml
    cp -R "$TOOLCHAIN/harness/mocks" app/mocks
    cp -R "$TOOLCHAIN/harness/qmlstubs" app/qmlstubs

    # Two changes the browser needs, and only the browser:
    #  1. CTimeInput imports Qt Quick Controls 1, which the wasm Qt does not
    #     ship. The import is unused -- both files build their fields out of
    #     Controls 2 -- so it is dropped.
    sed -i '' '/^import QtQuick\.Controls 1\.4$/d; /^import QtQuick\.Controls\.Styles 1\.4$/d' \
        app/qml/g2/view/widgets/CTimeInput.qml \
        app/qml/g2/view/widgets/CTimeInputWithoutInit.qml
    #  2. The on-screen keyboard: Qt's VirtualKeyboard keeps its QML inside a
    #     static plugin that does not register in a wasm link, so main.qml's
    #     InputPanel is removed. A browser has a real keyboard.
    python3 - <<'PY'
p = 'app/qml/g2/main/main.qml'
s = open(p, encoding='utf-8-sig').read()
if 'InputPanel {' in s:
    start = s.index('    InputPanel {')
    d, i = 0, start
    while True:
        if s[i] == '{':
            d += 1
        elif s[i] == '}':
            d -= 1
            if d == 0:
                break
        i += 1
    note = ("    // No on-screen keyboard in the browser build: Qt's VirtualKeyboard\n"
            "    // keeps its QML inside a static plugin that a wasm link drops.")
    s = s.replace(s[start:i + 1], note)
    s = s.replace('import QtQuick.VirtualKeyboard 2.15\n', '')
    open(p, 'w', encoding='utf-8').write(s)
    print('  dropped the InputPanel')
PY
    #  3. The Scale glyph is a 24x18 Canvas that only strokes a few lines and
    #     starts its paint with ctx.reset(). reset() restores the drawing state
    #     but does not promise to clear the pixels: on the machine that buffer
    #     comes up blank, in a browser it came up as green noise. Clear it, and
    #     paint it synchronously, since this wasm build has no render thread.
    #     Only this canvas — the chart paints incrementally and must not be
    #     cleared, and it already sets its own render strategy.
    python3 - <<'PY'
import os
# Every Canvas paints on a render thread by default (the chart asks for
# Cooperative explicitly), and this wasm build has no threads: the chart's grid
# sometimes never appeared and the Scale glyph came up as uninitialised noise.
# Immediate painting into an image is reliable in a browser.
n = 0
for root, _, files in os.walk('app/qml'):
    for f in files:
        if not f.endswith('.qml'):
            continue
        p = os.path.join(root, f)
        s = open(p, encoding='utf-8-sig').read()
        if 'Canvas {' not in s:
            continue
        before = s
        s = s.replace('renderStrategy: Canvas.Cooperative', 'renderStrategy: Canvas.Immediate')
        if 'renderStrategy' not in s:
            s = s.replace('Canvas {',
                          'Canvas {\n            renderStrategy: Canvas.Immediate'
                          '\n            renderTarget: Canvas.Image')
        # Every onPaint here redraws its whole surface, but starts with
        # ctx.reset(), which restores the drawing state without promising to
        # clear the pixels. On the machine that buffer comes up blank; in a
        # browser it comes up as streaks of old memory, which showed through
        # the chart. Clear it first.
        s = s.replace('ctx.reset()', 'ctx.reset(); ctx.clearRect(0, 0, width, height)')
        if s != before:
            open(p, 'w', encoding='utf-8').write(s)
            n += 1
print('  immediate canvas painting in %d files' % n)

# The Scale glyph is a 24x18 Canvas, and at that size Qt's wasm canvas hands
# back an uninitialised buffer: on the machine it is blank, in a browser it is
# green noise, and clearing it did not help. Same drawing, plain rectangles.
p = 'app/qml/g2/view/mainui/title/EasyTitle.qml'
s = open(p, encoding='utf-8-sig').read()
start = s.rindex('Canvas {', 0, s.index('id: idScaleGlyph'))
d, i = 0, start
while True:
    if s[i] == '{':
        d += 1
    elif s[i] == '}':
        d -= 1
        if d == 0:
            break
    i += 1
glyph = '''            Item {
                id: idScaleGlyph
                anchors { left: parent.left; leftMargin: 12; verticalCenter: parent.verticalCenter }
                width: 24; height: 18
                property color fg: idRoot.scaleOn ? "#8FD98F" : tk.label2
                Rectangle {                      // the platform
                    x: 2; y: 1; width: 20; height: 2; radius: 1
                    color: idScaleGlyph.fg
                }
                Rectangle {                      // the body
                    x: 1; y: 6; width: 22; height: 11; radius: 3
                    color: "transparent"
                    border.width: 2
                    border.color: idScaleGlyph.fg
                }
                Rectangle {                      // the readout
                    x: 9; y: 10; width: 6; height: 3
                    color: idScaleGlyph.fg
                }
            }'''
s = s[:start] + glyph + s[i + 1:]
open(p, 'w', encoding='utf-8').write(s)
print('  redrew the Scale glyph without a canvas')
PY
    #  4. The scale helper only exists on the machine and on a local serve;
    #     a web page cannot reach it, so the poll is tied to the page host.
    python3 patch_scalehost.py
    #  5. Hot water, rinse and steam, which the harness mock left as stubs.
    python3 patch_mocks.py
fi

python3 mkqrc.py
mkdir -p build
cd build
qmake ../h8web.pro > /dev/null
make -j8 2>&1 | grep -E '^(em\+\+|.*[Ee]rror)' | tail -2 || true
cd ..

[ -f build/h8ui.wasm ] || { echo "BUILD FAILED: no h8ui.wasm"; exit 1; }

mkdir -p site
cp build/h8ui.js build/h8ui.wasm build/qtloader.js build/qtlogo.svg site/

# the factory screens shown behind the "Factory V1.5.1" tab
mkdir -p site/before
for s in 01_home_profiles 02_home_brewing 03_quick_tiles 03b_quick_making \
         04_manual 05_manual_running 06_profile_editor 30_menu_main \
         52_project_temperature; do
    [ -f "../V151-stock/shots/$s.png" ] &&
        sips -Z 1024 "../V151-stock/shots/$s.png" --out "site/before/$s.png" > /dev/null 2>&1
done

echo "site/ ready -- $(du -h site/h8ui.wasm | cut -f1) wasm. Run ./serve.sh"
