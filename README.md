# The new interface, in a browser

The real screen software — the same QML the machine runs, with the same mock
view-models the desktop harness uses — compiled to WebAssembly with **Qt 5.15.2**,
the version on the machine. Nothing is re-implemented: what you click in the page
is the interface itself. The pump, sensors and scale are the simulator, so shots
run on a timer and the readings are invented.

## Run it

    ./serve.sh              # then open http://localhost:8800

A fresh clone already contains the built interface in `docs/demo/`, so this
works without the toolchains below.
    ./serve.sh --lan        # also prints the address for phones on the same wifi

A wasm page has to be served over HTTP — opening `site/index.html` from Finder
will not work.

## Getting the toolchains (only needed to rebuild)

Neither is committed; both land inside this folder and nothing is installed
system-wide.

    python3 -m venv venv && ./venv/bin/pip install aqtinstall
    ./venv/bin/aqt install-qt mac desktop 5.15.2 wasm_32 -O ./Qt

    git clone --depth 1 https://github.com/emscripten-core/emsdk.git
    cd emsdk && EMSDK_ARCH=x86_64 ./emsdk install 1.39.8 \
             && EMSDK_ARCH=x86_64 ./emsdk activate 1.39.8 && cd ..

`EMSDK_ARCH=x86_64` is deliberate: Emscripten 1.39.8 predates Apple silicon, so
it runs under Rosetta. `env.sh` also puts a `python` shim on PATH, which
`emcc` 1.39.8 expects.

## Rebuild it after a UI change

    ./build.sh              # re-stages toolchain/qml_UI9 and recompiles (~4 min)
    ./build.sh --quick      # only webmain.cpp changed

## If clicks do nothing

Qt fixes the screen's geometry when it starts and never remaps pointer
coordinates afterwards, so **resizing the window or changing the browser's zoom
while the page is open leaves every tap landing somewhere else** — it looks like
a dead interface. The page now watches for that and restarts the screen itself;
there is also a **Restart screen** button. A fresh load at any window size, and
at any zoom level, works.

## What the page offers

* **New interface · live** — the running UI. Pull a shot, edit a profile, open
  the menu; it behaves as it does on the machine.
* **Factory V1.5.1** — screenshots of the stock interface for the same screens,
  so the two can be compared side by side.

## The scale and saved state

`serve.sh` also starts `scale_sim.py` on port 8765 — the port the Bluetooth
helper uses on the machine. It serves the same endpoints, so in the browser:

* the Scale chip connects and reads out, and **Stop by → Weight** works;
* the weight follows the shot the UI is actually running (the UI logs
  `pour.start` / `pour.end`, and the simulator pours on those lines);
* history, profile shapes and settings persist in `simdata/`.

It is a simulated scale, not a real one, and it only answers on this Mac — a
phone on the same wifi sees the page but no scale.

## What the browser build changes, and why

These three changes apply to the browser copy in `app/` only. `toolchain/qml_UI9`
— what the machine gets — is untouched.

1. **Qt Quick Controls 1 imports dropped** from `CTimeInput.qml` and
   `CTimeInputWithoutInit.qml`. The wasm Qt has no Controls 1, and the import was
   already unused: both files build their fields out of Controls 2.
2. **No on-screen keyboard.** Qt's VirtualKeyboard keeps its QML inside a static
   plugin that a wasm link drops, so `main.qml`'s `InputPanel` is removed. A
   browser has a real keyboard, so text entry still works.
3. **Canvas painting.** Every `Canvas` paints immediately into an image (a wasm
   build has no render thread) and clears its buffer first — `ctx.reset()`
   restores the drawing state without clearing the pixels, and in a browser
   that buffer arrives full of old memory, which is what streaked the chart.
   The Scale glyph is redrawn with plain rectangles: at 24x18 even a cleared
   canvas came back as noise.

4. **Hot water, rinse and steam** (`patch_mocks.py`). The harness only ever
   pulled shots, so those three were empty stubs in the mock and the buttons
   did nothing. They now drive the state the machine reports — hot water and
   rinse move the content page, steam makes channel B busy — and Cancel stops
   whichever is running.

The binary also asks for an **OpenGL ES 3 context**, so the browser gives it
WebGL 2, and it **switches Qt's texture atlas off** with
`QSG_ATLAS_SIZE_LIMIT=0` — the size above which Qt declines to atlas a
texture, so zero keeps every texture out of it. Qt packs small textures into
one atlas and uploads each as a sub-rectangle, which needs
`GL_UNPACK_ROW_LENGTH` — absent from WebGL 1, where those uploads land as
garbage. That was the corrupted Test icon. On WebGL 2 the uploads are still
wrong here: icons came back as another texture's pixels and the progress ring
appeared twice.

Worse, the bad upload wrote past its buffer. The heap was corrupted, the next
`free()` trapped with *memory access out of bounds*, and from then on every
call trapped — the screen kept its last picture and stopped answering, which
is exactly what "it freezes after a few taps" looked like. Keeping textures
out of the atlas fixes the garbage and that crash.

**A second cause of the same freeze: failed network requests.** The UI talks to
the scale helper on `127.0.0.1:8765`, and Qt 5.15's wasm network code writes to
freed memory when a request fails. With the helper answering, nothing fails;
on the web page there is no helper (and the browser blocks a loopback request
from https anyway), so the startup poll, the history load, the settings save
and the shot log each corrupted the heap a little, and a few taps later — the
Stop-by sheet was the quickest way — the screen froze. `patch_scalehost.py`
ties every helper request to the page's host, which `webmain.cpp` passes in as
`WebHost`: served from anywhere but localhost, nothing is sent at all.

Tested on the network address (same conditions as the live site): five fresh
loads and a tour of every screen, the Stop-by sheet ten times and a full shot —
no traps and no requests. The page also watches for a trap burst (four in four
seconds) and restarts the screen rather than leave it dead; a single trap is
ignored, since one can happen while the page starts up and the interface
carries on.

Three things that look like fixes but are not: a **1x1** texture atlas divides
by zero inside Qt's allocator and kills the instance on the next click; a
**64x64** atlas looks like it keeps icons out, but anything under a quarter of
it still goes in — the 8x14 chevrons came out as coloured noise and the heap
crash stayed; and Qt Quick's software renderer crashes at startup in Qt 5.15's
wasm port.

Worth knowing for the machine build: Canvas is rasterised on the CPU on the
i.MX6UL, so the rectangle version of that glyph would be cheaper there too — not
applied, since the machine build is being changed one problem at a time.

## Layout

    build.sh     stage the UI, compile, assemble site/
    serve.sh     local web server
    env.sh       Emscripten + Qt paths (EMSDK_ARCH=x86_64: emsdk 1.39.8 predates
                 Apple silicon, so it runs under Rosetta; shim/python gives it
                 the `python` on PATH that emcc 1.39.8 expects)
    mkqrc.py     writes resources.qrc — a wasm binary has no filesystem, so the
                 QML, mocks and stubs are all compiled in
    webmain.cpp  loads the mocks and main.qml; no screenshot automation
    h8web.pro    qmake project (TOTAL_MEMORY raised: 21 MB of embedded resources)
    app/         the staged copy of the UI, regenerated by build.sh
    build/       object files and the linked h8ui.js / h8ui.wasm
    site/        what gets served: index.html, the wasm, before/*.png
    Qt/, emsdk/  the toolchains, downloaded here, nothing installed system-wide

## Hosting it

`site/` is a static folder — any static host will serve it. The wasm is 25 MB
(about 8 MB over the wire once the server gzips it), which rules out hosts with a
small per-file cap. It needs no server-side code.
