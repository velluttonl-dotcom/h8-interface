TEMPLATE = app
TARGET = h8ui
QT += quick qml quickcontrols2 svg
CONFIG += c++11
SOURCES += webmain.cpp
RESOURCES += resources.qrc

# The embedded UI resources need about 21 MB, well over the 16 MB Qt's wasm
# mkspec asks for by default; growth is allowed so a long session cannot wedge.
QMAKE_LFLAGS += -s TOTAL_MEMORY=268435456 -s ALLOW_MEMORY_GROWTH=1
