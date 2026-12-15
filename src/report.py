"""A4 PDF layout. Plan pages first so each table and its notes stay together."""
from __future__ import annotations

import io
import os
import re
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path

from reportlab.lib.pagesizes import A4
from reportlab.pdfbase import pdfmetrics as fonts
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas

from analysis import BACKGROUND_ID, Batch, Metadata, fmt, DURATION, CustomMeasurement

WIDTH, HEIGHT = A4
LEFT = 40
BODY = WIDTH - LEFT*2
TITLE = '门缝开角对声压传递特性的影响实验报告'


def load_fonts():
    folder = Path(os.environ.get('WINDIR', r'C:\Windows'))/'Fonts'
    for face, choices in {'zh': ['simsun.ttc','msyh.ttc'], 'zb': ['simhei.ttf','msyhbd.ttc'],
                          'en': ['times.ttf','arial.ttf'], 'eb': ['timesbd.ttf','arialbd.ttf']}.items():
        if face in fonts.getRegisteredFontNames():
            continue
        path = next((folder/name for name in choices if (folder/name).is_file()), None)
        if path is None:
            raise RuntimeError('缺少字体，请安装 Windows 中文字体和 Times New Roman：'+choices[0])
        fonts.registerFont(TTFont(face,str(path),subfontIndex=0))


@dataclass
class Table:
    caption: str
    keys: list[str]
    groups: list[str]
    subs: list[str]
    rows: list[list[str]]
    widths: list[float]
    height: float
    notes: tuple[str, ...] = ()
    source: str = ''

    def size(self):
        return 46 + self.height*len(self.rows) + (4+18*len(self.notes) if self.notes else 0)


def chunks(seq, n):
    for i in range(0,len(seq),n):
        yield seq[i:i+n]


def number(x, places=2):
    return f'{x:.{places}f}' if abs(x-round(x,places)) < 1e-9 else fmt(x)


def pivot(cells, caption, simulated=False):
    tones = sorted({k[2] for k in cells})
    settings = sorted({k[:2] for k in cells})
    repeats = max(len(v) for v in cells.values())
    for trial in range(repeats):
        for subset in chunks(tones,3):
            rows = []
            for x,angle in settings:
                values = [cells.get((x,angle,f),[]) for f in subset]
                if all(len(group)<=trial for group in values):
                    continue
                row = [fmt(x),f'{angle:.4f}' if simulated else number(angle)]
                for group in values:
                    if len(group) <= trial:
                        row.extend(['—'] * (2 if simulated else 3))
                    elif simulated:
                        model = group[trial]
                        row.extend([f'{model.pressure*1000:.5f}',f'{model.spl:.3f}'])
                    else:
                        code, recording = group[trial]
                        row.extend([f'{recording.peak.hz:.4f}', f'{recording.peak.db:.4f}', code])
                rows.append(row)
            if not rows:
                continue
            title = caption + (f'（第 {trial+1} 次）' if repeats>1 else '')
            if simulated:
                keys,subs = ['缝宽 / cm','开角 / °'],['有效声压 / mPa','声压级 / dB']
                widths = [55,56]
                group_width = (BODY-sum(widths))/len(subset)
                first = 74 if len(subset)==3 else group_width/2
                widths += [first,group_width-first]*len(subset)
            else:
                keys,subs = ['伸出长 / cm','开角 / °'],['主频 / Hz','幅值 / dBFS','来源']
                widths = [57,45]
                group_width = (BODY-sum(widths))/len(subset)
                id_width = min(43, group_width*.205)
                value_width = (group_width-id_width)/2
                widths += [value_width,value_width,id_width]*len(subset)
            for i,part in enumerate(chunks(rows,22)):
                yield Table(title+('（续）' if i else ''),keys,[fmt(f)+' Hz' for f in subset],subs,part,widths,23 if simulated else 20.5)


