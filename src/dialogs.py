"""Modal report information and the editable experiment builder."""
from __future__ import annotations

from dataclasses import asdict
from pathlib import Path
from PySide6.QtCore import Qt, QDate, QTimer
from PySide6.QtWidgets import (QCheckBox, QComboBox,QDateEdit,QDialog,QDoubleSpinBox,
    QFileDialog,QHeaderView,QLineEdit,QMessageBox,QPushButton,QScrollArea,QSizePolicy,
    QSpinBox,QTabWidget,QTableWidgetItem,QTextBrowser,QWidget,QAbstractItemView)

from analysis import Metadata, session_date, today
from controls import label,button,stack,bar,rule,table,center_dialog
from experiments import (DOOR, PRESETS, Field, Calculation, Profile, KINDS, show_value)
from report import TITLE, report_stem
from formulas import required_environment


class ReportInfo(QDialog):
    """Keep changes local until the user explicitly approves this export."""
    def __init__(self, parent):
        super().__init__(parent)
        self.setWindowTitle('ToneTrace  ·  报告信息')
        self.setWindowModality(Qt.WindowModal)
        self.setMinimumWidth(520)
        self.meta=None
        p=parent.profile
        prev=parent.last_meta
        dates=sorted({day for path in parent.paths if (day:=session_date(path))})
        self.mixed=len(dates)>1
        day=prev.day if prev else (dates[0] if dates else today())
        lay=stack(self,(25,21,25,22),10)
        row=bar()
        row.addWidget(label('报告信息','title'))
        row.addStretch()
        row.addWidget(label(f'{len(parent.paths)} 份录音  ·  PDF + TeX','sub'))
        lay.addLayout(row)
        self.title=QLineEdit(prev.title if prev and prev.title else (p.name+'实验报告' if p else TITLE))
        self.title.setMaxLength(36)
        self.group=QLineEdit(parent.group)
        self.people=QLineEdit(parent.people)
        self.group.setMaxLength(26)
        self.people.setMaxLength(32)
        for name,widget in [('报告标题',self.title),('实验课题组',self.group),('实验人员',self.people)]:
            widget.setAccessibleName(name)
            if p and widget!=self.title:
                widget.setPlaceholderText('选填')
            lay.addWidget(label(name,'small'))
            lay.addWidget(widget)
        self.date=QDateEdit()
        self.date.setCalendarPopup(True)
        self.date.setDisplayFormat('yyyy-MM-dd')
        self.date.setDateRange(QDate(1900,1,1),QDate(9999,12,31))
        self.date.setDate(day)
        self.temp=QLineEdit(prev.temp if prev else '')
        self.hum=QLineEdit(prev.humidity if prev else '')
        for v in [self.temp,self.hum]:
            v.setPlaceholderText('选填')
            v.setMaxLength(8)
        if p:
            required=required_environment(p)
            if '温度' in required: self.temp.setPlaceholderText('计算必填')
            if '湿度' in required: self.hum.setPlaceholderText('计算必填')
        row=bar(12)
        for name,widget,width in [('实验日期',self.date,4),('温度 / ℃',self.temp,3),('相对湿度 / %',self.hum,3)]:
            col=stack(gap=7)
            widget.setAccessibleName(name)
            col.addWidget(label(name,'small'))
            col.addWidget(widget)
            row.addLayout(col,width)
        lay.addLayout(row)
        self.approve=QCheckBox('')
        if self.mixed:
            self.approve.setText(f'录音跨 {len(dates)} 个日期，确认合并到所选实验日期')
            lay.addWidget(self.approve)
        self.params={}
        if p and p.parameters:
            panel=QScrollArea()
            panel.setFrameShape(QScrollArea.NoFrame)
            panel.setWidgetResizable(True)
            body=QWidget()
            body.setObjectName('main')
            fields=stack(body,(0,3,10,3),7)
            saved=dict(prev.parameters) if prev else {}
            for f in p.parameters:
                row=bar(10)
                caption=label(f.label,'small')
                caption.setFixedWidth(157)
                caption.setToolTip(f.label)
                row.addWidget(caption)
                v=QLineEdit(saved.get(f.name,''))
                v.setPlaceholderText('填写文本' if f.text else '填写数值')
                v.setAccessibleName(f.name)
                v.setMaxLength(60)
                self.params[f.name]=v
                row.addWidget(v,1)
                fields.addLayout(row)
            panel.setWidget(body)
            panel.setFixedHeight(min(128,43*len(self.params)+8))
            lay.addWidget(panel)
        lay.addWidget(rule())
        self.message=label('','sub')
        self.message.setWordWrap(True)
        self.message.setToolTip(str(parent.out))
        lay.addWidget(self.message)
        self.date.dateChanged.connect(self.description)
        self.description()
        actions=bar()
        actions.addStretch()
        self.cancel=button('取消',self.reject)
        self.cancel.setAutoDefault(False)
        actions.addWidget(self.cancel)
        self.submit=button('确认生成',self.confirm,'arrow','primary')
        self.submit.setDefault(True)
        actions.addWidget(self.submit)
        lay.addLayout(actions)
        self.temp.setFocus()
        self.adjustSize()

    def showEvent(self,event):
        super().showEvent(event)
        center_dialog(self)
        QTimer.singleShot(0,self,self.recenter)

    def recenter(self):
        if self.isVisible():
            center_dialog(self)

    def description(self,*args):
        parent=self.parentWidget()
        meta=Metadata(self.date.date().toPython(),profile=parent.profile)
        self.message.setText(report_stem(meta)+'  ·  .pdf + .tex')
        self.message.setStyleSheet('')

    def confirm(self):
        w=self.parentWidget()
        meta=Metadata(self.date.date().toPython(),self.group.text().strip(),self.people.text().strip(),
                      self.temp.text().strip(),self.hum.text().strip(), w.start,w.ch,w.template,
                      w.profile,tuple((k,v.text().strip()) for k,v in self.params.items()),self.title.text().strip())
        try:
            if not meta.title:
                raise ValueError('请填写报告标题')
            if self.mixed and not self.approve.isChecked():
                raise ValueError('请确认跨日期合并，或取消并分批导入')
            meta.validate()
        except ValueError as exc:
            self.message.setText(str(exc))
            self.message.setStyleSheet('color:#91420b;')
            return
        self.meta=meta
        self.accept()


