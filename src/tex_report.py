"""Editable XeLaTeX export. Uses only the already analysed batch, no subprocesses or files."""
from __future__ import annotations

from analysis import DURATION, BACKGROUND_ID, fmt
import re

PREAMBLE = r'''% !TeX program = xelatex
% !TeX encoding = UTF-8
% ToneTrace | 自包含报告。此文件无需 WAV、工作簿或外部图片即可编译。
% 为保留同名原始 PDF，请在副本目录编译，或指定单独的 -output-directory。
% 数值是分析完成时的快照；修改计算式不会自动重算结果。
\documentclass[a4paper,11pt]{article}
\usepackage[margin=14.2mm,top=14mm,bottom=18mm,footskip=9mm]{geometry}
\usepackage{fontspec,xeCJK,booktabs,array,longtable,graphicx}
\usepackage[unicode,hidelinks]{hyperref}
\IfFontExistsTF{Times New Roman}{\setmainfont{Times New Roman}}{\setmainfont{TeX Gyre Termes}}
\IfFontExistsTF{SimSun}{%
  \IfFontExistsTF{SimHei}{\setCJKmainfont[BoldFont=SimHei]{SimSun}}{\setCJKmainfont[AutoFakeBold=2]{SimSun}}%
}{\setCJKmainfont[BoldFont=FandolHei-Regular.otf]{FandolSong-Regular.otf}}
\setlength{\parindent}{0pt}
\setlength{\parskip}{3pt}
\setlength{\tabcolsep}{0pt}
\setlength{\LTpre}{6pt}
\setlength{\LTpost}{6pt}
\setlength{\emergencystretch}{2em}
\renewcommand{\arraystretch}{1.42}
\newcolumntype{C}[1]{>{\centering\arraybackslash}m{#1}}
\newcolumntype{L}[1]{>{\raggedright\arraybackslash}m{#1}}
\newcommand{\PageTitle}[1]{\begin{center}\fontsize{18}{23}\selectfont\bfseries #1\end{center}}
\newcommand{\TableTitle}[1]{\textbf{\normalsize #1}}
\newcommand{\ToWav}[1]{\hypertarget{row-#1}{}\hyperlink{wav-#1}{#1}}
\newcommand{\Again}[1]{\hyperlink{wav-#1}{#1}}
\newcommand{\ToData}[1]{\hypertarget{wav-#1}{}\hyperlink{row-#1}{#1}}
\newsavebox{\TTbox}
\newcommand{\Fit}[1]{\sbox{\TTbox}{#1}\ifdim\wd\TTbox>\dimexpr\linewidth-2pt\relax\resizebox{\dimexpr\linewidth-2pt\relax}{!}{\usebox{\TTbox}}\else\usebox{\TTbox}\fi}
\begin{document}
'''
SPECIAL = dict(zip('\\{}$&#_%^~', (r'\textbackslash{}', r'\{', r'\}', r'\$', r'\&', r'\#',r'\_',r'\%',r'\textasciicircum{}',r'\textasciitilde{}'),strict=True))
SPECIAL.update({'℃':r'\textdegree{}C','\u3000':r'\quad{}'})

def escape(value):
    """Treat all user-provided text as literal text, including ^^ and TeX primitives."""
    return ''.join(SPECIAL.get(c,c if ord(c)>=32 and ord(c)!=127 else ' ') for c in str(value))

def cell(value):
    return r'\Fit{'+escape(value)+'}'

def bold(value):
    return r'\textbf{'+value+'}'

def row(values):
    return ' & '.join(values)+r' \\'

def span(n,text,align='c'):
    return rf'\multicolumn{{{n}}}{{{align}}}{{{text}}}'

def widths(values,left=()):
    return ''.join(('L' if i in left else 'C')+r'{'+f'{v/sum(values)*.999:.6f}'+r'\linewidth}' for i,v in enumerate(values))

def firstlines(cols, title, header):
    out=[]
    for more in (False,True):
        if title:
            heading=title+(escape('（续）') if more else '')
            out.append(row([span(cols,r'\TableTitle{'+heading+'}')])+r'[3pt]')
        out.extend([r'\toprule',*header,r'\midrule',r'\endhead' if more else r'\endfirsthead'])
    out.extend([r'\bottomrule',r'\endfoot'])
    return out