def data_tables(result: Batch):
    grouped = defaultdict(lambda:defaultdict(list))
    for code, row in result.sourced():
        k = row.condition
        grouped[k.receiver,k.speaker][k.length,k.angle,k.tone].append((code, row))
    multi = len({k[0] for k in grouped})>1
    for (receiver,speaker),cells in sorted(grouped.items()):
        prefix = f'测点距门 {fmt(receiver)} cm，' if multi else ''
        yield from pivot(cells,prefix+f'音响距门 {fmt(speaker)} cm 时的主频与主频幅值')
    bg = result.noise
    if bg:
        rows = [[label, f'{a.hz:.4f}',f'{a.db:.4f}',f'{b.hz:.4f}',f'{b.db:.4f}'] for label,a,b in bg.rows]
        labels = [f'全段（{bg.frames/bg.rate:.3f} s）',f'与实测相同的时间窗（{bg.points/bg.rate:.3f} s）']
        if any(r.points/r.rate != bg.points/bg.rate for r in result.rows):
            labels[1] = f'截取段中央（{bg.points/bg.rate:.3f} s）'
        notes = (f'采样率为 {bg.rate:,} Hz，去均值后加 Hann 窗。全段取 {bg.frames:,} 点，同窗段取 {bg.points:,} 点。',
                 f'同窗段对应原录音第 {bg.start_frame/bg.rate:.6f}–{(bg.start_frame+bg.points)/bg.rate:.6f} s。各声源频率取最近的 FFT 频点。')
        for i,part in enumerate(chunks(rows,22)):
            yield Table('本底噪声的最强峰及各声源频点的幅值'+('（续）' if i else ''),['取值位置'],labels,
                        ['频率 / Hz','幅值 / dBFS'],part,[105]+[(BODY-105)/4]*4,22,notes,BACKGROUND_ID)


def model_tables(result):
    groups = defaultdict(lambda:defaultdict(list))
    for row in result.model:
        groups[row.speaker][row.gap,row.angle,row.tone].append(row)
    for speaker,cells in sorted(groups.items()):
        yield from pivot(cells,f'音响位置 y = {fmt(speaker)} cm 时的模拟结果',True)


def plan(result):
    pages = []
    seq = 0
    for kind,tables in [('measured',data_tables(result)),('model',model_tables(result))]:
        page = None
        for table in tables:
            if page is None or y+table.size()>785:
                first = page is None
                page = []
                pages.append((kind,first,page))
                y = (178 if first else 92) if kind=='measured' else 120
            seq += 1
            page.append((y,seq,table))
            if kind=='measured':
                y += table.size()+29
            else:
                y += table.size()+36
    return pages


INDEX_WIDTHS = (40, BODY-40-65-71-77, 65, 71, 77)
INDEX_TOP = 108
INDEX_BOTTOM = 785


@dataclass
class SourceEntry:
    code: str  # empty for a directory heading
    lines: list[str]
    numbers: tuple[str, ...] = ()

    @property
    def height(self):
        return (16 if self.code else 20) + (len(self.lines)-1)*11.5


def wrap_path(value, limit, size=9.5):
    """Hard-wrap without shortening or normalizing the original filename."""
    lines, line, width = [], '', 0
    for char in str(value):
        face = 'en' if 32 <= ord(char) <= 126 or char in 'μ°–—' else 'zh'
        # A rare unsupported glyph must not prevent the whole report from exporting.
        text = char if ord(char) in fonts.getFont(face).face.charToGlyph else ascii(char)[1:-1]
        dx = fonts.stringWidth(text, face if text == char else 'en', size)
        if width+dx > limit and line:
            lines.append(line)
            line, width = '', 0
        line += text
        width += dx
    return lines+[line]


def source_tone(row):
    if isinstance(row,CustomMeasurement):
        return fmt(row.tone) if row.tone is not None else '—'
    return fmt(row.condition.tone)