class ProfileEditor(QDialog):
    """Define a filename schema, analysis mode and reusable numeric functions."""
    def __init__(self,parent,profile=None):
        super().__init__(parent)
        self.setWindowTitle('ToneTrace  ·  实验方案')
        self.resize(790,min(686,parent.screen().availableGeometry().height()-55))
        self.setMinimumSize(708,540)
        self.original=profile.name if profile and profile.name not in PRESETS else None
        self.value=None
        self.paths=parent.paths
        self.index=max(0,parent.grid.currentRow()) if self.paths else 0
        lay=stack(self,(23,18,23,18),11)
        head=bar()
        head.addWidget(label('编辑实验方案' if profile else '新建实验方案','title'))
        head.addStretch()
        head.addWidget(button('导入方案',self.load,'folder','soft'))
        head.addWidget(button('导出方案',self.export,'ext','soft'))
        lay.addLayout(head)
        row=bar(11)
        row.addWidget(label('方案名称','small'))
        self.name=QLineEdit()
        self.name.setMaxLength(28)
        self.name.setPlaceholderText('如：驻波管、材料吸声、频率响应')
        row.addWidget(self.name,1)
        row.addWidget(label('从示例开始','sub'))
        self.samples=QComboBox()
        self.samples.addItems(['选择示例',*PRESETS])
        self.samples.activated.connect(self.example)
        row.addWidget(self.samples)
        lay.addLayout(row)
        self.tabs=QTabWidget()
        lay.addWidget(self.tabs,1)
        self.fields_tab()
        self.mode_tab()
        self.formulas_tab()
        self.status=label('','sub')
        self.status.setWordWrap(True)
        lay.addWidget(self.status)
        bottom=bar()
        bottom.addWidget(button('检查方案',self.check,'check','soft'))
        bottom.addStretch()
        bottom.addWidget(button('取消',self.reject))
        self.save_btn=button('保存并使用',self.save,style='primary')
        bottom.addWidget(self.save_btn)
        lay.addLayout(bottom)
        for b in self.findChildren(QPushButton):
            b.setAutoDefault(False)
        self.populate(profile or Profile('新声学实验'))
        self.name.setFocus()
        self.name.selectAll()

    def page(self,title):
        page=QWidget()
        self.tabs.addTab(page,title)
        return stack(page,(1,13,1,1),9)

    def fields_tab(self):
        lay=self.page('字段与文件名')
        row=bar()
        row.addWidget(label('每个 {} 对应一个文件名字段。公共字段在生成报告时填一次。','sub'))
        row.addStretch()
        row.addWidget(button('添加字段',lambda:self.add_field(), 'plus','soft'))
        row.addWidget(button('移除',lambda:self.remove(self.fields),'trash','soft'))
        lay.addLayout(row)
        self.fields=self.make_table(['字段名','单位（选填）','来源与类型'])
        self.fields.setColumnWidth(0,265)
        self.fields.setColumnWidth(1,180)
        lay.addWidget(self.fields,1)
        row=bar()
        row.addWidget(label('文件名模板','section'))
        row.addStretch()
        row.addWidget(button('按字段填入',self.fill_template,'braces','soft'))
        lay.addLayout(row)
        self.template=QLineEdit()
        self.template.setObjectName('template')
        self.template.setPlaceholderText('如：{}_{}cm_{}Hz　或　{样品}_{距离}cm_{频率}Hz')
        self.template.textChanged.connect(self.preview)
        lay.addWidget(self.template)
        lay.addWidget(label('用 _ 分段、* 跳过文字。没有文件名字段时填 *，匹配任意 WAV。','sub'))
        row=bar()
        row.addWidget(label('试读','small'))
        self.sample=QLineEdit()
        self.sample.setPlaceholderText('输入一个 WAV 文件名，预览字段')
        self.sample.textChanged.connect(self.preview)
        row.addWidget(self.sample,1)
        for text,step in [('上一条',-1),('下一条',1)]:
            b=button(text,lambda delta=step:self.step(delta),style='soft')
            b.setVisible(len(self.paths)>1)
            row.addWidget(b)
        lay.addLayout(row)
        self.preview_label=label('','sub')
        self.preview_label.setWordWrap(True)
        self.preview_label.setMaximumHeight(45)
        lay.addWidget(self.preview_label)

    def mode_tab(self):
        lay=self.page('分析参数')
        lay.addWidget(label('主频选择','section'))
        self.mode=QComboBox()
        self.mode.addItems(['频段内最强峰','指定目标频率'])
        lay.addWidget(self.mode)
        self.band_widget=QWidget()
        band=stack(self.band_widget,0,10,True)
        self.low,self.high=QDoubleSpinBox(),QDoubleSpinBox()
        for title,widget in [('下限 / Hz',self.low),('上限 / Hz',self.high)]:
            widget.setRange(0,192000)
            widget.setDecimals(3)
            band.addWidget(label(title,'small'))
            band.addWidget(widget,1)
        self.high.setSpecialValueText('奈奎斯特频率')
        lay.addWidget(self.band_widget)
        self.target=QLineEdit()
        self.target.setPlaceholderText('输入数值字段名（如 频率）或固定频率（如 500），单位 Hz')
        lay.addWidget(self.target)
        self.search_hint=label('','sub')
        lay.addWidget(self.search_hint)
        self.mode.currentIndexChanged.connect(self.search_changed)
        lay.addSpacing(8)
        lay.addWidget(rule())
        lay.addWidget(label('分析区间与声道','section'))
        row=bar(10)
        self.start,self.duration=QDoubleSpinBox(),QDoubleSpinBox()
        self.channel=QSpinBox()
        self.channel.setRange(1,32)
        for widget in (self.start,self.duration):
            widget.setRange(0,3600)
            widget.setDecimals(3)
        self.duration.setSpecialValueText('至末尾')
        for text,widget in [('截取起点 / s',self.start),('截取时长 / s',self.duration),('读取声道',self.channel)]:
            col=stack(gap=7)
            col.addWidget(label(text,'small'))
            col.addWidget(widget)
            row.addLayout(col,1)
        lay.addLayout(row)
        note=label('时长填 0 时读取到录音末尾。选中声道的整段数据用于时域计算；频谱对该段去均值、加 Hann 窗后做 FFT。','sub')
        note.setWordWrap(True)
        lay.addWidget(note)
        lay.addStretch()

    def search_changed(self,*_):
        by_target=bool(self.mode.currentIndex())
        self.band_widget.setVisible(not by_target)
        self.target.setVisible(by_target)
        self.search_hint.setText('提取目标附近的清晰谱峰，不用更强的谐波代替。' if by_target else '查找所选频段内最大的非直流 FFT 频点，上限填 0 时使用采样率的一半。')

    def formulas_tab(self):
        lay=self.page('计算函数与结果列')
        row=bar()
        row.addWidget(label('函数可被后续行调用，结果列会写入表格、PDF 和 TeX。','sub'))
        row.addStretch()
        row.addWidget(button('添加函数',lambda:self.add_calc(Calculation('增益(x, y)','','db(x / y)')),'plus','soft'))
        row.addWidget(button('添加结果列',lambda:self.add_calc(),'plus','soft'))
        row.addWidget(button('移除',lambda:self.remove(self.calcs),'trash','soft'))
        lay.addLayout(row)
        self.calcs=self.make_table(['列名或函数签名','单位','表达式（无需等号）'])
        self.calcs.setColumnWidth(0,161)
        self.calcs.setColumnWidth(1,91)
        lay.addWidget(self.calcs,1)
        tips=QTextBrowser()
        tips.setMaximumHeight(160)
        tips.setHtml('''<p><b>示例</b>　先定义 <b>差值(x, y)</b>，表达式为 x - y，再添加结果列 <b>频偏</b>，表达式为 差值(主频, 频率)。其中“频率”是自定义数值字段。</p>
        <p><b>逐条变量</b>　主频（Hz）、幅值（dBFS）、线性幅值、有效值、峰值、时长、点数、采样率、频率分辨率、温度、湿度，及自定义数值字段和前面的结果列。</p>
        <p><b>函数</b>　频点幅值(500)、峰频(200, 800)、峰电平(200, 800)、区间有效值(0, 1)、区间峰值(0, 1)、db(x)、linear(x)、abs、sqrt、ln、log10、exp、sin、cos、min、max、round(x, n)。幂运算用 ^，常量有 pi、e。</p>''')
        lay.addWidget(tips)

    def make_table(self,names):
        w=table(names)
        w.setMinimumHeight(95)
        w.setEditTriggers(QAbstractItemView.DoubleClicked|QAbstractItemView.EditKeyPressed|QAbstractItemView.AnyKeyPressed|QAbstractItemView.SelectedClicked)
        w.horizontalHeader().setStretchLastSection(True)
        w.setSelectionBehavior(QAbstractItemView.SelectItems)
        w.itemChanged.connect(self.preview)
        return w

    def fill_template(self):
        self.template.setText('_'.join('{'+f.name+'}' for f in self.read_fields() if not f.shared) or '*')

    def step(self,delta):
        if self.paths:
            self.index=(self.index+delta)%len(self.paths)
            self.sample.setText(self.paths[self.index].name)
            self.sample.setToolTip(str(self.paths[self.index]))

    def add_field(self,f=None):
        i=self.fields.rowCount()
        f=f or Field('字段'+str(i+1))
        self.fields.insertRow(i)
        for j,v in enumerate((f.name,f.unit)):
            self.fields.setItem(i,j,QTableWidgetItem(v))
        kind=QComboBox()
        kind.addItems(KINDS)
        kind.setCurrentText(f.kind)
        self.fields.setCellWidget(i,2,kind)
        kind.currentIndexChanged.connect(self.preview)
        self.fields.setCurrentCell(i,0)
        self.preview()

    def add_calc(self,c=None):
        i=self.calcs.rowCount()
        c=c or Calculation('结果'+str(i+1),'','')
        self.calcs.insertRow(i)
        for j,v in enumerate((c.name,c.unit,c.expression)):
            self.calcs.setItem(i,j,QTableWidgetItem(v))
        self.calcs.setCurrentCell(i,0)

    def remove(self,w):
        indices={x.row() for x in w.selectedIndexes()}
        if not indices and w.currentRow()>=0:
            indices.add(w.currentRow())
        for i in sorted(indices,reverse=True):
            w.removeRow(i)
        self.preview()

    def example(self,index):
        if index>0:
            self.populate(list(PRESETS.values())[index-1])
            self.samples.setCurrentIndex(0)

    def populate(self,p):
        self.loading=True
        self.fields.setRowCount(0)
        self.calcs.setRowCount(0)
        self.name.setText(p.name+' 副本' if p.name in PRESETS else p.name)
        self.template.setText(p.template)
        for f in p.fields:
            self.add_field(f)
        for c in p.formulas:
            self.add_calc(c)
        self.mode.setCurrentIndex(1 if p.target else 0)
        self.search_changed()
        self.target.setText(p.target)
        self.low.setValue(p.low)
        self.high.setValue(p.high)
        self.start.setValue(p.start)
        self.duration.setValue(p.duration)
        self.channel.setValue(p.channel)
        if self.paths:
            self.step(0)
        else:
            self.sample.setText('样品A_25cm_500Hz.wav' if p.file_fields else '录音_01.wav')
        self.loading=False
        self.fields.clearSelection()
        self.calcs.clearSelection()
        self.preview()
        self.status.setText('双击单元格可修改。更改方案名可另存为新方案。')

    def read_fields(self):
        output=[]
        for i in range(self.fields.rowCount()):
            widget=self.fields.cellWidget(i,2)
            if widget:
                output.append(Field(self.fields.item(i,0).text().strip(),self.fields.item(i,1).text().strip(),widget.currentText()))
        return tuple(output)

    def preview(self,*_):
        if getattr(self,'loading',True):
            return
        try:
            p=Profile('预览',self.template.text().strip(),self.read_fields()).validate()
            sample=self.sample.text().strip().strip('"')
            if not sample.lower().endswith('.wav'):
                sample+='.wav'
            fields=p.parse(Path(sample))
            text='　 '.join(f'{f.name}：{show_value(fields[f.name])} {f.unit}' for f in p.file_fields) or '匹配成功，无需从文件名提取字段。'
        except ValueError as exc:
            text=str(exc)
        self.preview_label.setToolTip(text)
        self.preview_label.setText(text[:105]+('…' if len(text)>105 else ''))

    def read(self):
        calcs=tuple(Calculation(*(self.calcs.item(i,j).text().strip() for j in range(3)))
                    for i in range(self.calcs.rowCount()))
        target=self.target.text().strip() if self.mode.currentIndex() else ''
        if self.mode.currentIndex() and not target:
            raise ValueError('请指定目标频率，或选择频段内最强峰')
        p = Profile(self.name.text().strip(),self.template.text().strip(),self.read_fields(),calcs,target,
                    0 if target else self.low.value(),0 if target else self.high.value(),self.start.value(),
                    self.duration.value(),self.channel.value())
        return Profile.from_dict(asdict(p))

    def error(self,exc):
        self.status.setStyleSheet('color:#91420b;')
        self.status.setText(str(exc))

    def check(self):
        try:
            p=self.read()
        except ValueError as exc:
            self.error(exc)
            return None
        count=0
        for path in self.paths:
            try:
                p.parse(path)
                count+=1
            except ValueError:
                pass
        self.status.setStyleSheet('')
        self.status.setText(f'方案有效。{len(p.fields)} 个字段，{len(p.outputs)} 个计算列。'+
                            (f'当前录音匹配 {count} / {len(self.paths)}。' if self.paths else ''))
        return p

    def save(self):
        p=self.check()
        if not p:
            return
        if p.name in PRESETS or (p.name in self.parentWidget().profiles and p.name!=self.original):
            self.error('同名方案已存在，请修改名称后另存。')
            return
        self.value=p
        self.accept()

    def load(self):
        path,_=QFileDialog.getOpenFileName(self,'导入实验方案','','ToneTrace 方案 (*.json)')
        if path:
            try:
                self.populate(Profile.load(Path(path)))
            except (OSError, ValueError, RecursionError) as exc:
                self.error(exc)

    def export(self):
        p=self.check()
        if not p:
            return
        dest,_=QFileDialog.getSaveFileName(self,'导出实验方案','ToneTrace.json','ToneTrace 方案 (*.json)')
        if dest:
            if Path(dest).suffix.lower() != '.json':
                self.error('请使用 .json 扩展名保存方案。')
                return
            try:
                Path(dest).write_text(p.to_json(),encoding='utf8')
                self.status.setText('已导出方案：'+Path(dest).name)
            except OSError as exc:
                self.error(exc)