def render_tex(batch,meta):
    # Import here to keep PDF layout helpers in a single module.
    from report import TITLE, data_tables, model_tables, chunks, source_pages, INDEX_WIDTHS, wrap_path, BODY
    p=meta.profile
    title=meta.title or ((p.name+'实验报告') if p else TITLE)
    env='　'.join(x for x in (f'温度 {meta.temp} ℃' if meta.temp else '', f'相对湿度 {meta.humidity}%' if meta.humidity else '') if x) or '未记录'
    out=[PREAMBLE,r'\PageTitle{'+escape(title)+'}',r'\begin{tabular}{L{.125\linewidth}L{.38\linewidth}L{.12\linewidth}L{.374\linewidth}}',
         row([bold('实验课题组'),cell(meta.group or '—'),bold('实验人员'),cell(meta.people or '—')]),
         row([bold('实验日期'),cell(meta.date_text),bold('环境条件'),cell(env)]),r'\end{tabular}\par',r'\small']
    def para(text):
        for piece in wrap_path(text,BODY-5,10):out.append(escape(piece)+r'\par')
    emitted=set()
    def ref(code):
        assert re.fullmatch('[WB][0-9]+',code)
        cmd='Again' if code in emitted else 'ToWav';emitted.add(code)
        return '\\'+cmd+'{'+code+'}'
    if p:
        end=fmt(meta.start+p.duration)+' s' if p.duration else '录音末尾'
        para(f'分析区间：{fmt(meta.start)} s 至 {end}。第 {meta.channel} 声道，选段去均值后加 Hann 窗做 FFT。')
        para(p.search_text+'。来源编号见文末 WAV 索引。')
        if p.parameters:
            params=dict(meta.parameters)
            para('　　'.join(f'{f.name}：{params[f.name]}'+(' '+f.unit if f.unit else '') for f in p.parameters))
        # Repeat the source column when a wide profile spans multiple tables.
        n=len(p.columns);total=(n+6)//7;limit=(n+total-1)//total
        for i,group in enumerate(chunks(p.columns,limit),1):
            start=(i-1)*limit
            ws=[44]+[(BODY-44)/len(group)]*len(group)
            def fields(values):
                # Long values wrap but numbers stay on one line. No data truncation.
                return [r'\newline '.join(cell(z) for z in wrap_path(x,w-7,10)) for w,x in zip(ws[1:],values,strict=True)]
            heads=[row([bold('来源')]+[bold(x) for x in fields(group)])]
            out.append(r'\begin{longtable}{'+widths(ws)+'}')
            out.extend(firstlines(len(ws),escape(f'表 {i}　实验数据'),heads))
            for code,r in batch.sourced():
                out.append(row([ref(code),*fields(r.cells()[start:start+len(group)])]))
            out.append(r'\end{longtable}')
        if p.formulas:
            out.append(r'\medskip\textbf{\normalsize 计算式}\par\nopagebreak')
            for c in p.formulas:para(c.name+' = '+c.expression+('　（'+c.unit+'）' if c.unit else ''))
    else:
        pos={r.condition.receiver for r in batch.rows};sizes={r.points for r in batch.rows}
        where=f'测点距门 {fmt(next(iter(pos)))} cm。' if len(pos)==1 else '各组测点距门距离见表题。'
        points=f'{next(iter(sizes)):,} 点' if len(sizes)==1 else '最多 262,144 点'
        para(where+'木棍伸出长为 0 cm 时门完全闭合。来源编号见文末 WAV 索引。')
        para(f'实测录音均截取第 {fmt(meta.start)}–{fmt(meta.start+DURATION)} s，再对截取段中央 {points}加 Hann 窗做 FFT。')
        i=0
        for is_model,tables in [(False,data_tables(batch)),(True,model_tables(batch))]:
            if is_model and batch.model:
                out.append(r'\clearpage\PageTitle{COMSOL 声压模拟数据}')
                para('模型给出麦克风处的有效声压和声压级。下表以 mPa 表示有效声压，声压级的参考声压为 20 μPa。')
            for t in tables:
                i+=1; title=escape(f'表 {i}　{t.caption}')
                # Put each destination outside longtable's repeated heads.
                if t.source:
                    if t.source not in emitted:
                        out.append(r'\hypertarget{row-'+t.source+r'}{}\nopagebreak');emitted.add(t.source)
                    title+=r'（来源 \Again{'+t.source+'}）'
                heads=[row([*(['']*len(t.keys)),*[span(len(t.subs),bold(escape(v))) for v in t.groups]]),
                       row([bold(cell(v)) for v in t.keys+t.subs*len(t.groups)])]
                out.append(r'\begin{longtable}{'+widths(t.widths)+'}')
                out.extend(firstlines(len(t.widths),title,heads))
                for values in t.rows:
                    out.append(row([ref(v) if re.fullmatch('W[0-9]+',v) else cell(v) for v in values]))
                out.append(r'\end{longtable}')
                for v in t.notes:para(v)
    out.extend([r'\clearpage',r'\PageTitle{WAV 来源索引}'])
    noise='，底噪录音 1 份' if batch.noise else ''
    para(f'实测录音 {len(batch.rows)} 份{noise}。分析声道：第 {meta.channel} 声道。')
    heads=[row([bold(cell(h)) for h in ('编号','WAV 文件名','目标 / Hz' if p else '声源 / Hz','主频 / Hz','幅值 / dBFS')])]
    out.extend([r'\begin{longtable}{'+widths(INDEX_WIDTHS,(1,))+'}',*firstlines(5,None,heads)])
    indexed=set()
    for page in source_pages(batch):
        for entry in page:
            if not entry.code:
                for k,line in enumerate(entry.lines):
                    out.append(span(5,r'\Fit{'+escape(line)+'}',r'l')+(r' \\*' if k==len(entry.lines)-1 else r' \\'))
                continue
            indexed.add(entry.code)
            nums=[cell(n) for n in entry.numbers] if entry.numbers else [span(3,'本底噪声表全部数据')]
            out.append(row([r'\ToData{'+entry.code+'}',r'\newline '.join(cell(z) for z in entry.lines),*nums]))
    if emitted!=indexed:raise ValueError('来源索引与实验表编号不一致，请检查录音。')
    out.extend([r'\end{longtable}',r'\end{document}',''])
    return '\n'.join(out)
