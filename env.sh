# Environment for the WebAssembly build of the H8 UI.
export WEB=/Users/amro/Desktop/H8-newUI/builds/WEB
export EMSDK_ARCH=x86_64
export PATH="$WEB/shim:$PATH"          # emcc 1.39.8 wants a `python` on PATH
source "$WEB/emsdk/emsdk_env.sh" >/dev/null 2>&1
export QTWASM="$WEB/Qt/5.15.2/wasm_32"
export PATH="$QTWASM/bin:$PATH"
