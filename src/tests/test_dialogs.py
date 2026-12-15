from pathlib import Path
from unittest.mock import patch
import tempfile
import unittest
import time
import numpy as np
import soundfile as sf
from PySide6.QtWidgets import QApplication,QDialog,QDateEdit,QLineEdit
from PySide6.QtCore import QSettings, Qt, QTimer
from PySide6.QtTest import QTest
from desktop import Window,STYLE
from dialogs import ReportInfo,ProfileEditor
from experiments import DOOR,RESPONSE,DECAY,Field,Calculation,DEFAULT_OUTPUT


class FormFlow(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app=QApplication.instance() or QApplication([])
        cls.app.setStyle('Fusion')
        cls.app.setStyleSheet(STYLE)

    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name).resolve()
        self.cfg=QSettings(str(self.root/'settings.ini'),QSettings.IniFormat)
        self.win=Window(self.cfg)
        self.win.setAttribute(Qt.WA_DontShowOnScreen,True)
        self.win.show()
        self.app.processEvents()
        self.addCleanup(self.win.close)

    def test_new_default_and_cancel(self):
        w=self.win
        self.assertEqual(w.out,DEFAULT_OUTPUT)
        self.assertEqual(w.profile.name,'通用频谱')
        w.select_profile(DOOR)
        self.assertIn('ToneTrace',w.windowTitle())
        self.assertFalse(w.findChildren(QDateEdit))
        w.out=self.root/'out'
        w.imported([self.root/'Session_20261001_010203'/'D120cm_65cm_1.25deg_500Hz_l0cm.wav'])
        issued=[]
        def cancel(d):
            d.setAttribute(Qt.WA_DontShowOnScreen,True)
            d.show();self.app.processEvents()
            issued.append(d.date.text())
            self.assertLessEqual((d.frameGeometry().center()-w.frameGeometry().center()).manhattanLength(),2)
            d.hum.setText('999');d.submit.click()
            self.assertIn('相对湿度',d.message.text())
            self.assertIsNone(d.meta)
            d.cancel.click();return d.result()
        with patch.object(ReportInfo,'exec',cancel):w.generate()
        self.assertEqual(issued,['2026-10-01'])
        self.assertFalse(w.out.exists())
        self.assertIsNone(w.last_meta)
        self.assertIsNone(w.result)
        self.assertFalse(w.busy)

    def test_editor_capture_and_persistence(self):
        w=self.win
        def save(d):
            d.setAttribute(Qt.WA_DontShowOnScreen,True);d.show();self.app.processEvents()
            d.name.setText('试验A')
            d.add_field(Field('样品','','文本'));d.add_field(Field('频率','Hz'))
            d.add_field(Field('参考值','dBFS','公共数值'))
            d.fill_template();d.sample.setText('玻璃_500Hz.wav')
            self.assertEqual(d.template.text(),'{样品}_{频率}')
            self.assertIn('玻璃',d.preview_label.text())
            d.mode.setCurrentIndex(1);d.target.setText('频率')
            d.add_calc(Calculation('相对值(x)','','x - 参考值'))
            d.add_calc(Calculation('差值','dB','相对值(幅值)'))
            d.save_btn.click()
            return d.result()
        with patch.object(ProfileEditor,'exec',save):w.edit_profile(True)
        self.assertEqual(w.profile.name,'试验A')
        self.assertFalse(w.attach_panel.isVisible())
        self.assertEqual(w.grid.horizontalHeaderItem(6).text(),'差值 / dB')
        target=self.root/'玻璃_500Hz.wav'
        sf.write(target,.1*np.sin(2*np.pi*500*np.arange(8000)/8000),8000,subtype='FLOAT')
        w.imported([target]);w.out=self.root/'reports'
        def fill(d):
            self.assertEqual(d.title.text(),'试验A实验报告')
            d.submit.click();self.assertIn('参考值',d.message.text())
            d.params['参考值'].setText('-30');d.title.setText('相对值演示');d.submit.click();return d.result()
        with patch.object(ReportInfo,'exec',fill):w.generate()
        limit=time.monotonic()+25
        while w.busy and time.monotonic()<limit:
            self.app.processEvents();time.sleep(.01)
        self.assertTrue(w.last_report.is_file())
        self.assertIn('试验A',w.last_report.name)
        self.assertEqual(w.grid.item(0,0).text(),'W01')
        self.assertAlmostEqual(float(w.grid.item(0,6).text()),10,places=5)
        self.assertEqual(w.last_meta.title,'相对值演示')
        self.cfg.sync()
        again=Window(QSettings(str(self.root/'settings.ini'),QSettings.IniFormat))
        self.assertEqual(w.profile,again.profile)
        again.close()
        w.select_profile(DOOR)
        self.assertIsNone(w.last_meta)
        self.assertIsNone(w.result)
        self.assertTrue(w.attach_panel.isVisible())

    def test_mixed_days_and_custom_batch_value(self):
        w=self.win;w.select_profile(DECAY.name)
        w.imported([self.root/f'Session_202612{day}_120000'/'测量.wav' for day in ('11','13')])
        d=ReportInfo(w);self.assertTrue(d.mixed);d.params['分界时间'].setText('1.25')
        d.submit.click();self.assertIsNone(d.meta)
        d.approve.setChecked(True);d.submit.click();self.assertEqual(d.meta.parameters,(('分界时间','1.25'),))
        self.assertEqual(d.meta.day.isoformat(),'2026-12-11')

    def test_gui_mutation_editor(self):
        w=self.win;d=ProfileEditor(w,RESPONSE)
        d.setAttribute(Qt.WA_DontShowOnScreen,True); d.show();self.app.processEvents()
        d.tabs.setCurrentIndex(2);self.app.processEvents()
        cell=d.calcs.item(2,2);d.calcs.setCurrentItem(cell);d.calcs.editItem(cell);self.app.processEvents()
        editor=next(v for v in d.calcs.findChildren(QLineEdit) if v.isVisible())
        editor.setText('340 / 主频');QTest.keyClick(editor,Qt.Key_Return);self.app.processEvents()
        self.assertEqual(d.read().formulas[-1].expression,'340 / 主频')
        d.calcs.item(2,2).setText('xxx / 主频');d.save_btn.click()
        self.assertIsNone(d.value);self.assertIn('xxx',d.status.text());d.reject()

    def test_preserve_other_profiles_and_guard_export(self):
        import json
        from dataclasses import asdict,replace
        original=replace(RESPONSE,name='声学　实验')
        self.cfg.setValue('profiles', json.dumps([{'unexpected':'data'},asdict(original)],ensure_ascii=False))
        w=Window(self.cfg)
        self.addCleanup(w.close)
        self.assertEqual(w.profiles[original.name],original)
        d=ProfileEditor(w,original)
        sample=self.root/'文件.wav'
        sample.write_bytes(b'keep')
        with patch('dialogs.QFileDialog.getSaveFileName',return_value=(str(sample),'')):
            d.export()
        self.assertIn('.json',d.status.text())
        self.assertEqual(sample.read_bytes(),b'keep')
        dest=sample.with_suffix('.json')
        with patch('dialogs.QFileDialog.getSaveFileName',return_value=(str(dest),'')):
            d.export()
        self.assertEqual(json.loads(dest.read_text('utf-8'))['name'],original.name)
        d.reject()
