from __future__ import annotations

import json
from dataclasses import asdict
import sys
import traceback
from pathlib import Path

from PySide6.QtCore import QSettings, Qt, QThread, QTimer, Signal
from PySide6.QtGui import QColor, QIcon, QKeySequence, QShortcut
from PySide6.QtWidgets import (QApplication, QCheckBox, QComboBox, QDialog,
    QDoubleSpinBox, QFileDialog, QHeaderView, QLabel, QLineEdit,
    QMainWindow, QMessageBox, QProgressBar, QPushButton, QSizePolicy, QSpinBox,
    QStackedWidget, QTextBrowser, QWidget)

from filenames import DEFAULT_TEMPLATE, NAMED_TEMPLATE, EXAMPLE, compile_template
from analysis import BACKGROUND_ID, Metadata, Stopped, analyze, discover, fmt, is_noise, parse
from report import export_pdf, number
from ui_style import STYLE, audio_art, icon, logo


from controls import label, button, stack, bar, rule, table, item, open_path
from experiments import APP, VERSION, DEFAULT_OUTPUT, DOOR, PRESETS, Profile, show_value
from dialogs import ReportInfo, ProfileEditor


class Task(QThread):
    done = Signal(object)
    failed = Signal(str)
    tick = Signal(int,int,str)
    def __init__(self, fn, parent):
        super().__init__(parent)
        self.fn = fn

    def run(self):
        try:
            data = self.fn(self)
            if self.isInterruptionRequested():
                raise Stopped
        except Stopped:
            self.failed.emit('已取消，未修改录音。')
        except Exception as exc:
            self.failed.emit(str(exc) or type(exc).__name__)
        else:
            self.done.emit(data)


class Options(QDialog):
    def __init__(self, parent):
        super().__init__(parent)
        self.setWindowTitle('分析设置')
        self.setMinimumWidth(460)
        lay = stack(self,25,12)
        lay.addWidget(label('分析设置','title'))
        opts = bar(12)
        self.start = QDoubleSpinBox()
        self.start.setRange(0,3600)
        self.start.setDecimals(2)
        self.start.setValue(parent.start)
        self.start.setSuffix(' s')
        self.ch = QSpinBox()
        self.ch.setRange(1,32)
        self.ch.setValue(parent.ch)
        for title,widget in [('截取起点',self.start),('读取声道',self.ch)]:
            opts.addWidget(label(title,'small'))
            opts.addWidget(widget,1)
        lay.addLayout(opts)
        self.info = label('','sub')
        self.start.valueChanged.connect(self.describe)
        self.describe()
        lay.addWidget(self.info)
        lay.addWidget(label('默认取第一声道。仅读取原文件，不保存裁剪副本。','sub'))
        lay.addSpacing(8)
        controls = bar()
        controls.addWidget(button('恢复默认',self.defaults,style='soft'))
        controls.addStretch()
        controls.addWidget(button('取消',self.reject))
        controls.addWidget(button('确定',self.accept,style='primary'))
        lay.addLayout(controls)

    def describe(self,*args):
        start = self.start.value()
        self.info.setText(f'截取 {fmt(start)}–{fmt(start+10)} s，取中央最多 262,144 点加 Hann 窗做 FFT。')

    def defaults(self):
        self.start.setValue(3)
        self.ch.setValue(1)


