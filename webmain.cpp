// Browser build of the H8 interface.
//
// The same QML tree and the same mock view-models as the desktop harness, but
// everything is compiled into the binary (a wasm page has no filesystem) and
// there is no screenshot automation — the person in the browser drives the UI.
#include <QGuiApplication>
#include <QSurfaceFormat>
#include <QQmlApplicationEngine>
#include <QQmlComponent>
#include <QQmlContext>
#include <QQmlError>
#include <QMetaObject>
#include <QMetaProperty>
#include <QTranslator>
#include <QDebug>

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
    // Even on WebGL 2 the shared texture atlas misplaces small textures here:
    // an icon came back as another texture's pixels and the progress ring was
    // duplicated beside itself. Qt only atlases textures smaller than a
    // quarter of the atlas, so a small atlas keeps icons out of it. It must not
    // be 1x1 — that divides by zero in Qt's allocator and kills the instance.
    qputenv("QSG_ATLAS_WIDTH", "64");
    qputenv("QSG_ATLAS_HEIGHT", "64");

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

    // Build the mock view-models and expose them as context properties, the way
    // the firmware exposes the real C++ ones.
    QQmlComponent mocks(&engine, QUrl("qrc:/mocks/Mocks.qml"));
    if (mocks.isError()) {
        for (const QQmlError &e : mocks.errors()) qWarning() << e.toString();
        qFatal("mocks failed to compile");
    }
    QObject *m = mocks.create();
    if (!m) qFatal("mocks failed to instantiate");

    const QMetaObject *mo = m->metaObject();
    for (int i = mo->propertyOffset(); i < mo->propertyCount(); ++i) {
        const QMetaProperty p = mo->property(i);
        QString name = QString::fromLatin1(p.name());
        if (!name.startsWith("vm")) continue;         // vmFoo -> context property "Foo"
        QVariant v = p.read(m);
        if (v.canConvert<QObject *>() && v.value<QObject *>())
            engine.rootContext()->setContextProperty(name.mid(2), v.value<QObject *>());
        else
            engine.rootContext()->setContextProperty(name.mid(2), v);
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