def source_pages(batch):
    """Keep the directory on the same page as its first WAV; repeat it after a break."""
    load_fonts()
    records = [(code, row.path, (source_tone(row), f'{row.peak.hz:.4f}', f'{row.peak.db:.4f}'))
               for code, row in batch.sourced()]
    if batch.noise:
        records.append((BACKGROUND_ID, batch.noise.path, ()))
    pages, page, directory, y = [], [], None, INDEX_TOP
    for code, path, numbers in records:
        entry = SourceEntry(code, wrap_path(path.name, INDEX_WIDTHS[1]-7), numbers)
        if entry.height + 32 > INDEX_BOTTOM-INDEX_TOP:
            raise ValueError('单个 WAV 文件名过长，无法排入来源索引')
        if directory != path.parent:
            heading = SourceEntry('', wrap_path('目录：'+str(path.parent), BODY-8, 9))
        extra = heading.height if directory != path.parent else 0
        if page and y+extra+entry.height > INDEX_BOTTOM:
            pages.append(page)
            page, directory, y = [], None, INDEX_TOP
        if directory != path.parent:
            # Extremely long directory names can span pages. Keep their last line with the WAV.
            block = heading
            while y+block.height+entry.height > INDEX_BOTTOM:
                split = min(55, len(block.lines)-1)
                pages.append([SourceEntry('', block.lines[:split])])
                block = SourceEntry('', ['（目录续）', *block.lines[split:]])
            page.append(block)
            directory, y = path.parent, y+block.height
        page.append(entry)
        y += entry.height
    if page:
        pages.append(page)
    return pages


