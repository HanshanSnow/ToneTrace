"""ToneTrace experiment definitions. JSON is data, never Python source."""
from __future__ import annotations

import json
import math
import re
import unicodedata
from dataclasses import asdict, dataclass
from fnmatch import fnmatchcase
from functools import lru_cache
from pathlib import Path

from formulas import compile_formulas

APP = 'ToneTrace'
VERSION = '2.0'
DEFAULT_OUTPUT = Path.home() / 'ToneTrace' / '实验报告'
DOOR = '门缝隔音'
KINDS = ('数值', '文本', '公共数值', '公共文本')
NUMBER = re.compile(r'[+-]?(?:[0-9]+(?:\.[0-9]+)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?')


def printable(text):
    # Full-width spaces are routinely entered with Chinese input methods.
    return isinstance(text,str) and text.replace('　',' ').isprintable()


def numeric(text, name):
    if len(text) > 40 or not NUMBER.fullmatch(text) or not math.isfinite(float(text)):
        raise ValueError(f'“{name}”应为有限数值')
    return float(text)


def show_value(v):
    if isinstance(v,str):
        return v
    return f'{v:.10g}'


@dataclass(frozen=True)
class Field:
    name: str
    unit: str = ''
    kind: str = '数值'

    @property
    def shared(self):
        return self.kind.startswith('公共')

    @property
    def text(self):
        return self.kind.endswith('文本')

    @property
    def label(self):
        return self.name + (' / '+self.unit if self.unit else '')


@dataclass(frozen=True)
class Calculation:
    name: str
    unit: str
    expression: str

    @property
    def function(self):
        return '(' in self.name

    @property
    def label(self):
        return self.name + (' / '+self.unit if self.unit else '')


@dataclass(frozen=True)
class Profile:
    name: str
    template: str = '*'
    fields: tuple[Field,...] = ()
    formulas: tuple[Calculation,...] = ()
    target: str = ''    # numeric field name, literal in Hz, or empty for a band peak
    low: float = 0
    high: float = 0    # 0 = Nyquist
    start: float = 0
    duration: float = 0  # 0 = end of recording
    channel: int = 1

    @property
    def file_fields(self):
        return tuple(f for f in self.fields if not f.shared)

    @property
    def parameters(self):
        return tuple(f for f in self.fields if f.shared)

    @property
    def outputs(self):
        return tuple(c for c in self.formulas if not c.function)

    @property
    def columns(self):
        return [f.label for f in self.file_fields] + ['主频 / Hz','幅值 / dBFS'] + [c.label for c in self.outputs]

    @property
    def search_text(self):
        if self.target:
            return '目标频率：'+self.target+(' Hz' if NUMBER.fullmatch(self.target) else '')
        return f'最强峰：{self.low:g} Hz 至 '+(f'{self.high:g} Hz' if self.high else '奈奎斯特频率')

    def parse(self, path):
        return parse_custom(path, self.template, self.file_fields)

    def shared_values(self, params):
        values = {}
        for f in self.parameters:
            text = str(params.get(f.name, '')).strip()
            if not text or len(text)>60:
                raise ValueError(f'请填写“{f.name}”（最多 60 字）')
            values[f.name] = text if f.text else numeric(text, f.name)
        return values

    def tone(self, values):
        if not self.target:
            return None
        hz = values[self.target] if self.target in values else numeric(self.target,'目标频率')
        if hz <= 0:
            raise ValueError('目标频率应为正数，单位为 Hz')
        return hz

    @lru_cache(maxsize=64)
    def validate(self):
        if not printable(self.name) or self.name.strip()!=self.name or not self.name.strip() or self.name == DOOR or len(self.name)>28 or any(c in self.name for c in '\r\n\x00'):
            raise ValueError('请填写 1–28 字的方案名，不能使用内置门缝方案名')
        if len(self.fields)>20 or len(self.formulas)>24:
            raise ValueError('每个方案最多 20 个字段、24 项函数与计算列')
        if not all(math.isfinite(x) for x in (self.low,self.high,self.start,self.duration)):
            raise ValueError('分析参数必须是有限数值')
        if not 0<=self.low<=192000 or not 0<=self.high<=192000 or (self.high and self.high<=self.low):
            raise ValueError('请检查频段下限和上限，上限填 0 表示不指定')
        if not 0<=self.start<=3600 or not 0<=self.duration<=3600 or not 1<=self.channel<=32:
            raise ValueError('请检查截取起点、长度和声道')
        for f in self.fields:
            if f.kind not in KINDS or not f.name.isidentifier() or f.name.startswith('_') or len(f.name)>20:
                raise ValueError(f'字段“{f.name}”须用中文、字母或数字，不能以数字、下划线开头')
        if any(not printable(c.unit) or len(c.unit)>14 for c in (*self.fields,*self.formulas)):
            raise ValueError('单位最多 14 个字符')
        if self.target and self.target not in {f.name for f in self.fields if not f.text}:
            if not NUMBER.fullmatch(self.target) or not 0 < numeric(self.target,'目标频率') <= 192000:
                raise ValueError('目标频率请填数值字段名或固定 Hz 数值')
        compile_custom(self.template, self.file_fields)
        compile_formulas(self.fields, self.formulas)
        return self

    def to_json(self):
        return json.dumps(asdict(self),ensure_ascii=False,indent=2,allow_nan=False)

    @classmethod
    def from_dict(cls, data):
        try:
            d = dict(data)
            if len(str(d))>50000:
                raise ValueError('方案过大')
            d['fields'] = tuple(Field(**x) for x in d.get('fields',[]))
            d['formulas'] = tuple(Calculation(**x) for x in d.get('formulas',[]))
            result = cls(**d)
            strings = [result.name,result.template,result.target,*[s for x in (*result.fields,*result.formulas) for s in asdict(x).values()]]
            if not all(printable(x) for x in strings):
                raise ValueError('方案文本含非法字符')
            if type(result.channel) is not int or not all(type(x) in (int,float) for x in [result.low,result.high,result.start,result.duration]):
                raise ValueError('方案中的时间、频率和声道应为数值')
            return result.validate()
        except (TypeError, KeyError, AttributeError, OverflowError) as exc:
            raise ValueError('方案格式错误，请选择 ToneTrace 导出的 JSON 文件') from exc

    @classmethod
    def load(cls,path):
        if path.stat().st_size>150000:
            raise ValueError('方案文件过大')
        return cls.from_dict(json.loads(path.read_text('utf-8-sig')))


