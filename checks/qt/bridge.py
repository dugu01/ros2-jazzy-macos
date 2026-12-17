#!/usr/bin/env python3
"""Exercise a real qt_gui_cpp plugin context against an offscreen Python widget."""

import os
from pathlib import Path
import platform
import subprocess
import sys
import unittest


class QtBridge(unittest.TestCase):
    def test_widget_and_plugin_callback(self):
        self.assertEqual((platform.system(), platform.machine()), ('Darwin', 'arm64'))
        os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
        sys.SELECT_QT_BINDING = 'pyqt'
        from python_qt_binding import QT_BINDING, QtCore, QtWidgets
        from qt_gui_cpp import libqt_gui_cpp_sip
        from qt_gui_cpp.cpp_binding_helper import qt_gui_cpp

        self.assertEqual(QT_BINDING, 'pyqt')
        self.assertIs(qt_gui_cpp, libqt_gui_cpp_sip.qt_gui_cpp)
        path = Path(libqt_gui_cpp_sip.__file__)
        print(f'Testing {path}', flush=True)
        subprocess.run(['xcrun', 'lipo', '-verify_arch', 'arm64', str(path)], check=True)
        linkage = subprocess.check_output(['otool', '-L', str(path)], text=True)
        for library in ('libqt_gui_cpp', 'libQt5Widgets', 'libQt5Core'):
            self.assertIn(library, linkage)
        self.assertNotIn('libpython', linkage)

        events = []

        class Host(QtCore.QObject):
            @QtCore.Slot(QtWidgets.QWidget)
            def add_widget(self, widget):
                events.append(('add', widget))

            @QtCore.Slot(QtWidgets.QWidget)
            def remove_widget(self, widget):
                events.append(('remove', widget))

            @QtCore.Slot()
            def close_plugin(self):
                events.append(('close', None))

        app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
        self.assertEqual(app.platformName(), os.environ['QT_QPA_PLATFORM'])
        host = Host()
        args = ['--name', 'bridge-λ']
        context = qt_gui_cpp.PluginContext(host, 37, args)
        self.assertEqual(context.serialNumber(), 37)
        self.assertEqual(context.argv(), args)
        button = QtWidgets.QPushButton('Bridge')
        button.clicked.connect(lambda: events.append(('click', button)))
        context.addWidget(button)
        button.click()
        app.processEvents()
        self.assertFalse(button.grab().isNull())
        context.removeWidget(button)
        context.closePlugin()
        self.assertEqual(events, [
            ('add', button), ('click', button), ('remove', button), ('close', None)])
        # Release the wrapped object before its QObject parent.
        del context


if __name__ == '__main__':
    unittest.main()