class Writer:
    def __init__(self,meta: Metadata):
        load_fonts()
        self.meta = meta
        self.buffer = io.BytesIO()
        self.pdf = Canvas(self.buffer,pagesize=A4,initialFontName='en')
        self.title=meta.title or (meta.profile.name+'实验报告' if meta.profile else TITLE)
        self.pdf.setTitle(self.title)
        self.pdf.setAuthor(meta.people)
        self.destinations = set()

    def text(self, x, y, value, size=10, bold=False, center=False, limit=BODY):
        runs = []
        for segment in re.findall(r'[\x20-\x7eμ°–—]+|[^\x20-\x7eμ°–—]+',str(value)):
            western = ord(segment[0]) < 127 or segment[0] in 'μ°–—'
            face = ('eb' if bold else 'en') if western else ('zb' if bold else 'zh')
            if any(ord(ch) not in fonts.getFont(face).face.charToGlyph for ch in segment):
                raise ValueError('报告字体不支持此文本：'+segment)
            runs.append((segment,face,fonts.stringWidth(segment,face,size)))
        width = sum(r[2] for r in runs)
        scale = min(1,limit/max(width,1))
        if scale*size<6.8:
            raise ValueError('以下文字或数据过长，无法排入表格：'+str(value))
        if center:
            x -= width*scale/2
        for segment,face,length in runs:
            self.pdf.setFont(face,size*scale)
            self.pdf.drawString(x,HEIGHT-y,segment)
            x += length*scale

    def center(self,y,t,size=11,bold=True):
        self.text(WIDTH/2,y,t,size,bold,True)

    def rule(self,y,heavy=True):
        self.pdf.setLineWidth(1.05 if heavy else .48)
        self.pdf.line(LEFT,HEIGHT-y,WIDTH-LEFT,HEIGHT-y)

    def header(self, result: Batch):
        meta = self.meta
        self.center(54,self.title,18.5)
        env = '    '.join(i for i in (f'温度 {meta.temp} ℃' if meta.temp else '',
                                         f'相对湿度 {meta.humidity}%' if meta.humidity else '') if i) or '未记录'
        for x,y,label,val in [(LEFT,85,'实验课题组',meta.group),(306,85,'实验人员',meta.people),
                              (LEFT,106,'实验日期',meta.date_text),(306,106,'环境条件',env)]:
            self.text(x,y,label,10.5,True)
            self.text(x+66,y,val or '—',10.5,limit=182)
        if meta.profile:
            return
        positions = {row.condition.receiver for row in result.rows}
        location = f'测点距门 {fmt(next(iter(positions)))} cm。' if len(positions)==1 else '各组测点距门距离见表题。'
        self.text(LEFT,130,location+'木棍伸出长为 0 cm 时门完全闭合。来源编号见文末 WAV 索引。')
        sizes = {r.points for r in result.rows}
        pts = f'{next(iter(sizes)):,} 点' if len(sizes)==1 else '最多 262,144 点'
        self.text(LEFT,148,f'实测录音均截取第 {fmt(meta.start)}–{fmt(meta.start+DURATION)} s，再对截取段中央 {pts}加 Hann 窗做 FFT。')

    def draw_table(self,y,idx,t):
        suffix = f'（来源 {t.source}）' if t.source else ''
        self.center(y,f'表 {idx}　{t.caption}'+suffix,11.5)
        if t.source:
            self.link(t.source, LEFT, y-13, BODY, 17)
        y += 10
        self.rule(y)
        x = LEFT
        for j,dx in enumerate(t.widths):
            if j<len(t.keys):
                self.text(x+dx/2,y+21,t.keys[j],9.5,True,True,dx-2)
            else:
                k = j-len(t.keys)
                n = len(t.subs)
                if not k%n:
                    span = sum(t.widths[j:j+n])
                    self.text(x+span/2,y+13,t.groups[k//n],10.5,True,True,span-2)
                self.text(x+dx/2,y+29,t.subs[k%n],9.1,True,True,dx-2)
            x += dx
        y += 36
        self.rule(y,False)
        for row in t.rows:
            x = LEFT
            for val,dx in zip(row,t.widths,strict=True):
                if val.startswith('W') and val[1:].isdigit():
                    self.text(x+dx/2,y+t.height/2+3,val,9.1,False,True,dx-2)
                    self.link(val, x, y, dx, t.height)
                else:
                    self.text(x+dx/2,y+t.height/2+3.6,val,10.7,False,True,dx-3)
                x += dx
            y += t.height
        self.rule(y)
        for i,note in enumerate(t.notes):
            self.text(LEFT,y+22+18*i,note)

    def link(self, code, x, y, width, height, reverse=False):
        # Both ends are local PDF destinations. Never create file:// or external actions.
        here, there = 'data-'+code, 'wav-'+code
        if reverse:
            here, there = there, here
        if here not in self.destinations:
            self.pdf.bookmarkHorizontalAbsolute(here, HEIGHT-y+12)
            self.destinations.add(here)
        self.pdf.linkRect(code, there, (x, HEIGHT-y-height, x+width, HEIGHT-y), thickness=0)

    def draw_index(self, entries, result, continued):
        self.center(50,'WAV 来源索引'+('（续）' if continued else ''),17)
        noise = '，底噪录音 1 份' if result.noise else ''
        self.text(LEFT,73,f'实测录音 {len(result.rows)} 份{noise}。分析声道：第 {self.meta.channel} 声道。')
        self.rule(85)
        x = LEFT
        target = '目标 / Hz' if self.meta.profile else '声源 / Hz'
        for head, width in zip(('编号','WAV 文件名',target,'主频 / Hz','幅值 / dBFS'), INDEX_WIDTHS, strict=True):
            self.text(x+width/2,100,head,9.5,True,True,width-3)
            x += width
        y = INDEX_TOP
        self.rule(y,False)
        for entry in entries:
            if not entry.code:
                for i, line in enumerate(entry.lines):
                    self.text(LEFT+3, y+14+11.5*i, line, 9)
            else:
                mid = y+entry.height/2+3.1
                self.text(LEFT+INDEX_WIDTHS[0]/2,mid,entry.code,9.5,False,True,INDEX_WIDTHS[0]-2)
                self.link(entry.code,LEFT,y,INDEX_WIDTHS[0],entry.height,reverse=True)
                x = LEFT+INDEX_WIDTHS[0]
                for i, line in enumerate(entry.lines):
                    self.text(x+3,y+11.1+i*11.5,line,9.5)
                x += INDEX_WIDTHS[1]
                if entry.numbers:
                    for value, width in zip(entry.numbers,INDEX_WIDTHS[2:],strict=True):
                        self.text(x+width/2,mid,value,9.8,False,True,width-3)
                        x += width
                else:
                    self.text(x+sum(INDEX_WIDTHS[2:])/2,mid,'本底噪声表全部数据',9.5,False,True)
            y += entry.height
        self.rule(y)

    def footer(self, i, total):
        self.center(815,f'第 {i} 页，共 {total} 页',9.5,False)
        self.pdf.showPage()

    def render_custom(self, result):
        """Flow custom columns and method notes; repeat the source key on every split."""
        meta = self.meta
        p = meta.profile
        end = fmt(meta.start+p.duration)+' s' if p.duration else '录音末尾'
        notes = [f'分析区间：{fmt(meta.start)} s 至 {end}。第 {meta.channel} 声道，选段去均值后加 Hann 窗做 FFT。',
                 p.search_text+'。来源编号见文末 WAV 索引。']
        if p.parameters:
            params = dict(meta.parameters)
            notes += ['　　'.join(f'{f.name}：{params[f.name]}'+(' '+f.unit if f.unit else '') for f in p.parameters)]
        pages=[[]]
        y=120
        def require(height):
            nonlocal y
            if y+height>783:
                pages.append([])
                y=75
        def write_lines(text):
            nonlocal y
            for line in wrap_path(text,BODY-4,10):
                require(17)
                pages[-1].append(('note',y,line))
                y+=17
        for note in notes:
            write_lines(note)
        y+=11
        all_rows=[(code,row.cells()) for code,row in result.sourced()]
        tables=(len(p.columns)+6)//7
        per_table=(len(p.columns)+tables-1)//tables
        for table_idx, group in enumerate(chunks(p.columns,per_table),1):
            col_width=(BODY-44)/len(group)
            widths=[44]+[col_width]*len(group)
            def layout(items,size):
                lines=[wrap_path(v,dx-7,size) for v,dx in zip(items,widths,strict=True)]
                return lines, max(map(len,lines))*12+10
            heads, head_h=layout(['来源',*group],9.5)
            base=(table_idx-1)*per_table
            cursor=0
            while cursor<len(all_rows):
                rows=[]
                start=cursor
                while cursor<len(all_rows):
                    code, values=all_rows[cursor]
                    data,h=layout([code,*values[base:base+len(group)]],10)
                    if not rows:
                        require(28+head_h+h)
                        if y+28+head_h+h>783:
                            raise ValueError('字段过长，请缩短文本字段')
                        top=y
                        y+=28+head_h
                    elif y+h>783:
                        break
                    rows.append((data,h))
                    cursor+=1
                    y+=h
                title=f'表 {table_idx}　实验数据'+('（续）' if start else '')
                pages[-1].append(('table',top,(title,widths,heads,head_h,rows)))
                y+=24
        if p.formulas:
            require(45)
            pages[-1].append(('section',y,'计算式'))
            y+=21
            for c in p.formulas:
                write_lines(c.name+'  =  '+c.expression+('　（'+c.unit+'）' if c.unit else ''))
        appendix=source_pages(result)
        total=len(pages)+len(appendix)
        for i,elements in enumerate(pages,1):
            if i==1:
                self.header(result)
            else:
                self.center(47,self.title+'（续）',15)
            for kind,top,obj in elements:
                if kind=='table':
                    self.draw_custom_table(top,*obj)
                elif kind=='section':
                    self.text(LEFT,top+10,obj,11,True)
                else:
                    self.text(LEFT,top+10,obj,10)
            self.footer(i,total)
        for i,entries in enumerate(appendix,1):
            self.draw_index(entries,result,i>1)
            self.footer(i+len(pages),total)
        self.pdf.save()
        return self.buffer.getvalue()

    def draw_custom_table(self,y,title,widths,heads,head_h,rows):
        self.center(y+12,title,11.5)
        y+=28
        self.rule(y)
        for index,(row,height) in enumerate([(heads,head_h),*rows]):
            x=LEFT
            for j,(lines,width) in enumerate(zip(row,widths,strict=True)):
                if j==0 and index:
                    self.link(''.join(lines),x,y,width,height)
                baseline=y+height/2-(len(lines)-1)*6+3.4
                for k,text in enumerate(lines):
                    self.text(x+width/2,baseline+12*k,text,9.5 if not index else 10,
                              not index,True,width-4)
                x+=width
            y+=height
            if not index:
                self.rule(y,False)
        self.rule(y)

    def render(self,result: Batch) -> bytes:
        if not result.rows:
            raise ValueError('没有有效的实测录音，未生成报告')
        if self.meta.profile:
            return self.render_custom(result)
        pages = plan(result)
        appendix = source_pages(result)
        total = len(pages) + len(appendix)
        for i,(kind,first,parts) in enumerate(pages,1):
            if kind=='model':
                self.center(54,'COMSOL 声压模拟数据',17)
                self.text(LEFT,82,'模型给出麦克风处的有效声压和声压级。下表以 mPa 表示有效声压，声压级的参考声压为 20 μPa。')
            elif first:
                self.header(result)
            else:
                self.center(54,'实测数据（续）',16)
            for y,idx,t in parts:
                self.draw_table(y,idx,t)
            self.footer(i, total)
        for i, entries in enumerate(appendix, 1):
            self.draw_index(entries, result, i > 1)
            self.footer(len(pages) + i, total)
        self.pdf.save()
        return self.buffer.getvalue()


def report_stem(meta):
    name = re.sub(r'[\x00-\x1f<>:"/\\|?*]', '_', meta.profile.name) if meta.profile else 'Sound Isolation'
    return f'实验报告-{name}-{meta.date_text}'


def _publish(tmp, dest):
    """Publish only to a nonexistent path. Never replace an edited report."""
    if os.name == 'nt':
        tmp.rename(dest)
    else:
        os.link(tmp,dest)


def export_pdf(result: Batch, meta: Metadata, folder: Path) -> Path:
    """Write a matched PDF/TeX pair; the historical return value remains the PDF path."""
    import tempfile
    from tex_report import render_tex
    meta.validate()
    pdf_bytes = Writer(meta).render(result)
    tex_bytes = render_tex(result,meta).encode('utf-8')
    folder.mkdir(exist_ok=True,parents=True)
    stem = report_stem(meta)
    for number in range(1,10000):
        root = stem+('' if number==1 else f' ({number})')
        pdf,tex = (folder/(root+ext) for ext in ('.pdf','.tex'))
        if pdf.exists() or tex.exists():
            continue
        staged=[]
        owner=None
        try:
            for buf in (tex_bytes,pdf_bytes):
                with tempfile.NamedTemporaryFile(dir=folder,prefix='.tt-',suffix='.tmp',delete=False) as f:
                    staged.append(Path(f.name))
                    f.write(buf)
            stat=staged[0].stat()
            _publish(staged[0],tex)
            owner=stat
            _publish(staged[1],pdf)
            return pdf
        except BaseException as exc:
            # Roll back only our own just-published, untouched sidecar.
            if owner is not None:
                try:
                    now=tex.stat(follow_symlinks=False)
                    if os.path.samestat(owner,now) and now.st_size==owner.st_size and now.st_mtime_ns==owner.st_mtime_ns:
                        tex.unlink()
                except FileNotFoundError:
                    pass
            if not isinstance(exc, FileExistsError):
                raise
        finally:
            for path in staged:
                path.unlink(missing_ok=True)
    raise FileExistsError('同名文件过多，请更换保存目录')
