"""Local, read-only WAV analysis for ToneTrace experiments."""
from __future__ import annotations

import math
import os
import re
from dataclasses import dataclass, field
from datetime import date, datetime, timezone, timedelta
from pathlib import Path
from typing import Callable, Iterable

import numpy as np
import soundfile as sf

from filenames import DEFAULT_TEMPLATE, compile_template, extract_values
from experiments import Profile, show_value
from formulas import calculate, required_environment

LIMIT = 262_144
DURATION = 10
BACKGROUND_ID = 'B01'
NOISE_NAMES = {'底噪声', '底噪', '本底噪声', '背景噪声', 'noise', 'background', 'background_noise'}


def fmt(x: float) -> str:
    return f'{x:.6f}'.rstrip('0').rstrip('.')


def today() -> date:
    return datetime.now(timezone(timedelta(hours=8))).date()


@dataclass(frozen=True, order=True)
class Condition:
    receiver: float
    speaker: float
    length: float
    angle: float
    tone: float


def parse(path: Path, template: str = DEFAULT_TEMPLATE) -> Condition:
    receiver, speaker, angle, tone, length = extract_values(path, template)
    if length == 0:
        angle = 0.0
    if tone <= 0 or angle > 180:
        raise ValueError('频率须为正数，开角须在 0° 至 180° 之间')
    return Condition(receiver, speaker, length, angle, tone)


def session_date(path: Path) -> date | None:
    for part in reversed(path.parts[:-1]):
        match = re.fullmatch(r'Session_(\d{8})_\d{6}', part, re.I)
        if match:
            try:
                return datetime.strptime(match[1], '%Y%m%d').date()
            except ValueError:
                return None
    return None


@dataclass(frozen=True)
class Metadata:
    day: date = field(default_factory=today)
    group: str = '声学实验小组'
    people: str = '未填写'
    temp: str = ''
    humidity: str = ''
    start: float = 3.0
    channel: int = 1
    template: str = DEFAULT_TEMPLATE
    profile: Profile | None = None
    parameters: tuple[tuple[str,str], ...] = ()
    title: str = ''

    def validate(self):
        if self.profile:
            self.profile.validate()
            shared = self.profile.shared_values(dict(self.parameters))
            if self.profile.target in shared:
                self.profile.tone(shared)
            required=required_environment(self.profile)
            for name,value in [('温度',self.temp),('湿度',self.humidity)]:
                if name in required and not value:
                    raise ValueError(f'计算式使用了{name}，请填写对应数值')
        else:
            compile_template(self.template)
        if len(self.title)>36 or len(self.group)>26 or len(self.people)>32:
            raise ValueError('报告标题、课题组或人员过长')
        if not self.profile and (not self.group.strip() or not self.people.strip()):
            raise ValueError('请填写实验课题组和实验人员')
        if not 0 <= self.start <= 3600 or self.channel < 1 or self.channel > 32:
            raise ValueError('请检查截取起点与声道')
        for value, label, low, high in ((self.temp, '温度', -100, 100), (self.humidity, '相对湿度', 0, 100)):
            if value and (not re.fullmatch(r'-?\d{1,3}(?:\.\d{1,3})?',value) or not low <= float(value) <= high):
                raise ValueError(f'{label}应在 {low} 到 {high} 之间，请只输入数值')

    @property
    def date_text(self):
        return f'{self.day.year}年{self.day.month}月{self.day.day}日'


@dataclass(frozen=True)
class Peak:
    hz: float
    db: float


@dataclass
class Measurement:
    path: Path
    condition: Condition
    peak: Peak
    rate: int
    points: int
    channel_count: int
    note: str = ''


@dataclass
class CustomMeasurement:
    path: Path
    values: dict
    tone: float | None
    peak: Peak
    rate: int
    points: int
    channel_count: int
    results: dict
    note: str = ''

    def cells(self):
        return ([show_value(v) for v in self.values.values()]+
                [f'{self.peak.hz:.4f}',f'{self.peak.db:.4f}']+
                [show_value(v) for v in self.results.values()])


@dataclass
class Background:
    path: Path
    rate: int
    frames: int
    start_frame: int
    points: int
    rows: list[tuple[str, Peak, Peak]]


@dataclass(frozen=True)
class Model:
    speaker: float
    gap: float
    angle: float
    tone: float
    pressure: float
    spl: float


