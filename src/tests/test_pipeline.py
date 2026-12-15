import datetime
import hashlib
import math
import tempfile
import unittest
from pathlib import Path

import numpy as np
import soundfile as sf

from analysis import (Metadata,Condition,Batch,Measurement,Peak,Stopped,parse,measure,
                      analyze,background,discover,session_date,is_noise)
from report import export_pdf,plan,data_tables


class Cases(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name).resolve()
        self.meta = Metadata(datetime.date(2025,3,16),temp='22.5',humidity='45')

    def wave(self,name='D120cm_65cm_1.25deg_500Hz_l0cm.wav',hz=500,rate=48000,seconds=13,level=.1,third=0,stereo=False):
        t = np.arange(round(rate*seconds))/rate
        x = level*np.sin(2*np.pi*t*hz)+third*np.sin(2*np.pi*t*hz*3)
        if stereo:
            x = np.column_stack((np.zeros_like(x),x))
        path = self.root/name
        sf.write(path,x,rate,subtype='FLOAT')
        return path

    def test_parse(self):
        self.assertEqual(parse(Path('D45.2cm_107.5cm_1.37deg_1000Hz_l0cm.WAV')),Condition(45.2,107.5,0,0,1000))
        self.assertEqual(parse(Path('D60cm_80cm_2.6°_250.5Hz_L15cm.wav')),Condition(60,80,15,2.6,250.5))
        self.assertEqual(parse(Path('150_87_1.60_500_10.wav')),Condition(150,87,10,1.6,500))
        for bad in ['10_5_3_0_10.wav','noise.wav','D1cm_1cm_20deg_500Hz.wav','1_2_-3_500_10.wav','1_2_3_500_10.zip']:
            with self.assertRaises(ValueError):
                parse(Path(bad))

    def test_session(self):
        self.assertEqual(session_date(self.root/'Session_20250316_140000'/'file.wav'),self.meta.day)
        self.assertIsNone(session_date(self.root/'file.wav'))
        self.assertTrue(is_noise(Path('底噪声.WAV')))

    def test_dominant_third_harmonic(self):
        p = self.wave(level=.1,third=.65)
        row = measure(p,self.meta)
        self.assertAlmostEqual(row.peak.hz,500,delta=.015)
        self.assertAlmostEqual(row.peak.db,-20,delta=.36)
        self.assertEqual(row.points,262144)
        self.assertEqual(row.condition.angle,0.)

    def test_coherent_fullscale_and_offset(self):
        p = self.wave('0_87_1_750_1.wav',hz=750,level=.25)
        row = measure(p,self.meta)
        self.assertAlmostEqual(row.peak.hz,750,places=5)
        self.assertAlmostEqual(row.peak.db,20*math.log10(.25),places=5)
        shifted = measure(self.wave(hz=500.49,rate=44100),self.meta)
        self.assertAlmostEqual(shifted.peak.hz,500.49,delta=.015)

    def test_crop_and_channel(self):
        p = self.wave('123_80_2_500_9.wav',rate=8000,seconds=15,stereo=True)
        x,sr = sf.read(p)
        x[:sr*3,1] = 0
        x[13*sr:,1] = 0
        sf.write(p,x,sr,subtype='FLOAT')
        original = hashlib.sha256(p.read_bytes()).digest()
        with self.assertRaises(ValueError):
            measure(p,self.meta)
        row = measure(p,Metadata(channel=2))
        self.assertEqual(row.points,80000)
        self.assertAlmostEqual(row.peak.db,-20,places=5)
        self.assertEqual(hashlib.sha256(p.read_bytes()).digest(),original)

    def test_reject_noise_short_and_wrong_tone(self):
        p = self.wave(seconds=12.99)
        with self.assertRaisesRegex(ValueError,'至少'):
            measure(p,self.meta)
        with self.assertRaisesRegex(ValueError,'谱峰'):
            measure(self.wave(hz=1500),self.meta)
        with self.assertRaisesRegex(ValueError,'声道'):
            measure(self.wave(),Metadata(channel=2))
        with self.assertRaisesRegex(ValueError,'可分析范围'):
            measure(self.wave('1_2_3_4000_10.wav',rate=8000),self.meta)
        sf.write(p,np.random.default_rng(11).normal(0,.02,13*48000),48000)
        with self.assertRaisesRegex(ValueError,'谱峰'):
            measure(p,self.meta)

    def test_duplicates_skip_backups_and_errors(self):
        p = self.wave()
        (self.root/'_backup').mkdir()
        (self.root/'_backup'/'backup.wav').write_bytes(b'invalid')
        (self.root/'foo.txt').write_text('test')
        self.assertEqual(discover([p,self.root]),[p])
        invalid = self.root/'bad.wav'
        invalid.write_bytes(b'invalid')
        other = self.root/'120_65_0_500_0.wav'
        other.write_bytes(p.read_bytes())
        result = analyze(discover([self.root]),self.meta)
        self.assertEqual(len(result.rows),2)
        self.assertEqual(len(result.errors),1)
        self.assertEqual(len(list(data_tables(result))),2)
        self.assertTrue(result.warnings)
        with self.assertRaises(Stopped):
            analyze([p],self.meta,cancelled=lambda:True)

    def test_background(self):
        p = self.wave('底噪声.wav',hz=20,seconds=16.1)
        result=background(p,self.meta,[500,750,1000])
        self.assertEqual(result.start_frame,252928)
        self.assertEqual(len(result.rows),4)
        self.assertAlmostEqual(result.rows[0][1].hz,20,places=5)
        self.assertAlmostEqual(result.rows[0][1].db,-20,places=4)
        self.assertEqual(result.rows[1][1].hz,500)

    def test_report_preserves_files(self):
        batch = analyze([self.wave()],self.meta)
        one = export_pdf(batch,self.meta,self.root)
        before = one.read_bytes()
        two = export_pdf(batch,self.meta,self.root)
        self.assertEqual(one.name,'实验报告-Sound Isolation-2025年3月16日.pdf')
        self.assertNotEqual(one,two)
        self.assertEqual(one.read_bytes(),before)
        self.assertTrue(before.startswith(b'%PDF'))
        self.assertEqual(len(plan(batch)),1)
        self.assertFalse(list(self.root.glob('*.tmp')))
        with self.assertRaises(ValueError):
            export_pdf(Batch(),self.meta,self.root)

    def test_multiple_receivers_and_missing_cells(self):
        batch = Batch()
        for i in range(31):
            for f in (500,750,1000,1300,1500):
                if i==2 and f==750:
                    continue
                row = Measurement(Path('test.wav'),Condition(151,70,i,2.1,f),Peak(f,-20.),48000,262144,1)
                batch.rows.append(row)
        batch.rows.append(Measurement(Path('other.wav'),Condition(180,70,0,0,500),Peak(500,-24.),48000,262144,1))
        pages = plan(batch)
        self.assertGreater(len(pages),1)
        cells = []
        for kind,first,tables in pages:
            for y,n,tab in tables:
                self.assertLessEqual(y+tab.size(),786)
                self.assertIn('测点距门',tab.caption)
                cells.extend(d for r in tab.rows for d in r[2:])
        self.assertIn('—',cells)
        self.assertEqual(sum(t!='—' for t in cells),3*len(batch.rows))
        self.assertCountEqual([t for t in cells if t.startswith('W')],
                              [f'W{i:02d}' for i in range(1,len(batch.rows)+1)])
        self.assertTrue(export_pdf(batch,self.meta,self.root).is_file())

    def test_validation(self):
        for kw in ({'start':-1},{'humidity':'102'},{'temp':'abc'},{'group':''}):
            with self.assertRaises(ValueError):
                Metadata(**kw).validate()


if __name__=='__main__':
    unittest.main()
