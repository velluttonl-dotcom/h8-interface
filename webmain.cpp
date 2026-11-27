// Browser build of the H8 interface.
//
// The same QML tree and the same mock view-models as the desktop harness, but
// everything is compiled into the binary (a wasm page has no filesystem) and
// there is no screenshot automation — the person in the browser drives the UI.
#include <QGuiApplication>
#include <QSurfaceFormat>
#include <QQmlApplicationEngine>
#include <QQmlEngine>
#include <QQmlComponent>
#include <QQmlContext>
#include <QQmlError>
#include <QMetaObject>
#include <QMetaProperty>
#include <QTranslator>
#include <QDebug>
#include <emscripten.h>

int main(int argc, char *argv[])
{
    qputenv("QT_QUICK_CONTROLS_STYLE", "Basic");
    // Small icons came out as noise and the chart grew streaks of uninitialised
    // memory. Qt packs small textures into one atlas and uploads each as a
    // sub-rectangle, which needs GL_UNPACK_ROW_LENGTH — absent from WebGL 1,
    // where those uploads land as garbage. Asking for an ES 3 context gets a
    // WebGL 2 one, where the uploads are correct.
    //
    // Two things that look like fixes are not: a 1x1 atlas divides by zero
    // inside Qt's allocator and kills the instance on the next click, and
    // Qt Quick's software renderer crashes at startup in Qt 5.15's wasm port.
    //
    // Shrinking the atlas to 64x64 was a third. It kept most icons out of the
    // atlas, but anything under a quarter of it still went in -- the 8x14
    // chevrons came out as coloured noise -- and the browser then died inside
    // free() after a few taps: the bad upload was writing past its buffer and
    // corrupting the heap, after which every call trapped and the screen froze.
    //
    // The atlas is left at its normal size and switched off instead:
    // QSG_ATLAS_SIZE_LIMIT is the size above which Qt declines to atlas a
    // texture, so 0 keeps every texture out of it. Each small image costs its
    // own texture and draw call, which this interface can easily afford.
    qputenv("QSG_ATLAS_SIZE_LIMIT", "0");

    QSurfaceFormat fmt = QSurfaceFormat::defaultFormat();
    fmt.setRenderableType(QSurfaceFormat::OpenGLES);
    fmt.setMajorVersion(3);
    fmt.setMinorVersion(0);
    QSurfaceFormat::setDefaultFormat(fmt);
    // no render thread in wasm
    qputenv("QSG_RENDER_LOOP", "basic");
    QGuiApplication app(argc, argv);

    static QTranslator tr;
    if (tr.load(":/language/en_US.qm")) app.installTranslator(&tr);

    QQmlApplicationEngine engine;
    engine.addImportPath("qrc:/qmlstubs");

    // The Bluetooth scale is driven by a helper program that serves
    // 127.0.0.1:8765. That exists on the machine, and when this build is
    // served from localhost, but never on a web page: the browser refuses a
    // loopback request from an https origin, so each poll turns into a blocked
    // request and a console error, every three seconds, for ever. The QML is
    // told where it is running and stops asking when there is nobody to ask.
    const char *host = emscripten_run_script_string("location.hostname");
    engine.rootContext()->setContextProperty("WebHost", QString::fromUtf8(host ? host : ""));

    // Build the mock view-models and expose them as context properties, the way
    // the firmware exposes the real C++ ones.
    QQmlComponent mocks(&engine, QUrl("qrc:/mocks/Mocks.qml"));
    if (mocks.isError()) {
        for (const QQmlError &e : mocks.errors()) qWarning() << e.toString();
        qFatal("mocks failed to compile");
    }
    QObject *m = mocks.create();
    if (!m) qFatal("mocks failed to instantiate");
    // The view-models are handed to QML as context properties: raw pointers
    // the JavaScript collector cannot see, to objects QML itself owns. Give
    // them a C++ parent and C++ ownership so nothing can ever collect them
    // while the interface still points at them. (A precaution -- the freeze
    // turned out to be failed network requests; see patch_scalehost.py.)
    m->setParent(&app);
    QQmlEngine::setObjectOwnership(m, QQmlEngine::CppOwnership);

    const QMetaObject *mo = m->metaObject();
    for (int i = mo->propertyOffset(); i < mo->propertyCount(); ++i) {
        const QMetaProperty p = mo->property(i);
        QString name = QString::fromLatin1(p.name());
        if (!name.startsWith("vm")) continue;         // vmFoo -> context property "Foo"
        QVariant v = p.read(m);
        if (v.canConvert<QObject *>() && v.value<QObject *>()) {
            QObject *o = v.value<QObject *>();
            QQmlEngine::setObjectOwnership(o, QQmlEngine::CppOwnership);
            if (!o->parent()) o->setParent(m);
            engine.rootContext()->setContextProperty(name.mid(2), o);
        } else {
            engine.rootContext()->setContextProperty(name.mid(2), v);
        }
    }

    QObject::connect(&engine, &QQmlApplicationEngine::warnings,
                     [](const QList<QQmlError> &ws) {
                         for (const QQmlError &e : ws) qWarning() << "LOAD:" << e.toString();
                     });
    engine.load(QUrl("qrc:/main/main.qml"));
    if (engine.rootObjects().isEmpty()) {
        qWarning() << "no root objects";
        return 1;
    }
    return app.exec();
}