class FilenameRules(QDialog):
    """Edit a rule against the current batch without changing files or running FFT."""
    def __init__(self, parent):
        super().__init__(parent)
        self.setWindowTitle('文件名规则')
        self.setMinimumWidth(630)
        self.paths = list(parent.paths)
        self.index = max(0, parent.grid.currentRow()) if self.paths else 0
        self.bad = []
        lay = stack(self,24,10)
        lay.addWidget(label('文件名规则','title'))
        lay.addWidget(label('用 _ 分段，{} 提取一个数值，* 跳过段内文字。单独的 * 跳过一整段。','sub'))
        lay.addWidget(label('默认顺序：测量位置、音响距门、开角、声源频率、木棍伸出长。','sub'))
        lay.addSpacing(3)
        row = bar(5)
        row.addWidget(label('识别模板','section'))
        row.addStretch()
        for caption, text in [('通配示例','{}_{}*_*{}_...'),('按字段名',NAMED_TEMPLATE)]:
            row.addWidget(button(caption,lambda t=text:self.editor.setText(t),style='soft',tip=text))
        lay.addLayout(row)
        self.editor = QLineEdit(parent.template)
        self.editor.setAccessibleName('识别模板')
        self.editor.setObjectName('template')
        self.editor.setPlaceholderText(DEFAULT_TEMPLATE)
        lay.addWidget(self.editor)
        self.tip = label('','sub')
        self.tip.setWordWrap(True)
        lay.addWidget(self.tip)
        lay.addSpacing(6)
        lay.addWidget(rule())
        row = bar(8)
        row.addWidget(label('识别预览','section'))
        self.summary = label('','sub')
        row.addWidget(self.summary)
        row.addStretch()
        self.find_bad = button('查看未匹配',self.next_bad,style='soft')
        row.addWidget(self.find_bad)
        lay.addLayout(row)
        row = bar(5)
        self.sample = QLineEdit()
        self.sample.setAccessibleName('预览文件名')
        self.sample.setPlaceholderText('粘贴一个 WAV 文件名试读')
        row.addWidget(self.sample,1)
        for caption, step in [('上一条',-1),('下一条',1)]:
            b = button(caption,lambda d=step:self.set_sample(self.index+d),style='soft')
            b.setVisible(len(self.paths)>1)
            row.addWidget(b)
        lay.addLayout(row)
        values = QWidget()
        values.setObjectName('filenamePreview')
        values.setAttribute(Qt.WA_StyledBackground)
        row = stack(values,(8,13,8,13),4,True)
        self.fields = []
        for field in ('测点 / cm','音响 / cm','开角 / °','声源 / Hz','伸出长 / cm'):
            col = stack(gap=5)
            col.addWidget(label(field,'sub'),0,Qt.AlignHCenter)
            value = label('—','section')
            value.setAlignment(Qt.AlignCenter)
            value.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Preferred)
            col.addWidget(value)
            self.fields.append(value)
            row.addLayout(col,1)
        lay.addWidget(values)
        self.message = label('','sub')
        self.message.setWordWrap(True)
        lay.addWidget(self.message)
        lay.addSpacing(4)
        controls = bar()
        controls.addWidget(button('恢复默认',lambda:self.editor.setText(DEFAULT_TEMPLATE),style='soft'))
        controls.addStretch()
        controls.addWidget(button('取消',self.reject))
        self.submit = button('应用规则',self.accept,style='primary')
        self.submit.setDefault(True)
        controls.addWidget(self.submit)
        lay.addLayout(controls)
        # Only the explicit submit action should accept a typed rule.
        for b in self.findChildren(QPushButton):
            b.setAutoDefault(False)
        self.editor.textChanged.connect(self.check)
        self.sample.textEdited.connect(lambda value:self.sample.setToolTip(value))
        self.sample.textChanged.connect(self.preview)
        self.set_sample(self.index)
        self.check()
        self.editor.setFocus()

    @property
    def template(self):
        return self.editor.text().strip()

    def set_sample(self, index):
        self.index = index % len(self.paths) if self.paths else 0
        p = self.paths[self.index] if self.paths else Path(EXAMPLE)
        self.sample.setText(p.name)
        self.sample.setToolTip(str(p))
        self.sample.setCursorPosition(0)
        self.preview()

    def next_bad(self):
        if self.bad:
            self.set_sample(next((i for i in self.bad if i>self.index),self.bad[0]))

    @staticmethod
    def describe(widget, message, error=False):
        widget.setObjectName('issue' if error else 'sub')
        widget.setText(message)
        widget.style().unpolish(widget)
        widget.style().polish(widget)

    def check(self, *_):
        self.bad = []
        template = self.template
        try:
            compile_template(template)
        except ValueError as exc:
            self.describe(self.tip, str(exc), True)
            self.summary.clear()
            self.submit.setEnabled(False)
        else:
            self.submit.setEnabled(True)
            self.describe(self.tip, '末尾的 ... 补齐其余字段。要调换顺序，请点“按字段名”后移动对应片段。')
            for index, path in enumerate(self.paths):
                try:
                    parse(path, template)
                except ValueError:
                    self.bad.append(index)
            n = len(self.paths)
            self.describe(self.summary, f'已匹配 {n-len(self.bad)} / {n}' if n else '可修改示例文件名试读', bool(self.bad))
        self.find_bad.setVisible(bool(self.bad))
        self.preview()

    def preview(self, *_):
        values = ['—'] * 5
        message, error = '', False
        if self.submit.isEnabled():
            name = self.sample.text().strip().strip('"')
            if not name.lower().endswith('.wav'):
                name += '.wav'
            try:
                k = parse(Path(name), self.template)
            except ValueError as exc:
                message, error = str(exc), True
            else:
                values = [fmt(k.receiver), fmt(k.speaker), number(k.angle), fmt(k.tone), fmt(k.length)]
                message = ('伸出长为 0 cm，开角已按 0° 处理。' if k.length == 0 else
                           '预览只读取文件名，不会修改原始录音。')
        for widget, value in zip(self.fields, values, strict=True):
            widget.setText(value)
            widget.setToolTip(value)
        self.describe(self.message,message,error)



