"""Filename language and cross-references are independent of the DSP implementation."""
import tempfile
import unittest
from pathlib import Path

import numpy as np
import soundfile as sf

from analysis import (Metadata, Condition, Batch, Measurement, Model, Peak,
                      analyze, parse)
from filenames import DEFAULT_TEMPLATE, NAMED_TEMPLATE, EXAMPLE, compile_template
from main import batch_main
from report import (INDEX_BOTTOM, INDEX_TOP, Writer, data_tables, model_tables,
                    source_pages)


class Templates(unittest.TestCase):
    def test_backward_compatible_and_literal_ellipsis(self):
        for rule in (DEFAULT_TEMPLATE, NAMED_TEMPLATE, '{}_{}*_*{}_...',
                     '{}_{}*_*{}_{}_{}', 'D{}cm_{}cm_{}deg_{}Hz_l{}cm.WAV'):
            with self.subTest(rule=rule):
                self.assertEqual(parse(Path(EXAMPLE),rule), Condition(150,87,10,1.6,500))
        self.assertEqual(parse(Path('Ｄ１５０ＣＭ_８７cm_角度1.60°_750Hz_l0cm.wav'),
                               '{}_{}*_*{}_…'), Condition(150,87,0,0,750))

    def test_wildcards_literals_and_extra_segments(self):
        name = '[A1]_复测_D150cm_87扬声器_开角1.608deg_频率745.68Hz_l30cm_2026.wav'
        rule = '[A1]_*_D{}cm_{}*_*{}_频率{}Hz_l{}cm_*'
        self.assertEqual(parse(Path(name),rule),Condition(150,87,30,1.608,745.68))
        with self.assertRaisesRegex(ValueError,'第 1 段'):
            parse(Path(name.replace('[A1]','A')),rule)
        with self.assertRaisesRegex(ValueError,'有 9 段'):
            parse(Path(name.replace('复测','复测_02')),rule)

    def test_named_reordering_and_zero_override(self):
        rule = '{声源频率}_*_{木棍伸出长}_{门缝开合角}_{音响距离门位置}_{测量位置}'
        self.assertEqual(parse(Path('1200Hz_第3次_l0cm_1.37deg_S87cm_D145cm.wav'), rule),
                         Condition(145,87,0,0,1200))
        self.assertEqual(parse(Path('500_abc_30_2.37_174_150.wav'),rule),
                         Condition(150,174,30,2.37,500))

    def test_missing_duplicate_or_ambiguous(self):
        for bad in ('', 'x'*513, '{}_{}_{}', '{}__{}_...', '{}_{}_{}_{}_{}_{}',
                    '{其他}_{}_...', '{}_{}{}_...', '{测量位置}_{}_...',
                    '{测量位置}_{测量位置}', '{_{}_...', '{声源频率}_...'):
            with self.subTest(template=bad), self.assertRaises(ValueError):
                compile_template(bad)
        with self.assertRaisesRegex(ValueError,'多个候选'):
            parse(Path('D150cm_87cm_2.37deg_试2频500Hz_l10cm.wav'),'{}_{}_{}_*{}*_{}')
        for val in ('1.23456789','1.23.4','-12','1234567890'):
            with self.subTest(val=val), self.assertRaises(ValueError):
                parse(Path(f'150_87_{val}_500_30.wav'), '{}_{}_*{}*_...')

    def test_custom_batch_and_cli(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            p = root/'复测15_150_87音箱_角1.37_500Hz_l0cm.wav'
            t = np.arange(8000*13)/8000
            sf.write(p,.1*np.sin(2*np.pi*500*t) + .5*np.sin(2*np.pi*1500*t),8000)
            rule = '*_{}_{}*_*{}_...'
            self.assertTrue(analyze([p],Metadata()).errors)
            batch = analyze([p],Metadata(template=rule))
            self.assertFalse(batch.errors)
            self.assertEqual(batch.rows[0].condition.angle,0)
            self.assertAlmostEqual(batch.rows[0].peak.hz,500,places=3)
            self.assertEqual(batch_main([str(root),'--output',str(root),'--template',rule]),0)
            self.assertEqual(len(list(root.glob('*.pdf'))),1)


class Provenance(unittest.TestCase):
    def test_repeated_names_and_skipped_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            t = np.arange(8000*13)/8000
            for folder, gain in [('甲',.1),('乙',.3)]:
                (root/folder).mkdir()
                sf.write(root/folder/EXAMPLE, gain*np.sin(2*np.pi*500*t),8000)
            noise = root/'底噪声.wav'
            sf.write(noise,.03*np.sin(2*np.pi*20*t),8000)
            result = analyze([root/'乙'/EXAMPLE,root/'bad.wav',root/'甲'/EXAMPLE],Metadata(),noise)
            self.assertEqual(len(result.errors),1)
            tabs = list(data_tables(result))
            self.assertEqual([t.rows[0][-1] for t in tabs[:2]],['W01','W02'])
            self.assertEqual(tabs[2].source,'B01')
            self.assertNotEqual(tabs[0].rows[0][3], tabs[1].rows[0][3])
            entries = source_pages(result)[0]
            for i,(code,row) in enumerate(result.sourced()):
                self.assertIn(str(row.path.parent),''.join(entries[i*2].lines))
                ref = entries[i*2+1]
                self.assertEqual(ref.code,code)
                self.assertEqual(ref.lines,[row.path.name])
                self.assertEqual(ref.numbers[1:],tuple(tabs[i].rows[0][2:4]))
            self.assertEqual(entries[-1].code,'B01')
            self.assertEqual(entries[-1].lines,[noise.name])
            result.model = [Model(87,0,0,500,.1,20)]
            self.assertEqual(len(next(model_tables(result)).rows[0]),4)
            payload = Writer(Metadata()).render(result)
            self.assertEqual(payload.count(b'/Subtype /Link'),6)
            self.assertNotIn(b'/URI',payload)

    def test_long_names_paginate_and_retain_all_rows(self):
        root = Path('D:/实验')/('很长的文件夹名'*25)
        batch = Batch()
        for i in range(112):
            p = root/(f'第{i}次_'+'样本'*58+'_'+EXAMPLE)
            cond = Condition(150,87,i,1.6,500)
            batch.rows.append(Measurement(p,cond,Peak(500+i/100,-20.),48000,262144,1))
        pages = source_pages(batch)
        self.assertGreater(len(pages),1)
        names = {}
        for page in pages:
            self.assertLessEqual(INDEX_TOP + sum(e.height for e in page),INDEX_BOTTOM)
            self.assertEqual(page[0].code,'')
            self.assertEqual(''.join(page[0].lines),'目录：'+str(root))
            for e in page[1:]:
                names[e.code] = ''.join(e.lines)
        self.assertEqual(names,{code:r.path.name for code,r in batch.sourced()})
        pdf = Writer(Metadata()).render(batch)
        self.assertEqual(pdf.count(b'/Subtype /Link'),224)


if __name__=='__main__':
    unittest.main()
