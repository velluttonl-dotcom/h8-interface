"""Write resources.qrc for the WebAssembly build.

A wasm binary has no filesystem to read from, so everything the desktop harness
loads from disk — the UI tree, the mock view-models and the QML stubs — is
compiled into the executable instead.

    python3 mkqrc.py            # reads app/, writes resources.qrc
"""
import html
import os

HERE = os.path.dirname(os.path.abspath(__file__))
APP = os.path.join(HERE, 'app')


def walk(base, alias_prefix=''):
    """(alias, absolute path) for every file under base."""
    out = []
    for dirpath, _, files in os.walk(base):
        for f in sorted(files):
            if f == '.DS_Store':
                continue
            full = os.path.join(dirpath, f)
            alias = os.path.relpath(full, base).replace(os.sep, '/')
            out.append((alias_prefix + alias, full))
    return out


def main():
    entries = []
    # The UI tree: g0/g1/g2 are the firmware's three resource groups and their
    # contents sit at the root of the resource system, exactly as on the machine.
    for group in ('g0', 'g1', 'g2'):
        entries += walk(os.path.join(APP, 'qml', group))
    entries += walk(os.path.join(APP, 'mocks'), 'mocks/')
    entries += walk(os.path.join(APP, 'qmlstubs'), 'qmlstubs/')

    lines = ['<RCC>', '  <qresource prefix="/">']
    for alias, full in entries:
        lines.append('    <file alias="%s">%s</file>'
                     % (html.escape(alias), html.escape(full)))
    lines += ['  </qresource>', '</RCC>']
    open(os.path.join(HERE, 'resources.qrc'), 'w').write('\n'.join(lines) + '\n')
    print('resources.qrc:', len(entries), 'files')


if __name__ == '__main__':
    main()