@dataclass
class Batch:
    rows: list[Measurement | CustomMeasurement] = field(default_factory=list)
    noise: Background | None = None
    model: list[Model] = field(default_factory=list)
    errors: list[tuple[Path, str]] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    def sourced(self):
        """Number only valid rows in final batch order, independently of PDF layout."""
        for i, row in enumerate(self.rows, 1):
            yield f'W{i:02d}', row


class Stopped(Exception):
    pass


def discover(paths: Iterable[Path], cancelled=lambda: False) -> list[Path]:
    """Directories contribute recordings only. Spreadsheets must be explicit."""
    found = {}
    def add(p):
        p = Path(p).resolve()
        found[p] = None
    def fail(err):
        raise err
    for item in paths:
        p = Path(item).expanduser()
        if not p.is_dir():
            add(p)
            continue
        for root, dirs, files in os.walk(p, onerror=fail):
            if cancelled():
                raise Stopped
            dirs[:] = sorted(n for n in dirs if n.lower() not in ('backup', '_backup', '备份', '__macosx')
                             and not n.startswith('.') and not os.path.isjunction(os.path.join(root, n)))
            for f in sorted(files):
                if f.lower().endswith('.wav') and not f.startswith('._'):
                    add(Path(root) / f)
    return list(found)


def is_noise(p: Path):
    return p.suffix.lower() == '.wav' and p.stem.lower() in NOISE_NAMES


def _read(path: Path, meta: Metadata, full: bool = False):
    with sf.SoundFile(str(path), mode='r') as file:
        if file.channels > 64:
            raise ValueError('请先将录音导出为单声道或常规多声道 WAV')
        if file.format not in ('WAV','WAVEX','RF64'):
            raise ValueError('文件不是有效的 WAV 录音')
        rate = file.samplerate
        if not 1000 <= rate <= 384000:
            raise ValueError(f'不支持的采样率 {rate} Hz')
        start = round(rate * meta.start)
        duration = meta.profile.duration if meta.profile else DURATION
        count = round(rate*duration) if duration else file.frames-start
        if count < 16 or file.frames < start + count:
            raise ValueError(f'录音仅 {file.frames/rate:.3f} s，须至少 {fmt(meta.start+duration)} s 且选段不少于 16 点')
        if meta.profile and count > 4_194_304:
            raise ValueError('选段超过 4,194,304 个采样点，请在方案中缩短截取时长')
        if meta.channel > file.channels:
            raise ValueError(f'录音只有 {file.channels} 个声道，请调整声道设置')
        if full and file.frames > 8_000_000:
            raise ValueError('底噪文件超过 800 万点，请使用一段较短的底噪录音')
        length = file.frames if full else count
        file.seek(0 if full else start)
        # Read the requested channel in chunks, never write a cropped WAV over the source.
        audio = np.empty(length, dtype=np.float64)
        for offset in range(0, length, 32768):
            size = min(32768, length - offset)
            chunk = file.read(size, dtype='float64', always_2d=True)
            if len(chunk) != size:
                raise ValueError('录音不完整，无法读出所需样本')
            audio[offset:offset+size] = chunk[:,meta.channel-1]
        if not np.isfinite(audio).all():
            raise ValueError('录音含有无效采样值')
        return audio, rate, file.channels


def _spectrum(x: np.ndarray, periodic=True):
    n = x.size
    # Periodic Hann for the measurement analyzer; symmetric for the original noise protocol.
    win = np.hanning(n + 1)[:-1] if periodic else np.hanning(n)
    amp = np.abs(np.fft.rfft((x - x.mean()) * win)) * (2.0 / win.sum())
    amp[0] *= 0.5
    if n % 2 == 0:
        amp[-1] *= 0.5
    return amp


def _db(amp: float) -> float:
    return 20 * math.log10(amp) if amp > 0 else -math.inf


def target_peak(amp: np.ndarray, rate: int, n: int, tone: float) -> Peak:
    """Local maxima only. Do not substitute the loudest harmonic or a boundary bin."""
    step = rate / n
    if not step <= tone < rate / 2 - step:
        raise ValueError(f'声源频率超出可分析范围（采样率 {rate} Hz）')
    radius = max(2.0, 3 * step)
    left = max(1, math.floor((tone-radius)/step))
    right = min(len(amp)-2, math.ceil((tone+radius)/step))
    bins = np.arange(left,right+1)
    bins = bins[(amp[bins] >= amp[bins-1]) & (amp[bins] > amp[bins+1])]
    # A noise-only band should not yield a credible tone by construction.
    span = max(24, math.ceil(18/step))
    mid = round(tone/step)
    context = amp[max(1,mid-span):mid+span+1]
    floor = max(float(np.median(context))*10**(12/20), float(np.max(amp))*1e-7, 1e-12)
    for k in bins[np.argsort(-amp[bins])]:
        a,b,c = amp[k-1:k+2]
        if b < floor:
            break
        denom = a + c - 2*b
        offset = 0.5*(a-c)/denom if denom else 0.0
        hz = (k + offset) * step
        if abs(hz-tone) <= radius:
            return Peak(float(hz), _db(b - 0.25*(a-c)*offset))
    raise ValueError(f'{fmt(tone)} Hz 附近未检出清晰谱峰，请检查声源、文件名或声道')


