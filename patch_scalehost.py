"""Browser-only patch: never talk to the scale helper when nobody can answer.

Called by build.sh while it stages the UI, next to patch_mocks.py.

The scale is driven by bookoo_helper, which serves 127.0.0.1:8765. That is
there on the machine, and when this build is served from localhost, but never
on a web page.

A failed request is not harmless in this build. Qt 5.15's WebAssembly network
code writes to freed memory when a request fails -- connection refused, or
blocked by the browser, which refuses a loopback request from an https page.
A few of those corrupt the heap badly enough that every later call traps and
the screen freezes. With the helper answering there are no failed requests and
no crash; without it -- every visitor to the web page -- the startup poll, the
history load, the settings save and the shot log each did damage.

webmain.cpp hands QML the page's hostname as `WebHost`. When it is not a local
one, nothing is sent at all: the poll timer stays off and every request path
answers "no helper" without touching the network. Nothing here changes what
the machine does: the patch only touches the staged copy for the browser
build, and with no WebHost defined every path runs exactly as before.
"""
import io

PATH = 'app/qml/g2/view/mainui/content/HotWaterMaking.qml'

EDITS = [
    # the poll timer
    ('''    Timer {
        interval: idRoot.pouring && idRoot.connected ? 100 : (idRoot.helper ? 500 : 3000)
        repeat: true
        running: true
        onTriggered: idRoot.poll()
    }''',
     '''    // Browser build: WebHost is the page's hostname, set from C++. A web page
    // has no helper to ask, and a failed request corrupts the wasm heap.
    readonly property bool helperReachable:
        typeof WebHost === "undefined" || WebHost === "" ||
        WebHost === "localhost" || WebHost === "127.0.0.1"
    Timer {
        interval: idRoot.pouring && idRoot.connected ? 100 : (idRoot.helper ? 500 : 3000)
        repeat: true
        running: idRoot.helperReachable
        onTriggered: idRoot.poll()
    }'''),
    # the poll itself -- also run once from Component.onCompleted
    ('''    function poll() {
''',
     '''    function poll() {
        if (!idRoot.helperReachable) return     // browser build: no helper here
'''),
    # tare / connect / disconnect
    ('''    function get(path, done) { idRoot.request(path, done).send() }''',
     '''    function get(path, done) {
        if (!idRoot.helperReachable) return     // browser build: no helper here
        idRoot.request(path, done).send()
    }'''),
    # storage and logging: kvGet, kvPut, logAppend
    ('''    function xhr(method, path, text, done) {
        var x = new XMLHttpRequest()''',
     '''    function xhr(method, path, text, done) {
        if (!idRoot.helperReachable) {          // browser build: "no helper", nothing sent
            if (done) Qt.callLater(function () { done(0, "") })
            return
        }
        var x = new XMLHttpRequest()'''),
]


def main():
    s = io.open(PATH, encoding='utf-8-sig').read()
    applied = 0
    for old, new in EDITS:
        if new in s:
            continue
        if s.count(old) != 1:
            raise SystemExit('patch_scalehost: expected text not found once in %s:\n%s'
                             % (PATH, old.splitlines()[0]))
        s = s.replace(old, new)
        applied += 1
    if applied:
        io.open(PATH, 'w', encoding='utf-8').write(s)
        print('  tied every helper request to the page host (%d edits)' % applied)
    else:
        print('  helper requests already tied to the page host')


if __name__ == '__main__':
    main()
