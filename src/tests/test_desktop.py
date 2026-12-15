"""Hidden-window integration test of the automatic drag/drop path on Windows."""
import tempfile
import time
import unittest
from pathlib import Path

import numpy as np
import soundfile as sf
from PySide6.QtCore import QMimeData,QPointF,QSettings,Qt,QUrl
from PySide6.QtGui import QDragEnterEvent,QDropEvent
from PySide6.QtWidgets import QApplication

from desktop import Window, STYLE, FilenameRules, ReportInfo
from filenames import DEFAULT_TEMPLATE
from unittest.mock import patch


class DesktopFlow(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        cls.app.styleHints().setColorScheme(Qt.ColorScheme.Light)
        cls.app.setStyle('Fusion')
        cls.app.setStyleSheet(STYLE)

    def auto_confirm(self):
        def fill(dialog):
            dialog.submit.click()
            return dialog.result()
        return patch.object(ReportInfo,'exec',fill)

    def test_template_preview_apply_and_restore(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            cfg = QSettings(str(root/'settings.ini'),QSettings.IniFormat)
            win = Window(cfg)
            win.select_profile('门缝隔音')
            win.setAttribute(Qt.WA_DontShowOnScreen,True)
            win.show()
            self.app.processEvents()
            template = '*_{}cm_{}*_*{}_...'
            paths = [root/'A_D150cm_87箱_角1.37_500Hz_l0cm.wav',
                     root/'B_D120cm_174箱_角2.37_750Hz_l30cm.wav']
            for p,hz in zip(paths,[500,750]):
                sf.write(p,.1*np.sin(2*np.pi*hz*np.arange(8000*13)/8000),8000)
            win.imported(paths)
            self.assertIn('未匹配',win.status.text())
            d = FilenameRules(win)
            d.editor.setText('{}_{}_{}')
            self.assertFalse(d.submit.isEnabled())
            d.editor.setText(template)
            self.assertTrue(d.submit.isEnabled())
            self.assertIn('2 / 2',d.summary.text())
            self.assertEqual([v.text() for v in d.fields],['150','87','0.00','500','0'])
            d.set_sample(1)
            self.assertEqual(d.fields[3].text(),'750')
            d.sample.setText('invalid.wav')
            self.assertEqual(d.fields[0].text(),'—')
            self.assertIn('规则', d.message.text())
            d.editor.setText('A_{}cm_{}*_*{}_...')
            self.assertIn('1 / 2',d.summary.text())
            d.next_bad()
            self.assertEqual(d.sample.text(), paths[1].name)
            d.reject()
            self.assertEqual(win.template,DEFAULT_TEMPLATE)
            def apply(dialog):
                dialog.editor.setText(template)
                dialog.submit.click()
                return dialog.result()
            with patch.object(FilenameRules,'exec',apply):
                win.rules_btn.click()
            self.assertEqual(win.paths, paths[::-1])
            self.assertEqual(cfg.value('template'),template)
            self.assertEqual(win.grid.item(0,6).text(), '750')
            win.out = root/'reports'
            with self.auto_confirm():
                win.generate()
            until = time.monotonic()+30
            while win.busy and time.monotonic()<until:
                self.app.processEvents()
                time.sleep(.01)
            self.assertFalse(win.busy)
            self.assertEqual(win.grid.item(0,0).text(),'W01')
            self.assertIn(str(paths[1]),win.grid.item(0,0).toolTip())
            self.assertEqual(win.grid.item(1,7).text(),'500.0000')
            self.assertTrue(win.last_report.is_file())
            other = Window(cfg)
            self.assertEqual(other.template,template)
            other.close()
            template = DEFAULT_TEMPLATE
            with patch.object(FilenameRules,'exec',apply):
                win.rules()
            self.assertIsNone(win.result)
            self.assertIsNone(win.last_report)
            self.assertEqual(win.grid.item(0,0).text(),'—')
            self.assertEqual(cfg.value('template'),DEFAULT_TEMPLATE)
            win.close()

    def test_automatic_drop(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            folder = root/'Session_20250316_103000'
            folder.mkdir()
            p = folder/'D120cm_65cm_1.25deg_500Hz_l0cm.wav'
            sf.write(p,.1*np.sin(2*np.pi*500*np.arange(8000*13)/8000),8000)
            cfg = QSettings(str(root/'settings.ini'),QSettings.IniFormat)
            win = Window(cfg)
            win.select_profile('门缝隔音')
            win.setAttribute(Qt.WA_DontShowOnScreen,True)
            win.show()
            self.app.processEvents()
            win.out = root/'reports'
            win.auto.setChecked(True)
            confirmer=self.auto_confirm()
            confirmer.start()
            self.addCleanup(confirmer.stop)
            mime = QMimeData()
            mime.setUrls([QUrl.fromLocalFile(str(folder)),QUrl.fromLocalFile(str(p))])
            enter = QDragEnterEvent(QPointF(400,300),Qt.CopyAction,mime,Qt.LeftButton,Qt.NoModifier)
            self.app.sendEvent(win,enter)
            self.assertTrue(enter.isAccepted())
            drop = QDropEvent(QPointF(400,300),Qt.CopyAction,mime,Qt.LeftButton,Qt.NoModifier)
            self.app.sendEvent(win,drop)
            self.assertTrue(drop.isAccepted())
            until = time.monotonic()+30
            while win.busy and time.monotonic()<until:
                self.app.processEvents()
                time.sleep(.01)
            self.assertFalse(win.busy)
            self.assertEqual(win.grid.rowCount(),1)
            self.assertEqual(win.grid.item(0,0).text(),'W01')
            self.assertEqual(win.grid.item(0,1).text(),p.name)
            self.assertEqual(win.grid.item(0,4).text(),'0.00')
            self.assertEqual(win.grid.item(0,7).text(),'500.0000')
            self.assertTrue(win.last_report.is_file())
            self.assertEqual(win.last_report.name,'实验报告-Sound Isolation-2025年3月16日.pdf')
            self.assertEqual(win.hist.rowCount(),1)
            win.reset()
            self.assertEqual(win.paths,[])
            self.assertFalse(win.auto.isChecked())
            win.close()


if __name__=='__main__':
    unittest.main()