def measure(path: Path, meta: Metadata) -> Measurement:
    cond = parse(path, meta.template)
    audio, rate, channels = _read(path, meta)
    points = min(LIMIT, audio.size)
    start = (audio.size-points)//2
    x = audio[start:start+points]
    ampl = _spectrum(x)
    peak = target_peak(ampl, rate, points, cond.tone)
    flags = []
    if channels > 1:
        flags.append(f'使用第 {meta.channel} 声道')
    if np.max(np.abs(x)) >= 0.99996:
        flags.append('接近满量程')
    if abs(peak.hz-cond.tone) > max(0.5, 1.5*rate/points):
        flags.append('频偏较大')
    return Measurement(path,cond,peak,rate,points,channels,'；'.join(flags))


def band_peak(amplitude,rate,n,low,high):
    """Use the strongest non-DC bin in the requested inclusive band."""
    if not 0<=low<high<=rate/2:
        raise ValueError(f'频段须在 0 至 {rate/2:g} Hz 内且下限小于上限')
    step=rate/n
    first=max(1,math.ceil(low/step-1e-10))
    last=min(len(amplitude)-1,math.floor(high/step+1e-10))
    if first>last:
        raise ValueError('选定频段内没有非直流 FFT 频点')
    k=first+int(amplitude[first:last+1].argmax())
    b=float(amplitude[k])
    if b<=1e-12:
        raise ValueError('频段内没有有效信号')
    return Peak(k*step,_db(b))


def measure_custom(path,meta):
    from functools import lru_cache
    profile=meta.profile
    fields=profile.parse(path)
    params=profile.shared_values(dict(meta.parameters))
    inputs={**fields,**params}
    tone=profile.tone(inputs)
    x,rate,channels=_read(path,meta)
    n=len(x)
    amp=_spectrum(x)

    @lru_cache(maxsize=64)
    def band(lo,hi):
        return band_peak(amp,rate,n,lo,hi)

    def at(hz):
        k=round(hz*n/rate) if 0<hz<=rate/2 else 0
        if not 1<=k<len(amp):
            raise ValueError('频点超出范围或过于接近直流')
        return _db(float(amp[k]))

    @lru_cache(maxsize=64)
    def interval(a,b,peak_only):
        if not 0<=a<b<=n/rate+1e-10:
            raise ValueError('时间区间应位于所选录音段内，单位为秒')
        part=x[round(a*rate):round(b*rate)]
        if not part.size:
            raise ValueError('时间区间太短，无有效采样点')
        return float(np.max(np.abs(part)) if peak_only else np.sqrt(np.mean(part*part)))

    peak = (target_peak(amp,rate,n,tone) if tone is not None else
            band(profile.low,profile.high or rate/2))
    peak_time=float(np.max(np.abs(x)))
    variables={'主频':peak.hz,'幅值':peak.db,'线性幅值':10**(peak.db/20),
               '有效值':float(np.sqrt(np.mean(x*x))),'峰值':peak_time,'时长':n/rate,
               '频率分辨率':rate/n,'采样率':rate,'点数':n,**inputs}
    if meta.temp:
        variables['温度']=float(meta.temp)
    if meta.humidity:
        variables['湿度']=float(meta.humidity)
    results=calculate(profile,variables,{'频点幅值':at,'峰频':lambda a,b:band(a,b).hz,
                                        '峰电平':lambda a,b:band(a,b).db,
                                        '区间峰值':lambda a,b:interval(a,b,True),
                                        '区间有效值':lambda a,b:interval(a,b,False)})
    note='接近满量程' if peak_time>=0.99996 else ''
    return CustomMeasurement(path,fields,tone,peak,rate,n,channels,results,note)


