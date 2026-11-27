"""Give the browser build's mock the actions the desktop harness never used.

Hot water, rinse and steam were empty stubs in Mocks.qml — the harness only
ever pulled shots, so pressing those buttons did nothing. In a browser they are
among the first things anyone presses, so they drive the same state the machine
reports: hot water and rinse move ContentViewModel.contentIndex (3 and 5),
steam makes channel B busy, and Cancel stops whichever is running.

Run by build.sh against the staged copy in app/; the harness mock is untouched.
"""
import io
import os
import sys

MOCKS = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'app', 'mocks', 'Mocks.qml')

STUBS = """        function startFlush() {}
        function startDefaultHotwater(i) {}
        function startDefaultSteam(i) {}"""

REAL = """        // Hot water, rinse and steam, which the desktop harness never pressed.
        property Timer _simpleTimer: Timer {
            repeat: false
            onTriggered: root.vmContentViewModel.contentIndex = 0
        }
        property Timer _steamTimer: Timer {
            repeat: false
            onTriggered: bev._steam(false)
        }
        function _steam(on) {
            var b = bev.currentChannelBBev; b.isMaking = on; bev.currentChannelBBev = b
            var c = root.vmContentViewModel.currentChannelBBev
            c.isMaking = on; root.vmContentViewModel.currentChannelBBev = c
        }
        function _busy() {
            return root.pourTimer.running || bev._simpleTimer.running || bev._steamTimer.running
        }
        function _runSimple(index, seconds) {
            if (bev._busy()) return
            root.vmContentViewModel.contentIndex = index
            bev._simpleTimer.interval = Math.round(seconds * 1000)
            bev._simpleTimer.restart()
        }
        function startFlush() { bev._runSimple(5, 4) }          // the group rinse
        function startDefaultHotwater(i) {
            var v = Number(i === 2 ? bev.hotwater2Volume.activeValue
                                   : bev.hotwaterVolume.activeValue)
            bev._runSimple(3, Math.max(3, v / 5))               // about 5 mL/s from the wand
        }
        function startDefaultSteam(i) {
            if (bev._busy()) return
            var s = Number(i === 2 ? bev.steam2Volume.activeValue : bev.steamVolume.activeValue)
            bev._steam(true)
            bev._steamTimer.interval = Math.round(Math.max(2, s) * 1000)
            bev._steamTimer.restart()
        }"""

OLD_CANCEL = "        function cancel(cat) { _stopPour() }"

NEW_CANCEL = """        function cancel(cat) {
            _stopPour()
            if (bev._simpleTimer.running) {
                bev._simpleTimer.stop()
                root.vmContentViewModel.contentIndex = 0
            }
            if (bev._steamTimer.running) { bev._steamTimer.stop(); bev._steam(false) }
        }"""


def main():
    s = io.open(MOCKS, encoding='utf-8-sig').read()
    if '_runSimple' in s:
        print('  mock already patched')
        return
    for needle in (STUBS, OLD_CANCEL):
        if needle not in s:
            sys.exit('patch_mocks: %r is not in Mocks.qml any more' % needle.strip()[:40])
    s = s.replace(STUBS, REAL).replace(OLD_CANCEL, NEW_CANCEL)
    io.open(MOCKS, 'w', encoding='utf-8').write(s)
    print('  hot water, rinse and steam implemented')


if __name__ == '__main__':
    main()