class Window(QMainWindow):
    def __init__(self, settings=None):
        super().__init__()
        self.setWindowTitle(APP+'  ·  声学实验分析  /  PDF + TeX')
        self.setWindowIcon(QIcon(logo(96)))
        self.setMinimumSize(930,620)
        self.resize(1240,784)
        self.setAcceptDrops(True)
        self.settings = settings if settings is not None else QSettings(APP,'ToneTrace-Community')
        self.profiles={}
        try:
            saved=json.loads(str(self.settings.value('profiles','[]')))
        except (ValueError,TypeError,RecursionError):
            saved=[]
        for data in saved if isinstance(saved,list) else []:
            try:
                profile=Profile.from_dict(data)
            except (ValueError,TypeError,RecursionError):
                continue
            if profile.name not in PRESETS:
                self.profiles[profile.name]=profile
        self.profile=None
        self.last_meta=None
        self.template = str(self.settings.value('template',DEFAULT_TEMPLATE))
        try:
            compile_template(self.template)
        except ValueError:
            self.template = DEFAULT_TEMPLATE
        self.door_start,self.door_ch=3.0,1
        self.paths = []
        self.noise = self.model = self.last_report = self.job = None
        self.result = None
        self.busy = False
        self.history = self.load_history()
        self.out = Path(self.settings.value('output',str(DEFAULT_OUTPUT)))
        frame = QWidget()
        self.setCentralWidget(frame)
        root = stack(frame,horizontal=True)
        self.rail = QWidget()
        self.rail.setObjectName('rail')
        self.rail.setFixedWidth(202)
        root.addWidget(self.rail)
        self.pages = QStackedWidget()
        root.addWidget(self.pages,1)
        self.make_rail()
        self.make_work()
        self.make_history()
        self.select_profile(str(self.settings.value('active','通用频谱')))
        self.refresh_history()
        self.show_page(0)
        for key,action in [('Ctrl+O',self.pick_wavs),('Ctrl+Shift+O',self.pick_folder),('Ctrl+Return',self.generate),('Ctrl+T',self.rules),('Ctrl+N',self.reset),('F1',self.help)]:
            shortcut = QShortcut(QKeySequence(key),self)
            shortcut.activated.connect(action)
        rem = QShortcut(QKeySequence('Delete'),self.grid)
        rem.setContext(Qt.WidgetShortcut)
        rem.activated.connect(self.remove_selected)

    def make_rail(self):
        side = stack(self.rail,(12,22,12,15),5)
        line = bar(10)
        line.setContentsMargins(6,0,0,0)
        logo_view = QLabel()
        logo_view.setPixmap(logo(32))
        line.addWidget(logo_view)
        line.addWidget(label(APP,'brand'))
        line.addStretch()
        side.addLayout(line)
        side.addSpacing(19)
        self.fresh = button('新建批次',self.reset,'new','nav','新建批次  Ctrl+N')
        side.addWidget(self.fresh)
        self.tabs = [button('批量分析',lambda:self.show_page(0),'wave','nav'),button('报告记录',lambda:self.show_page(1),'clock','nav')]
        for tab in self.tabs:
            tab.setCheckable(True)
            side.addWidget(tab)
        side.addSpacing(15)
        side.addWidget(rule())
        side.addSpacing(10)
        side.addWidget(label('    最近报告','micro'))
        self.recent = stack(gap=2)
        side.addLayout(self.recent)
        side.addStretch()
        side.addWidget(button('命名与使用说明',self.help,'help','nav'))
        self.options_btn = button('分析设置',self.options,'sliders','nav')
        side.addWidget(self.options_btn)
        side.addSpacing(4)
        side.addWidget(rule())
        footer = bar(8)
        footer.setContentsMargins(10,11,0,0)
        lock = QLabel()
        lock.setPixmap(icon('lock','#707070',16).pixmap(16,16))
        footer.addWidget(lock)
        footer.addWidget(label('本地处理 · 离线可用','micro'))
        footer.addStretch()
        side.addLayout(footer)

    def make_work(self):
        page = QWidget()
        page.setObjectName('main')
        self.pages.addWidget(page)
        main = stack(page,(32,24,32,22),0)
        title = bar()
        title.addWidget(label('批量分析','title'))
        title.addStretch()
        self.rules_btn = button('文件名规则',self.rules,'braces','soft')
        title.addWidget(self.rules_btn)
        self.params = button('',self.options,'sliders','soft')
        title.addWidget(self.params)
        main.addLayout(title)
        main.addSpacing(22)
        row=bar(8)
        row.addWidget(label('实验方案','small'))
        self.profile_box=QComboBox()
        self.profile_box.setObjectName('profile')
        self.profile_box.setMinimumWidth(165)
        self.profile_box.setMaximumWidth(260)
        self.profile_box.setSizePolicy(QSizePolicy.Expanding,QSizePolicy.Fixed)
        self.profile_box.activated.connect(lambda i:self.select_profile(self.profile_box.itemText(i)) if self.profile_box.itemText(i)!=(self.profile.name if self.profile else DOOR) else None)
        row.addWidget(self.profile_box,1)
        self.edit_btn=button('字段与函数',self.edit_profile,'edit','soft')
        row.addWidget(self.edit_btn)
        self.new_btn=button('新建方案',lambda:self.edit_profile(True),'plus','soft')
        row.addWidget(self.new_btn)
        row.addStretch(1)
        self.mode_hint=label('','sub')
        self.mode_hint.setSizePolicy(QSizePolicy.Preferred,QSizePolicy.Preferred)
        self.mode_hint.setMinimumWidth(0)
        self.mode_hint.setAlignment(Qt.AlignRight|Qt.AlignVCenter)
        row.addWidget(self.mode_hint,1)
        main.addLayout(row)
        main.addSpacing(16)
        self.content = QStackedWidget()
        main.addWidget(self.content,1)
        self.drop = QWidget()
        self.drop.setObjectName('drop')
        self.drop.setAttribute(Qt.WA_StyledBackground)
        zone = stack(self.drop,12,0)
        zone.addStretch(6)
        picture = QLabel()
        picture.setPixmap(audio_art())
        zone.addWidget(picture,0,Qt.AlignHCenter)
        zone.addSpacing(9)
        zone.addWidget(label('将 WAV 文件或文件夹拖到这里','hero'),0,Qt.AlignHCenter)
        zone.addSpacing(8)
        zone.addWidget(label('支持同时导入多个录音目录，自动按文件名识别实验条件。','sub'),0,Qt.AlignHCenter)
        zone.addSpacing(20)
        controls = bar(10)
        controls.addStretch()
        controls.addWidget(button('选择 WAV',self.pick_wavs,'plus','primary','选择一个或多个 WAV 文件  Ctrl+O'))
        controls.addWidget(button('导入文件夹',self.pick_folder,'folder','','导入文件夹  Ctrl+Shift+O'))
        controls.addStretch()
        zone.addLayout(controls)
        zone.addSpacing(23)
        self.example = label('','sub')
        zone.addWidget(self.example,0,Qt.AlignHCenter)
        zone.addStretch(7)
        self.content.addWidget(self.drop)
        filled = QWidget()
        fill = stack(filled,0,9)
        controls = bar(5)
        self.count = label('','section')
        controls.addWidget(self.count)
        controls.addStretch()
        controls.addWidget(button('添加 WAV',self.pick_wavs,'plus','soft'))
        controls.addWidget(button('添加文件夹',self.pick_folder,'folder','soft'))
        controls.addWidget(button('移除选中',self.remove_selected,'trash','soft'))
        fill.addLayout(controls)
        self.door_columns=['测点 / cm','音响 / cm','开角 / °','伸出 / cm','声源 / Hz','主频 / Hz','幅值 / dBFS']
        self.grid = table(['来源','录音文件',*self.door_columns,'状态'])
        self.grid.horizontalHeader().setSectionResizeMode(1,QHeaderView.Interactive)
        for i,sz in enumerate([52,290,69,69,61,68,72,94,100,68]):
            self.grid.setColumnWidth(i,sz)
        self.grid.horizontalHeaderItem(0).setToolTip('生成报告后显示与 PDF 对应的 WAV 编号')
        self.grid.horizontalHeader().setStretchLastSection(True)
        self.grid.cellDoubleClicked.connect(self.row_info)
        fill.addWidget(self.grid,1)
        self.content.addWidget(filled)
        main.addSpacing(16)
        self.attach_panel=QWidget()
        opts = stack(self.attach_panel,0,8,True)
        opts.addWidget(label('附加数据','small'))
        self.attachments = []
        for key,field,glyph in [('noise','底噪 WAV','mic'),('model','COMSOL 数据','table')]:
            pick = button(field,lambda k=key:self.pick_attach(k),glyph,'attachment')
            pick.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Fixed)
            opts.addWidget(pick,1)
            clear = button('',lambda k=key:self.set_attachment(k,None),'close','tool','移除'+field)
            clear.setFixedSize(26,26)
            opts.addWidget(clear)
            self.attachments.append((key,field,pick,clear))
        main.addWidget(self.attach_panel)
        main.addSpacing(15)
        self.progress = QProgressBar()
        self.progress.setTextVisible(False)
        self.progress.hide()
        main.addWidget(self.progress)
        main.addWidget(rule())
        main.addSpacing(12)
        out = bar(7)
        out.addWidget(label('保存到','sub'))
        self.dir_label = label('','small')
        self.dir_label.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Preferred)
        out.addWidget(self.dir_label,1)
        self.dir_btn = button('更改目录',self.pick_output,'folder','soft')
        out.addWidget(self.dir_btn)
        main.addLayout(out)
        main.addSpacing(8)
        actions = bar()
        self.status = label('','sub')
        self.status.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Preferred)
        actions.addWidget(self.status,1)
        self.auto = QCheckBox('导入后填写报告')
        self.auto.setToolTip('一次性拖入所有录音后，自动弹出报告信息，确认后才生成 PDF 和 TeX。')
        self.auto.setCursor(Qt.PointingHandCursor)
        actions.addWidget(self.auto)
        actions.addSpacing(6)
        self.issues = button('查看详情',self.show_issues,style='soft')
        self.issues.hide()
        actions.addWidget(self.issues)
        self.tex_btn = button('打开 TeX',lambda:open_path(self.last_report.with_suffix('.tex') if self.last_report else None,self),'braces','soft','打开与 PDF 同名的可编辑 XeLaTeX 源码')
        actions.addWidget(self.tex_btn)
        self.open_btn = button('打开 PDF',lambda:open_path(self.last_report,self),'ext')
        self.open_btn.hide()
        self.tex_btn.hide()
        actions.addWidget(self.open_btn)
        self.stop_btn = button('取消',self.stop)
        self.stop_btn.hide()
        actions.addWidget(self.stop_btn)
        self.run_btn = button('生成报告',self.generate,'arrow','primary','填写报告信息、分析录音，同步生成 PDF 和 TeX  Ctrl+Enter')
        self.run_btn.setMinimumSize(133,41)
        actions.addWidget(self.run_btn)
        main.addLayout(actions)

    def make_history(self):
        page = QWidget()
        page.setObjectName('main')
        lay = stack(page,(32,30,32,27),14)
        title = bar()
        title.addWidget(label('报告记录','title'))
        title.addStretch()
        title.addWidget(button('清空记录',self.clear_history,style='soft'))
        lay.addLayout(title)
        lay.addWidget(label('双击打开 PDF。可在相同目录找到同名 TeX 源码。','sub'))
        self.hist = table(['实验报告','实测条数','保存目录'])
        self.hist.horizontalHeader().setSectionResizeMode(0,QHeaderView.Stretch)
        self.hist.setColumnWidth(1,90)
        self.hist.setColumnWidth(2,230)
        self.hist.cellDoubleClicked.connect(lambda r,c:self.open_history(r))
        lay.addWidget(self.hist,1)
        actions = bar()
        actions.addStretch()
        actions.addWidget(button('打开文件夹',lambda:self.open_history(self.hist.currentRow(),True),'folder'))
        actions.addWidget(button('打开报告',lambda:self.open_history(self.hist.currentRow()),'ext','primary'))
        lay.addLayout(actions)
        self.pages.addWidget(page)

    def load_history(self):
        try:
            history = json.loads(str(self.settings.value('history','[]')))
            return [(str(p),int(n)) for p,n in history if str(p).lower().endswith('.pdf')][:40]
        except (ValueError,TypeError):
            return []

    def refresh_history(self):
        while self.recent.count():
            self.recent.takeAt(0).widget().deleteLater()
        self.hist.setRowCount(len(self.history))
        if not self.history:
            self.recent.addWidget(label('    暂无报告','sub'))
        for i,(name,count) in enumerate(self.history):
            p = Path(name)
            if i<4:
                title = p.stem.rsplit('-',1)[-1].replace('年','-').replace('月','-').replace('日','')
                b = button(title,lambda index=i:self.open_history(index),'pdf','nav',name)
                b.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Fixed)
                self.recent.addWidget(b)
            for col,v in enumerate((p.name,count,p.parent)):
                self.hist.setItem(i,col,item(v))
        if self.history:
            self.hist.selectRow(0)

    def open_history(self,index,folder=False):
        if 0<=index<len(self.history):
            p = Path(self.history[index][0])
            open_path(p.parent if folder else p,self)

    def clear_history(self):
        if self.history and QMessageBox.question(self,'清空记录','只清空列表，不删除 PDF 和 TeX。是否继续？')==QMessageBox.Yes:
            self.history = []
            self.settings.remove('history')
            self.refresh_history()

    def show_page(self,i):
        self.pages.setCurrentIndex(i)
        for index,b in enumerate(self.tabs):
            b.setChecked(index==i)

    def set_status(self,text,style='sub'):
        self.status.setObjectName(style)
        self.status.setToolTip(text)
        self.status.setText(text)
        self.status.style().unpolish(self.status)
        self.status.style().polish(self.status)

    def invalidate(self):
        self.result = self.last_report = None
        self.issues.hide()
        self.open_btn.hide()
        self.tex_btn.hide()

    def select_profile(self,name):
        if self.busy:
            return
        choices={**PRESETS,**self.profiles}
        previous=self.profile
        self.profile=choices.get(name)
        p=self.profile
        if previous and not p:
            matches=[path for path in self.paths if is_noise(path) or path==self.noise]
            if len(matches)==1 and (not self.noise or self.noise==matches[0]):
                self.noise=matches[0]
                self.paths.remove(self.noise)
        name=p.name if p else DOOR
        self.profile_box.blockSignals(True)
        self.profile_box.clear()
        self.profile_box.addItems([DOOR,*choices])
        self.profile_box.setCurrentText(name)
        self.profile_box.setToolTip(name)
        self.profile_box.blockSignals(False)
        self.settings.setValue('active',name)
        self.group=str(self.settings.value(self.identity_key('group'),'' if p else Metadata.group))
        self.people=str(self.settings.value(self.identity_key('people'),'' if p else Metadata.people))
        self.last_meta=None
        self.start,self.ch=(p.start,p.channel) if p else (self.door_start,self.door_ch)
        self.attach_panel.setVisible(not p)
        self.rules_btn.setVisible(not p)
        self.edit_btn.setVisible(bool(p))
        self.options_btn.setText('  方案设置' if p else '  分析设置')
        self.options_btn.setToolTip('编辑字段、函数和分析参数' if p else '设置门缝实验截取起点与声道')
        self.mode_hint.setText(p.search_text if p else '按声源频率寻峰')
        self.mode_hint.setToolTip(self.mode_hint.text())
        headers=['来源','录音文件',*(p.columns if p else self.door_columns),'状态']
        self.grid.setColumnCount(len(headers))
        self.grid.setHorizontalHeaderLabels(headers)
        if p:
            widths=[52,270, *[min(200,max(82,self.grid.fontMetrics().horizontalAdvance(h)+14)) for h in p.columns],68]
        else:
            widths=[52,290,69,69,61,68,72,94,100,68]
        for index,width in enumerate(widths):
            self.grid.setColumnWidth(index,width)
        self.size_filenames()
        self.paths.sort(key=self.sort_key)
        self.invalidate()
        self.refresh()

    def identity_key(self,key):
        if self.profile:
            return 'authors/'+self.profile.name.encode('utf8').hex()+'/'+key
        return key

    def edit_profile(self,new=False,params=False):
        if self.busy:
            return
        dialog=ProfileEditor(self,None if new else self.profile)
        if params:
            dialog.tabs.setCurrentIndex(1)
        if dialog.exec()==QDialog.Accepted and dialog.value:
            p=dialog.value
            self.profiles[p.name]=p
            self.settings.setValue('profiles',json.dumps([asdict(v) for v in self.profiles.values()],ensure_ascii=False))
            self.select_profile(p.name)
        dialog.deleteLater()

    def size_filenames(self):
        if self.profile:
            others=sum(self.grid.columnWidth(i) for i in range(2,self.grid.columnCount()-1))
            self.grid.setColumnWidth(1,max(178,self.width()-others-405))
        else:
            self.grid.setColumnWidth(1,max(185,self.width()-931))

    def refresh(self):
        p=self.profile
        if p and not p.duration:
            span = f'{fmt(self.start)} s 至末尾' if self.start else '整段录音'
        else:
            span = f'{fmt(self.start)}–{fmt(self.start+(p.duration if p else 10))} s'
        self.params.setText(f'  {span}   ·   Hann 窗   ·   声道 {self.ch}')
        custom = self.template != DEFAULT_TEMPLATE
        self.rules_btn.setText('  文件名规则' + (' · 自定义' if custom else ''))
        self.rules_btn.setToolTip(self.template+'\n编辑模板并试读文件名  Ctrl+T')
        hint = '当前模板   '+self.template if custom else '命名示例   '+EXAMPLE
        if p:
            hint='文件名模板   '+p.template if p.template!='*' else '支持任意 WAV 文件名'
        self.example.setText(self.example.fontMetrics().elidedText(hint, Qt.ElideRight, 565))
        self.example.setToolTip(hint)
        self.content.setCurrentIndex(1 if self.paths else 0)
        self.dir_label.setText(str(self.out))
        self.dir_label.setToolTip(str(self.out))
        self.run_btn.setEnabled(bool(self.paths) and not self.busy)
        self.count.setText(f'实测录音  {len(self.paths)}')
        self.grid.setRowCount(len(self.paths))
        done = {r.path:(code, r) for code, r in self.result.sourced()} if self.result else {}
        failed = dict(self.result.errors) if self.result else {}
        invalid = 0
        for i,p in enumerate(self.paths):
            code, data = done.get(p, ('—', None))
            why = failed.get(p,'')
            if self.profile:
                values=['—']*len(self.profile.columns)
                try:
                    if data:
                        values=data.cells()
                    else:
                        parsed=self.profile.parse(p)
                        values[:len(parsed)]=[show_value(x) for x in parsed.values()]
                except ValueError as exc:
                    why=str(exc)
            else:
                values=['—']*5
                try:
                    k=parse(p,self.template)
                    values=[fmt(k.receiver),fmt(k.speaker),number(k.angle),fmt(k.length),fmt(k.tone)]
                except ValueError as exc:
                    why=str(exc)
                values.extend([f'{data.peak.hz:.4f}' if data else '—',f'{data.peak.db:.4f}' if data else '—'])
            state = '需检查' if why else ('待分析' if not data else ('有提示' if data.note else '完成'))
            invalid += int(bool(why))
            values = [code,p.name,*values,state]
            msg = why or (data.note if data else '')
            info = (f'来源 {code}\n' if data else '') + str(p) + ('\n'+msg if msg else '')
            for col,value in enumerate(values):
                obj = item(value,info)
                if col!=1:
                    obj.setTextAlignment(Qt.AlignCenter)
                if col==len(values)-1 and (msg or data):
                    obj.setForeground(QColor('#8f4b14' if msg else '#15744d'))
                self.grid.setItem(i,col,obj)
        for key,title,pick,clear in self.attachments:
            path = getattr(self,key)
            clear.setVisible(bool(path))
            pick.setToolTip(str(path) if path else '可选：添加'+title)
            name = path.name if path else title+'（可选）'
            if key == 'noise' and self.result and self.result.noise:
                name = f'{BACKGROUND_ID}   {name}'
            pick.setText('  '+pick.fontMetrics().elidedText(name,Qt.ElideMiddle,210))
        if not self.result:
            if invalid:
                where='字段与函数' if self.profile else '文件名规则'
                self.set_status(f'{invalid} 个文件名未匹配，请检查“{where}”。','issue')
            elif self.paths:
                self.set_status('点击“生成报告”填写报告信息。')
            else:
                self.set_status('同名报告自动编号，不覆盖原件。')

    def resizeEvent(self,event):
        super().resizeEvent(event)
        if hasattr(self,'grid'):
            self.size_filenames()

    def row_info(self,index,col):
        QMessageBox.information(self,'录音信息',self.grid.item(index,0).toolTip())

    def reset(self):
        if self.busy:
            return
        if self.paths and not self.last_report and QMessageBox.question(self,'新建批次','清空当前导入列表？不会删除源文件。')!=QMessageBox.Yes:
            return
        self.show_page(0)
        self.paths.clear()
        self.auto.setChecked(False)
        self.last_meta=None
        self.noise = self.model = None
        self.invalidate()
        self.refresh()

    def remove_selected(self):
        if self.busy:
            return
        selected = {index.row() for index in self.grid.selectionModel().selectedRows()}
        if not selected:
            self.set_status('请先选中要移除的录音，可按 Ctrl 多选。')
            return
        self.paths = [p for i,p in enumerate(self.paths) if i not in selected]
        self.last_meta=None
        self.invalidate()
        self.refresh()

    def options(self):
        if self.busy:
            return
        if self.profile:
            self.edit_profile(params=True)
            return
        dialog = Options(self)
        if dialog.exec()==QDialog.Accepted:
            self.start,self.ch = dialog.start.value(),dialog.ch.value()
            self.door_start,self.door_ch=self.start,self.ch
            self.invalidate()
            self.refresh()
        dialog.deleteLater()

    def sort_key(self, path):
        try:
            if self.profile:
                return (0,tuple(self.profile.parse(path).values()),str(path))
            return (0,parse(path, self.template),str(path))
        except ValueError:
            return (1,str(path))

    def rules(self):
        if self.busy:
            return
        if self.profile:
            self.edit_profile()
            return
        dialog = FilenameRules(self)
        template = dialog.template if dialog.exec() == QDialog.Accepted else self.template
        dialog.deleteLater()
        if template != self.template:
            self.template = template
            self.settings.setValue('template', self.template)
            self.paths.sort(key=self.sort_key)
            self.invalidate()
            self.refresh()

    def pick_wavs(self):
        if self.busy:
            return
        files,_ = QFileDialog.getOpenFileNames(self,'选择实测录音',self.last_dir(),'WAV 录音 (*.wav)')
        if files:
            self.add_paths(files)

    def pick_folder(self):
        if not self.busy:
            p = QFileDialog.getExistingDirectory(self,'选择录音文件夹',self.last_dir())
            if p:
                self.add_paths([p])

    def last_dir(self):
        return str(self.settings.value('input',str(Path.home())))

    def pick_output(self):
        p = QFileDialog.getExistingDirectory(self,'选择报告保存目录',str(self.out if self.out.is_dir() else Path.home()))
        if p:
            self.out = Path(p)
            self.settings.setValue('output',str(self.out))
            self.dir_label.setText(str(self.out))
            self.dir_label.setToolTip(str(self.out))
            self.last_report=None
            self.open_btn.hide()
            self.tex_btn.hide()
            self.set_status('保存目录已更改。')

    def pick_attach(self,key):
        if self.busy:
            return
        p,_ = QFileDialog.getOpenFileName(self,'选择底噪录音' if key=='noise' else '选择 COMSOL 模拟数据',self.last_dir(),
                                          'WAV 录音 (*.wav)' if key=='noise' else 'Excel 工作簿 (*.xlsx)')
        if p:
            self.set_attachment(key,Path(p).resolve())

    def set_attachment(self,key,p):
        if self.busy:
            return
        setattr(self,key,p)
        if key=='noise' and p in self.paths:
            self.paths.remove(p)
        self.invalidate()
        self.refresh()

    def dragEnterEvent(self,event):
        if not self.busy and event.mimeData().hasUrls() and any(u.isLocalFile() for u in event.mimeData().urls()):
            event.acceptProposedAction()
            self.drop.setProperty('active',True)
            self.drop.style().polish(self.drop)

    def dragLeaveEvent(self,event):
        self.drop.setProperty('active',False)
        self.drop.style().polish(self.drop)

    def dropEvent(self,event):
        self.dragLeaveEvent(event)
        if not self.busy:
            self.add_paths([url.toLocalFile() for url in event.mimeData().urls() if url.isLocalFile()])
            event.acceptProposedAction()

    def add_paths(self,paths):
        if self.busy or not paths:
            return
        self.show_page(0)
        self.run_task(lambda task:discover(paths,task.isInterruptionRequested),self.imported,'正在查找录音…')

    def imported(self,files):
        if not files:
            self.set_status('未找到 WAV 录音，请选择其他目录。','issue')
            return
        noise,model,waves = set(),set(),set(self.paths)
        for f in files:
            if self.profile and f.suffix.lower()=='.wav':
                waves.add(f)
            elif self.profile:
                continue
            elif is_noise(f) or f==self.noise:
                noise.add(f)
            elif f.suffix.lower()=='.xlsx' and not f.name.startswith('~$'):
                model.add(f)
            elif f.suffix.lower()=='.wav':
                waves.add(f)
        if not (noise or model or waves-set(self.paths)):
            self.set_status('没有新的录音，请导入 WAV 或录音目录。' if self.profile else '没有新的录音。可导入 WAV 文件、文件夹或模拟工作簿。')
            return
        for entries,key,title in [(noise,'noise','底噪'),(model,'model','模拟数据')]:
            if len(entries)>1:
                QMessageBox.warning(self,'多个附件',f'检测到多份{title}，未自动选择。请在下方指定一份。')
                setattr(self,key,None)
            elif entries:
                setattr(self,key,next(iter(entries)))
        self.settings.setValue('input',str(files[0].parent))
        added = bool(waves-set(self.paths))
        if added:
            self.last_meta=None
        self.paths = sorted(waves,key=self.sort_key)
        self.invalidate()
        self.refresh()

        if self.auto.isChecked() and added and self.paths:
            self.generate()

    def set_busy(self,on,cancellable=True):
        self.busy = on
        for w in [self.auto,self.fresh,self.options_btn,self.params,self.rules_btn,self.profile_box,self.edit_btn,self.new_btn,self.content,self.dir_btn,*[v for _,_,b,c in self.attachments for v in (b,c)]]:
            w.setEnabled(not on)
        self.run_btn.setEnabled(not on and bool(self.paths))
        self.progress.setVisible(on)
        self.stop_btn.setVisible(on and cancellable)
        if on:
            self.progress.setRange(0,0)
            self.stop_btn.setEnabled(True)

    def stop(self):
        if self.job:
            self.stop_btn.setEnabled(False)
            self.job.requestInterruption()
            self.set_status('正在取消…')

    def run_task(self,fn,callback,status,cancellable=True):
        if self.busy:
            return
        self.set_busy(True,cancellable)
        self.set_status(status)
        task = Task(fn,self)
        self.job = task
        def finish(value,fail=False):
            task.wait()
            self.job = None
            self.set_busy(False)
            if fail:
                self.set_status(value,'issue')
                if not value.startswith('已取消'):
                    QMessageBox.warning(self,'操作未完成',value)
            else:
                callback(value)
            task.deleteLater()
        task.tick.connect(self.update_progress)
        task.done.connect(lambda result:finish(result),Qt.QueuedConnection)
        task.failed.connect(lambda reason:finish(reason,True),Qt.QueuedConnection)
        task.start()

    def update_progress(self,index,total,name):
        self.progress.setRange(0,total)
        self.progress.setValue(index)
        self.set_status(f'正在分析 {index}/{total}    {name}')

    def generate(self):
        if self.busy or not self.paths:
            return
        self.show_page(0)
        dialog=ReportInfo(self)
        accepted=dialog.exec()==QDialog.Accepted
        meta=dialog.meta
        dialog.deleteLater()
        if not accepted or not meta:
            return
        self.last_meta=meta
        self.group,self.people=meta.group,meta.people
        self.settings.setValue(self.identity_key('group'),self.group)
        self.settings.setValue(self.identity_key('people'),self.people)
        self.invalidate()
        paths=list(self.paths)
        noise,model=(None,None) if self.profile else (self.noise,self.model)
        self.run_task(lambda t:analyze(paths,meta,noise,model,t.tick.emit,t.isInterruptionRequested),
                      lambda result:self.analyzed(result,meta),'正在分析录音…')

    def analyzed(self,result,meta):
        self.result = result
        self.refresh()
        self.issues.setVisible(bool(result.errors or result.warnings or any(r.note for r in result.rows)))
        if not result.rows:
            self.set_status('没有可用录音，未生成报告。','issue')
            self.show_issues()
            return
        if result.errors:
            self.set_status(f'有 {len(result.errors)} 个文件需要检查。','issue')
            if not self.show_issues(confirm=True):
                return
        output = self.out
        self.run_task(lambda t:export_pdf(result,meta,output),self.saved,'正在生成 PDF 和 TeX…',False)

    def show_issues(self,confirm=False):
        r = self.result
        if not r:
            return False
        dialog = QDialog(self)
        dialog.resize(640,410)
        dialog.setWindowTitle('分析详情')
        lay = stack(dialog,22,14)
        lay.addWidget(label(f'有效录音 {len(r.rows)} 条，未纳入 {len(r.errors)} 个文件','section'))
        info = QTextBrowser()
        info.setPlainText('\n\n'.join([f'{p}\n{msg}' for p,msg in r.errors]+r.warnings+
                         [f'{a.path.name}\n{a.note}' for a in r.rows if a.note]))
        lay.addWidget(info,1)
        controls = bar()
        controls.addStretch()
        controls.addWidget(button('返回' if confirm else '关闭',dialog.reject))
        if confirm:
            controls.addWidget(button('仅用有效数据生成',dialog.accept,style='primary'))
        lay.addLayout(controls)
        return dialog.exec()==QDialog.Accepted

    def saved(self,path):
        self.last_report = path
        self.open_btn.show()
        self.tex_btn.setVisible(path.with_suffix('.tex').is_file())
        n = len(self.result.rows)
        parts = [f'{n} 条实测']
        if self.result.noise:
            parts.append('底噪')
        if self.result.model:
            parts.append(f'{len(self.result.model)} 条模拟')
        self.set_status('已保存 PDF + TeX  ·  '+'、'.join(parts),'done')
        self.history = ([(str(path),n)]+[entry for entry in self.history if entry[0]!=str(path)])[:40]
        self.settings.setValue('history',json.dumps(self.history,ensure_ascii=False))
        self.refresh_history()

    def help(self):
        d = QDialog(self)
        d.setWindowTitle('命名与使用说明')
        d.resize(610,540)
        outer = stack(d,22,12)
        info = QTextBrowser()
        info.setHtml(f'''<h2>从录音到实验报告</h2>
        <p><b>1　导入实测录音</b></p><p>将一个或多个文件夹拖进窗口，或用 Ctrl+O 多选 WAV。子目录也会扫描，自动跳过 _backup 和备份目录。</p>
        <p><b>测点距离_音响距门_开角_声源频率_木棍伸出长.wav</b><br/>{EXAMPLE}<br/>距离、伸出长用 cm，开角用度，频率用 Hz。允许纯数字字段。木棍伸出长为 0 时强制按 0°；测点距离按文件名读取。</p>
        <p><b>自定义文件名规则（Ctrl+T）</b></p><p>在“门缝隔音”方案中点击“文件名规则”。用 _ 分段，{{}} 提取数字，* 忽略同段内的其他文字，独立的 * 跳过一整段。示例：<b>{{}}_{{}}*_*{{}}_...</b>，末尾 ... 按默认顺序补齐剩余字段。也可写成 D{{}}cm_{{}}cm_{{}}deg_{{}}Hz_l{{}}cm。要改变字段顺序，点“按字段名”再移动片段。预览可切换录音；应用后会重新识别当前列表，并为下次启动记住模板。</p>
        <p><b>2　选择实验方案</b></p><p>“通用频谱”支持任意文件名；“频率响应”提供样品、距离、频率和计算式示例；“分段电平差”按公共分界时间比较前后两段。点“新建方案”设置字段、模板、时段、频段或目标频率，并添加自定义函数和结果列。公共字段在报告信息中填写。内置示例可另存副本。门缝隔音方案可另附底噪和 COMSOL 数据。</p>
        <p><b>3　生成 PDF 和 TeX</b></p><p>按 Ctrl+Enter 或点击“生成报告”，在弹窗中核对标题、日期、课题组、人员和温湿度，确认后开始分析。也可勾选“导入后填写报告”。日期优先识别 Session_YYYYMMDD_HHMMSS。同目录生成同名 PDF 和 UTF-8 编码的 TeX 源文件，重名时同步编号。用 XeLaTeX 编译源码时建议另选输出目录，避免覆盖原 PDF。</p>
        <p>门缝隔音方案默认只在内存截取第 3–13 秒，对中间最多 262,144 点去均值、加 Hann 窗并做 FFT。仅选标称频率附近的清晰谱峰，不自动降噪或扣减底噪。重复工况分表保留，缺测以破折号表示。</p>
        <p><b>4　核对 WAV 来源</b></p><p>主表中的“来源”与界面的编号一致。点击 PDF 中的 W01 等编号，可跳到文末索引核对原始目录、文件名、主频和幅值，再点索引编号返回。B01 代表底噪录音。模拟数据不分配 WAV 编号。</p>
        <p>没有检出目标音、文件名不合规或录音过短时会明确提示，不会填入假数据。双击录音可查看完整路径和说明。报告按实验日期命名，不覆盖同名文件。PDF 和 TeX 的来源索引含录音目录，分享前请核对。</p>''')
        outer.addWidget(info)
        outer.addWidget(button('知道了',d.accept,style='primary'),0,Qt.AlignRight)
        d.exec()

    def closeEvent(self,event):
        if self.busy:
            event.ignore()
            self.set_status('任务尚未结束，请取消或等待完成后关闭。')
        else:
            self.settings.sync()
            super().closeEvent(event)


def launch(paths):
    app = QApplication([sys.argv[0]])
    app.styleHints().setColorScheme(Qt.ColorScheme.Light)
    app.setStyle('Fusion')
    app.setStyleSheet(STYLE)
    app.setApplicationName(APP)
    app.setApplicationDisplayName(APP)
    app.setApplicationVersion(VERSION)
    app.setWindowIcon(QIcon(logo(96)))
    def unexpected(kind,value,tb):
        if sys.stderr:
            traceback.print_exception(kind,value,tb)
        QMessageBox.critical(None,'操作未完成',str(value) or kind.__name__)
    sys.excepthook = unexpected
    win = Window()
    screen = app.primaryScreen().availableGeometry()
    win.resize(min(1240,screen.width()-26),min(784,screen.height()-48))
    win.show()
    if paths:
        QTimer.singleShot(0,lambda:win.add_paths(paths))
    return app.exec()