def background(path: Path, meta: Metadata, tones: list[float]) -> Background:
    x, rate, _ = _read(path, meta, full=True)
    n = min(rate * DURATION, LIMIT)
    start = round(meta.start*rate) + (rate * DURATION - n)//2
    if not tones or max(tones) >= rate/2:
        raise ValueError('底噪采样率不足以覆盖所选声源频率')
    sets = []
    for segment in (x, x[start:start+n]):
        amp = _spectrum(segment, periodic=False)
        if np.max(amp[1:]) <= 1e-12:
            raise ValueError('底噪录音无有效交流分量')
        idx = [int(np.argmax(amp[1:]))+1]+[round(t*len(segment)/rate) for t in tones]
        sets.append([Peak(k*rate/len(segment),_db(amp[k])) for k in idx])
    labels = ['非直流最强峰'] + [fmt(t)+' Hz' for t in tones]
    return Background(path,rate,len(x),start,n,list(zip(labels,*sets)))


def read_model(path: Path) -> list[Model]:
    from zipfile import ZipFile
    import openpyxl
    with ZipFile(path) as z:
        if sum(item.file_size for item in z.infolist()) > 100_000_000:
            raise ValueError('模拟工作簿解压后超过 100 MB')
    book = openpyxl.load_workbook(path, data_only=True, read_only=True, keep_links=False)
    try:
        if 'All_Data' not in book.sheetnames:
            raise ValueError('模拟表缺少 All_Data 工作表')
        required = ['speaker_y_cm','gap_cm','door_angle_deg','frequency_hz','microphone_rms_pa','spl_db_re_20upa']
        sheet = book['All_Data']
        if hasattr(sheet, 'reset_dimensions'):
            sheet.reset_dimensions()
        it = sheet.iter_rows(values_only=True, max_col=128)
        names = [str(s).strip().lower() for s in next(it, ())]
        if not all(k in names for k in required):
            raise ValueError('All_Data 缺少列：' + '、'.join(k for k in required if k not in names))
        idx = [names.index(k) for k in required]
        rows, seen = [],set()
        for num, line in enumerate(it,2):
            if num > 10001:
                raise ValueError('模拟表行数超过 10,000')
            if not any(x is not None for x in line):
                continue
            try:
                vals = [float(line[j]) for j in idx]
                if not all(math.isfinite(v) for v in vals) or vals[3] <= 0 or vals[4] < 0:
                    raise ValueError
            except (ValueError, TypeError,IndexError):
                raise ValueError(f'All_Data 第 {num} 行有空值或无效数据') from None
            key = tuple(vals[:4])
            if key in seen:
                raise ValueError(f'All_Data 第 {num} 行工况重复')
            seen.add(key)
            rows.append(Model(*vals))
        if not rows:
            raise ValueError('All_Data 没有可用模拟数据')
        return rows
    finally:
        book.close()


def analyze(paths: list[Path], meta: Metadata, noise: Path | None = None, model: Path | None = None,
            progress: Callable = lambda *_: None, cancelled: Callable = lambda: False) -> Batch:
    meta.validate()
    if meta.profile and (noise or model):
        raise ValueError('独立底噪和门缝模型附件仅用于门缝隔音方案')
    result = Batch()
    unique = sorted(set(Path(p).resolve() for p in paths))
    total = len(unique) + bool(noise) + bool(model)
    for index,p in enumerate(unique,1):
        if cancelled():
            raise Stopped
        try:
            result.rows.append(measure_custom(p,meta) if meta.profile else measure(p,meta))
        except Exception as exc:
            result.errors.append((p,str(exc)))
        progress(index, total, p.name)
    if meta.profile:
        result.rows.sort(key=lambda r:(tuple(r.values.values()),str(r.path)))
        return result
    result.rows.sort(key=lambda r:(r.condition,str(r.path)))
    if not result.rows:
        return result
    tones = sorted({r.condition.tone for r in result.rows})
    counts = {}
    for row in result.rows:
        counts[row.condition] = counts.get(row.condition,0)+1
    if max(counts.values()) > 1:
        result.warnings.append('同一工况有多次录音，已按文件路径排序分表保留，不取平均。')
    if len({r.points for r in result.rows}) > 1:
        result.warnings.append('采样率不同，部分录音不足 262,144 点，使用截取段所有采样点。')
    for i,(attr,p,fn) in enumerate([('noise',noise,lambda p:background(p,meta,tones)),('model',model,read_model)]):
        if p is None:
            continue
        if cancelled():
            raise Stopped
        try:
            setattr(result,attr,fn(p))
        except Exception as exc:
            result.errors.append((p,str(exc)))
        progress(len(unique)+1+int(bool(noise) and i==1),total,p.name)
    return result
