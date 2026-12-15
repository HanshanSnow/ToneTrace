"""Small, non-executable filename language shared by preview, batch and CLI."""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from fnmatch import fnmatchcase
from functools import lru_cache
from pathlib import Path

FIELDS = ('测量位置', '音响距离门位置', '门缝开合角', '声源频率', '木棍伸出长')
DEFAULT_TEMPLATE = '_'.join(['{}'] * len(FIELDS))
NAMED_TEMPLATE = '_'.join('{' + field + '}' for field in FIELDS)
EXAMPLE = 'D150cm_87cm_1.60deg_500Hz_l10cm.wav'
MAX_TEMPLATE = 512
PREFIXES = (('', 'd'), ('', 's'), ('',), ('',), ('', 'l'))
CM = ('', 'cm', '厘米')
SUFFIXES = (CM, CM, ('', 'deg', '°', '度'), ('', 'hz', '赫兹'), CM)
NUMBER = re.compile(r'(?:\d{1,8}(?:\.\d{1,6})?|\.\d{1,6})')


def _norm(text: str) -> str:
    return re.sub(r'\s+', '', unicodedata.normalize('NFKC', text)).lower()


def _matches(text: str, pattern: str) -> bool:
    # Only '*' is special, even when the filename contains literal brackets.
    return fnmatchcase(text, pattern.replace('[', '[[]').replace('?', '[?]'))


@dataclass(frozen=True)
class Segment:
    index: int | None
    left: str
    right: str = ''

    def extract(self, text: str) -> float | None:
        i = self.index
        if i is None:
            if not _matches(text, self.left):
                raise ValueError(f'应匹配“{self.left}”')
            return None
        value = None
        # Never let a wildcard split a number, e.g. *{} must not turn 1.60 into 60.
        for match in re.finditer(r'[\d.]+', text):
            if not NUMBER.fullmatch(match[0]):
                continue
            prefix, suffix = text[:match.start()], text[match.end():]
            if prefix.endswith(('-', '−')) and not self.left.endswith(('-', '−')):
                continue
            if not (_matches(prefix, self.left) if self.left else prefix in PREFIXES[i]):
                continue
            if not (_matches(suffix, self.right) if self.right else suffix in SUFFIXES[i]):
                continue
            if value is not None:
                raise ValueError(FIELDS[i] + '有多个候选数值，请写明前缀或后缀')
            value = float(match[0])
        if value is None:
            raise ValueError('无法识别' + FIELDS[i] + '，请核对数字、前缀和单位')
        return value


@lru_cache(maxsize=64)
def compile_template(template: str) -> tuple[Segment, ...]:
    if not template.strip() or len(template) > MAX_TEMPLATE:
        raise ValueError(f'规则不能为空，且最多 {MAX_TEMPLATE} 个字符')
    parts = _norm(template).removesuffix('.wav').split('_')
    if parts[-1] == '...':
        count = sum(p.count('{}') for p in parts[:-1])
        if not 0 < count < len(FIELDS):
            raise ValueError('末尾的 ... 只能用来补齐剩余的 {}')
        parts[-1:] = ['{}'] * (len(FIELDS)-count)
    segments, used = [], set()
    named = None
    for pos, part in enumerate(parts, 1):
        if not part:
            raise ValueError(f'第 {pos} 段为空，跳过一段请写 *')
        if '{' not in part and '}' not in part:
            segments.append(Segment(None, part))
            continue
        token = re.fullmatch(r'([^{}]*)\{([^{}]*)\}([^{}]*)', part)
        if not token:
            raise ValueError(f'第 {pos} 段需要一对花括号，各字段之间请用 _ 分隔')
        left, name, right = token.groups()
        if named is not None and named != bool(name):
            raise ValueError('请统一使用空的 {} 或带名称的占位符')
        named = bool(name)
        if name and name not in FIELDS:
            raise ValueError(f'未知字段“{name}”，请参考“按字段名”示例')
        index = FIELDS.index(name) if name else len(used)
        if index >= len(FIELDS):
            raise ValueError('只需五个 {}，忽略多余片段请写 *')
        if index in used:
            raise ValueError(f'字段“{name}”重复')
        used.add(index)
        segments.append(Segment(index, left, right))
    if len(used) != len(FIELDS):
        raise ValueError('还缺少：' + '、'.join(f for i, f in enumerate(FIELDS) if i not in used))
    return tuple(segments)


def extract_values(path: Path, template: str) -> tuple[float, ...]:
    if path.suffix.lower() != '.wav':
        raise ValueError('请选择 .wav 录音')
    rules = compile_template(template)
    parts = _norm(path.stem).split('_')
    if len(parts) != len(rules):
        raise ValueError(f'文件名有 {len(parts)} 段，规则要求 {len(rules)} 段。请在“文件名规则”中调整。')
    result = [0.] * len(FIELDS)
    for pos, (part, rule) in enumerate(zip(parts, rules, strict=True), 1):
        try:
            value = rule.extract(part)
        except ValueError as exc:
            raise ValueError(f'第 {pos} 段“{part}”：{exc}') from None
        if rule.index is not None:
            result[rule.index] = value
    return tuple(result)
