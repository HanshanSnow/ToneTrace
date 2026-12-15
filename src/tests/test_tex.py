"""Paired exports must be editable, lossless, and safe around existing files."""
from datetime import date
from pathlib import Path
from dataclasses import replace
import tempfile
import unittest
from unittest.mock import patch

import report
from analysis import (Batch, Measurement, Condition, Peak, Background, Model,
                      CustomMeasurement, Metadata)
from experiments import Profile, Field, Calculation
from tex_report import escape


def fixture(folder, n=1):
    rows=[Measurement(folder/f'样品_{{B}}_#&%$~^{i}_{tone}Hz.wav',
          Condition(120,65,i,i*1.2,tone),Peak(tone+.25,-31.75),48000,262144,1)
          for i in range(n) for tone in (500,750,1000)]
    noise=Background(folder/'底噪声.wav',48000,960000,252928,262144,
                     [('最强峰',Peak(49.95,-55.25),Peak(49.94,-55.27))])
    model=[Model(60,1,0.85,tone,.012345,55.809) for tone in (500,750,1000)]
    meta=Metadata(date(2025,3,16), group='ToneTrace 示例',people='演示',temp='20.0',humidity='55')
    return Batch(rows,noise,model),meta


class Pair(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup)
        self.folder=Path(t.name);self.batch,self.meta=fixture(self.folder)
        self.stem=report.report_stem(self.meta)

    def export(self):
        return report.export_pdf(self.batch,self.meta,self.folder)

    def test_pair_round_trip_paths(self):
        pdf=self.export();tex=pdf.with_suffix('.tex')
        self.assertEqual(pdf,self.folder/(self.stem+'.pdf'))
        self.assertTrue(pdf.read_bytes().startswith(b'%PDF'))
        self.assertIn(r'\begin{document}',tex.read_text('utf-8'))
        self.assertEqual(set(self.folder.iterdir()),{pdf,tex})

    def test_existing_orphan_skips_both_names(self):
        first=self.folder/(self.stem+'.tex');first.write_text('edited locally')
        second=self.folder/(self.stem+' (2).pdf');second.write_bytes(b'prior PDF')
        pdf=self.export()
        self.assertEqual(pdf.stem,self.stem+' (3)');self.assertTrue(pdf.with_suffix('.tex').exists())
        self.assertEqual(first.read_text(),'edited locally');self.assertEqual(second.read_bytes(),b'prior PDF')
        self.assertEqual(len(list(self.folder.iterdir())),4)

    def test_rollback_when_pdf_publish_fails(self):
        publish=report._publish
        def fail(tmp,dest):
            if dest.suffix=='.pdf':raise PermissionError('blocked')
            publish(tmp,dest)
        with patch('report._publish',side_effect=fail),self.assertRaises(PermissionError):self.export()
        self.assertEqual(list(self.folder.iterdir()),[])

    def test_do_not_discard_concurrent_edits(self):
        publish=report._publish
        def fail(tmp,dest):
            if dest.suffix=='.pdf':
                dest.with_suffix('.tex').write_text('keep this')
                raise PermissionError('blocked')
            publish(tmp,dest)
        with patch('report._publish',side_effect=fail),self.assertRaises(PermissionError):self.export()
        self.assertEqual((self.folder/(self.stem+'.tex')).read_text(),'keep this')
        self.assertEqual(len(list(self.folder.iterdir())),1)

    def test_race_retries_new_number(self):
        publish=report._publish
        original=self.folder/(self.stem+'.pdf')
        def competing_writer(tmp,dest):
            if dest==original:dest.write_bytes(b'other')
            publish(tmp,dest)
        with patch('report._publish',side_effect=competing_writer):pdf=self.export()
        self.assertEqual(original.read_bytes(),b'other');self.assertFalse(original.with_suffix('.tex').exists())
        self.assertEqual(pdf.stem,self.stem+' (2)');self.assertTrue(pdf.with_suffix('.tex').exists())

    def test_escaped_literals_and_no_user_commands(self):
        self.meta=replace(self.meta,title=r'组 A & B 50% \input{x} ^^41 $3')
        src=self.export().with_suffix('.tex').read_text('utf-8')
        self.assertIn(r'\textbackslash{}input\{x\}',src);self.assertNotIn(r'\input{',src)
        self.assertIn(r'\_\{B\}\_\#\&\%\$\textasciitilde{}\textasciicircum{}',src)
        self.assertIn(escape(self.meta.title),src);self.assertNotIn('^^41',src)

    def test_door_and_model_values_and_links(self):
        src=self.export().with_suffix('.tex').read_text('utf-8')
        for value in ('COMSOL','12.34500','55.809','-55.2700','750.2500','-31.7500',
                      '底噪声.wav',r'\Again{B01}',r'\ToData{B01}',r'\Fit{0.00}',r'\ToWav{W03}'):
            self.assertIn(value,src)

    def test_custom_columns_repeat_ids_without_extra_destinations(self):
        p=Profile('宽表','{材料}',(Field('材料','','文本'),Field('参考值','dB','公共数值')),
          (Calculation('差值(x)','','x - 参考值'),)+tuple(Calculation(f'增量{i}','dB',f'差值(幅值)+{i}') for i in range(9)))
        self.meta=replace(self.meta,profile=p,parameters=(('参考值','-10'),),start=0)
        self.batch=Batch([CustomMeasurement(self.folder/'A_B.wav',{'材料':'A_B'},None,Peak(500,-20),8000,16000,1,{f'增量{i}':-10+i for i in range(9)})])
        src=self.export().with_suffix('.tex').read_text('utf-8')
        for value in [r'\ToWav{W01}',r'\Again{W01}',r'\ToData{W01}']:self.assertEqual(src.count(value),1)
        for value in ['参考值：-10 dB','差值(x) = x - 参考值','增量8 = 差值(幅值)+8',r'\Fit{-2}',r'A\_B.wav']:self.assertIn(value,src)
