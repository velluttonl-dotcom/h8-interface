"""Browser-only patch: stop polling the scale helper when nobody can answer.

Called by build.sh while it stages the UI, next to patch_mocks.py.

The scale is driven by bookoo_helper, which serves 127.0.0.1:8765. That is
there on the machine, and when this build is served from localhost, but never
on a web page -- a browser refuses a loopback request from an https origin, so
every poll becomes a blocked request and a console error, three seconds apart,
for as long as the page is open.

webmain.cpp hands QML the page's hostname as `WebHost`; the poll timer only
runs when that is a local one. Nothing here changes what the machine does:
this patch is applied to the staged copy for the browser build only, and with
no WebHost defined the timer runs exactly as it does today.
"""
import io

PATH = 'app/qml/g2/view/mainui/content/HotWaterMaking.qml'

OLD = '''    Timer {
        interval: idRoot.pouring && idRoot.connected ? 100 : (idRoot.helper ? 500 : 3000)
        repeat: true
        running: true
        onTriggered: idRoot.poll()
    }'''

NEW = '''    // Browser build: WebHost is the page's hostname, set from C++. A web page
    // has no helper to ask, and the browser blocks the request anyway.
    readonly property bool helperReachable:
        typeof WebHost === "undefined" || WebHost === "" ||
        WebHost === "localhost" || WebHost === "127.0.0.1"
    Timer {
        interval: idRoot.pouring && idRoot.connected ? 100 : (idRoot.helper ? 500 : 3000)
        repeat: true
        running: idRoot.helperReachable
        onTriggered: idRoot.poll()
    }'''


def main():
    s = io.open(PATH, encoding='utf-8-sig').read()
    if 'helperReachable' in s:
        print('  scale poll already tied to the page host')
        return
    if s.count(OLD) != 1:
        raise SystemExit('patch_scalehost: poll timer not found in ' + PATH)
    io.open(PATH, 'w', encoding='utf-8').write(s.replace(OLD, NEW))
    print('  tied the scale poll to the page host')


if __name__ == '__main__':
    main()
