"""Regression tests for user-defined fields, reusable pure functions and local reports."""
from datetime import date
from pathlib import Path
import math
import tempfile
import unittest
from dataclasses import replace
from unittest.mock import patch

import numpy as np
import soundfile as sf

from analysis import analyze, Metadata
from experiments import Profile, Field, Calculation as C, PRESETS, GENERAL, RESPONSE, DECAY, DEFAULT_OUTPUT
from formulas import calculate
from main import batch_main
from report import export_pdf, report_stem, Writer


class Experiments(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name).resolve()
        self.wav=self.root/'材料A_25cm_500Hz.wav'
        self.x=np.arange(16000)/8000
        self.signal=.2*np.sin(2*np.pi*500*self.x) + .6*np.sin(2*np.pi*1500*self.x)
        sf.write(self.wav,self.signal,8000,subtype='FLOAT')

    def test_defaults_and_schemas(self):
        self.assertEqual(DEFAULT_OUTPUT, Path.home() / 'ToneTrace' / '实验报告')
        self.assertEqual(RESPONSE.parse(self.wav),{'样品':'材料A','距离':25,'频率':500})
        self.assertEqual(GENERAL.parse(self.wav),{})
        mixed=Profile('试验','批次*_{样本}_{}', (Field('样本','','文本'),Field('x_2')))
        with self.assertRaises(ValueError):mixed.validate()
        mixed=replace(mixed,template='批次*_{样本}_{x_2}*').validate()
        self.assertEqual(mixed.parse(Path('批次03_样品5_-2.65度.wav')),{'样本':'样品5','x_2':-2.65})
        self.assertEqual(replace(mixed,template='*_{}_*{}*').parse(Path('A_X_角2.70度.wav'))['x_2'],2.7)
        with self.assertRaises(ValueError):replace(mixed,template='*_{}_*{}*').parse(Path('A_X_角2.70度3.wav'))
        self.assertEqual(replace(RESPONSE,template='{}_{}*_*{}').parse(Path('样本_25cm_频率500Hz.wav'))['频率'],500)
        with self.assertRaises(ValueError): replace(RESPONSE,template='{}_{}').validate()
        with self.assertRaises(ValueError): replace(RESPONSE,target='样品').validate()
        with self.assertRaises(ValueError): replace(RESPONSE,fields=(Field('a'),Field('a'))).validate()
        for p in PRESETS.values():
            path=self.root/'示例.json'
            path.write_text(p.to_json(),encoding='utf8')
            self.assertEqual(Profile.load(path),p)

    def test_response_and_global_peak(self):
        batch=analyze([self.wav],Metadata(start=0,profile=RESPONSE))
        self.assertFalse(batch.errors)
        m=batch.rows[0]
        self.assertAlmostEqual(m.peak.hz,500,places=5)
        self.assertAlmostEqual(m.peak.db,20*math.log10(.2),places=5)
        self.assertAlmostEqual(m.results['波长'],.686,places=5)
        self.assertAlmostEqual(m.results['频偏'],0,places=4)
        m=analyze([self.wav],Metadata(start=0,profile=GENERAL)).rows[0]
        self.assertEqual(m.peak.hz,1500)
        self.assertAlmostEqual(m.results['有效电平'],20*math.log10(np.sqrt(np.mean(self.signal**2))),places=5)

    def test_time_segments_and_public_parameter(self):
        y=.25*np.sin(2*np.pi*500*self.x)
        y[8000:]*=.5
        sf.write(self.wav,y,8000,subtype='FLOAT')
        meta=Metadata(profile=DECAY,start=0,parameters=(('分界时间','1'),))
        m=analyze([self.wav],meta).rows[0]
        self.assertAlmostEqual(m.results['前后差'],20*math.log10(2),places=6)
        for bad in ('0','-1','2.1'):
            self.assertIn('时间区间',analyze([self.wav],replace(meta,parameters=(('分界时间',bad),))).errors[0][1])
        with self.assertRaisesRegex(ValueError,'分界时间'):replace(meta,parameters=()).validate()

    def test_band_peak_and_reusable_functions(self):
        p=Profile('响应特性','*',(Field('参考值','dBFS','公共数值'),Field('材料','','公共文本')),
          (C('增量(x, y)','','x-y'), C('相对值(x)','','增量(x, 参考值)'), C('第一峰','Hz','峰频(450, 550)'),
           C('三倍频','dBFS','频点幅值(3*第一峰)'),C('差值','dB','相对值(三倍频)'),C('全段峰','dBFS','峰电平(100,1800)'),
           C('计算结果','', 'round(sqrt(2^2)+abs(-1)+湿度/100+温度/100, 3)')),low=400,high=600,duration=1)
        meta=Metadata(start=.1,temp='25',humidity='40',profile=p,parameters=(('参考值','-40'),('材料','泡棉')))
        row=analyze([self.wav],meta).rows[0]
        self.assertEqual(row.points,8000)
        self.assertEqual(row.peak.hz,500)
        self.assertEqual(row.results['第一峰'],500)
        self.assertAlmostEqual(row.results['差值'],20*math.log10(.6)+40,places=5)
        self.assertAlmostEqual(row.results['全段峰'],row.results['三倍频'],places=5)
        self.assertAlmostEqual(row.results['计算结果'],3.65,places=6)
        with self.assertRaisesRegex(ValueError,'温度'):replace(meta,temp='').validate()
        with self.assertRaisesRegex(ValueError,'湿度'):replace(meta,humidity='').validate()
        with self.assertRaisesRegex(ValueError,'参考值'):replace(meta,parameters=(('参考值','nan'),)).validate()
        self.assertIn('超出',analyze([self.wav],replace(meta,profile=replace(p,formulas=(C('错','','频点幅值(9000)'),)))).errors[0][1])

    def test_function_language_rejections(self):
        for expr in ('__import__("os")','x.__class__','(lambda:0)()','open("x")','[1,2][0]','未知量',
                     'abs(x=1)','abs(1,2)','1e800','foo(1)','主频 << 400','[i for i in range(5)]','max(*[1])'):
            with self.subTest(expr=expr),self.assertRaises(ValueError):
                Profile('公式',formulas=(C('结果','',expr),)).validate()
        for expr in ('0/0','db(0)','2^10000000','sqrt(-1)'):
            with self.subTest(expr=expr),self.assertRaisesRegex(ValueError,'计算列'):
                calculate(Profile('公式',formulas=(C('结果','',expr),)),{}, {})
        with self.assertRaises(ValueError):Profile('公式',formulas=(C('f(x)','','f(x)'),)).validate()
        with self.assertRaises(ValueError):Profile('公式',fields=(Field('主频'),),template='{}').validate()
        with self.assertRaises(ValueError):Profile('公式',fields=(Field('标签','','文本'),),template='{}',formulas=(C('测试','','标签*2'),)).validate()

    def test_reports_and_source_links(self):
        p=replace(RESPONSE,formulas=RESPONSE.formulas+tuple(C(f'附加值{i}','Hz',f'主频+{i}') for i in range(12)))
        meta=Metadata(date(2025,3,16),start=0,profile=p)
        batch=analyze([self.wav],meta)
        batch.rows *= 35
        pdf=Writer(meta).render(batch)
        self.assertTrue(pdf.startswith(b'%PDF'))
        self.assertEqual(pdf.count(b'/Subtype /Link'),35*4)
        output=export_pdf(batch,meta,self.root)
        self.assertEqual(output.name,'实验报告-频率响应-2025年3月16日.pdf')
        self.assertEqual(report_stem(replace(meta,profile=replace(p,name='频率/对比'))),'实验报告-频率_对比-2025年3月16日')
        self.assertFalse(list(self.root.glob('*.tmp')))

    def test_cli_generic_and_default_destination(self):
        with patch('main.export_pdf',return_value=Path('mock.pdf')) as export:
            batch_main([str(self.wav),'--profile','通用频谱'])
            self.assertEqual(export.call_args.args[2],DEFAULT_OUTPUT)
        prof=self.root/'profile.json'
        prof.write_text(DECAY.to_json(),encoding='utf8')
        batch_main([str(self.wav),'--profile',str(prof),'--param','分界时间=1','--output',str(self.root)])
        self.assertEqual(len(list(self.root.glob('实验报告-分段电平差*.pdf'))),1)
        with self.assertRaisesRegex(ValueError,'公共字段'):
            batch_main([str(self.wav),'--profile','通用频谱','--param','a=1','--output',str(self.root)])

    def test_generic_channel_and_interval(self):
        sf.write(self.wav,np.column_stack((np.zeros_like(self.signal),self.signal)),8000,subtype='FLOAT')
        p=replace(GENERAL,duration=.5)
        meta=Metadata(start=.5,profile=p,channel=2)
        row=analyze([self.wav],meta).rows[0]
        self.assertEqual(row.points,4000)
        self.assertEqual(row.peak.hz,1500)
        self.assertIn('有效信号',analyze([self.wav],replace(meta,channel=1)).errors[0][1])
        self.assertIn('至少',analyze([self.wav],replace(meta,start=1.75)).errors[0][1])
        with self.assertRaisesRegex(ValueError,'门缝'):analyze([self.wav],meta,noise=self.wav)