def glob(text, pattern):
    return fnmatchcase(text.casefold(),pattern.casefold().replace('[','[[]').replace('?','[?]'))


@lru_cache(maxsize=96)
def compile_custom(template, fields):
    rule = unicodedata.normalize('NFKC',template.strip())
    if rule.lower().endswith('.wav'):
        rule = rule[:-4]
    if not rule or len(rule)>512:
        raise ValueError('请填入文件名模板，无文件名字段时用 * 匹配所有 WAV')
    if not fields and rule=='*':
        return ()
    # A field identifier may itself contain underscores.
    parts = re.split(r'_(?![^{}]*\})',rule)
    if parts[-1]=='...':
        remaining = len(fields)-sum(x.count('{}') for x in parts[:-1])
        if remaining<=0:
            raise ValueError('末尾的 ... 只能补齐剩余空占位符')
        parts[-1:]=['{}']*remaining
    names = {f.name:f for f in fields}
    used, rules = set(), []
    named = None
    for i,part in enumerate(parts,1):
        if not part:
            raise ValueError(f'模板第 {i} 段为空，跳过一段请用 *')
        if '{' not in part and '}' not in part:
            rules.append((None,part,''))
            continue
        m = re.fullmatch(r'([^{}]*)\{([^{}]*)\}([^{}]*)',part)
        if not m:
            raise ValueError(f'第 {i} 段只能放一对花括号')
        left,key,right=m.groups()
        if named is not None and named != bool(key):
            raise ValueError('请统一用 {} 或 {字段名}，不要混用')
        named=bool(key)
        if not key and len(used)<len(fields):
            key=fields[len(used)].name
        if key not in names or key in used:
            raise ValueError(f'第 {i} 段“{key}”不是可用的文件名字段，或已重复')
        f=names[key]
        if f.text and '*' in left+right:
            raise ValueError(f'文本字段“{key}”请使用固定前后缀或单独的占位符')
        rules.append((f,left,right))
        used.add(key)
    if len(used)!=len(names):
        raise ValueError('模板缺少：'+'、'.join(f.name for f in fields if f.name not in used))
    return tuple(rules)


def parse_custom(path, template, fields):
    if path.suffix.lower()!='.wav':
        raise ValueError('请选择 WAV 录音')
    rules=compile_custom(template,fields)
    if not rules:
        return {}
    parts=unicodedata.normalize('NFKC',path.stem).split('_')
    if len(parts)!=len(rules):
        raise ValueError(f'文件名有 {len(parts)} 段，模板要求 {len(rules)} 段')
    values={}
    for i,(part,(f,left,right)) in enumerate(zip(parts,rules,strict=True),1):
        if not f:
            if not glob(part,left):
                raise ValueError(f'第 {i} 段应匹配“{left}”')
            continue
        if f.text:
            if not (part.casefold().startswith(left.casefold()) and part.casefold().endswith(right.casefold())):
                raise ValueError(f'第 {i} 段“{f.name}”的前后缀不匹配')
            value = part[len(left):len(part)-len(right)].strip()
            if not value:
                raise ValueError(f'第 {i} 段“{f.name}”为空')
        else:
            hits=[]
            for m in NUMBER.finditer(part):
                a,b=part[:m.start()].strip(),part[m.end():].strip()
                # A literal hyphen in the rule is a separator, not a minus sign.
                token=m[0]
                if left.endswith('-') and token.startswith('-'):
                    a+='-'; token=token[1:]
                if (glob(a,left) and (glob(b,right) or (not right and b.casefold()==f.unit.casefold()))):
                    hits.append(token)
            if len(hits)!=1:
                reason='多个候选数字，请写明前后缀' if hits else '数值或单位不匹配'
                raise ValueError(f'第 {i} 段“{f.name}”：{reason}')
            value=numeric(hits[0],f.name)
        values[f.name]=value
    return {f.name:values[f.name] for f in fields}


GENERAL = Profile('通用频谱', formulas=(Calculation('有效电平','dBFS','db(有效值)'),
                 Calculation('峰均比','dB','db(峰值 / 有效值)')))
RESPONSE = Profile('频率响应', '{}_{}cm_{}Hz',
    (Field('样品','','文本'),Field('距离','cm'),Field('频率','Hz')),
    (Calculation('偏差(x, y)','','100 * (x - y) / y'),Calculation('频偏','%','偏差(主频, 频率)'),
     Calculation('波长','m','343 / 主频')), target='频率')
DECAY = Profile('分段电平差','*',(Field('分界时间','s','公共数值'),),
    (Calculation('电平差(a, b)','','db(a / b)'),
     Calculation('前段有效值','','区间有效值(0, 分界时间)'),
     Calculation('后段有效值','','区间有效值(分界时间, 时长)'),
     Calculation('前后差','dB','电平差(前段有效值, 后段有效值)')))
PRESETS = {p.name:p for p in (GENERAL, RESPONSE, DECAY)}
