"""Desktop entry point. Use python main.py --batch for unattended processing."""
import argparse
import sys
from datetime import date
from pathlib import Path
from analysis import Metadata, analyze, discover, is_noise, session_date, today
from report import export_pdf
from experiments import DEFAULT_OUTPUT, Profile, PRESETS, DOOR


def batch_main(argv):
    parser = argparse.ArgumentParser(description='ToneTrace · 批量分析声学实验 WAV，输出三线表 PDF 和可编辑 TeX')
    parser.add_argument('inputs', nargs='+', type=Path, help='WAV 文件或录音目录')
    parser.add_argument('--output',default=DEFAULT_OUTPUT,type=Path,help='报告保存目录')
    parser.add_argument('--date',type=date.fromisoformat,help='实验日期 YYYY-MM-DD，默认从 Session 目录识别')
    parser.add_argument('--group')
    parser.add_argument('--people')
    parser.add_argument('--title',default='')
    parser.add_argument('--profile',default=DOOR,help='内置方案名或自定义 JSON 文件')
    parser.add_argument('--param',action='append',default=[],help='公共字段名=值，可多次传入')
    parser.add_argument('--temp',default='')
    parser.add_argument('--humidity',default='')
    parser.add_argument('--start',type=float)
    parser.add_argument('--channel',type=int)
    parser.add_argument('--template',default=None,help='文件名规则：{} 提取，* 忽略段内文字，_ 分段')
    parser.add_argument('--noise',type=Path)
    parser.add_argument('--model',type=Path)
    parser.add_argument('--allow-partial',action='store_true',help='仅导出有效记录')
    args = parser.parse_args(argv)
    profile = None
    if args.profile != DOOR:
        profile = PRESETS.get(args.profile) or Profile.load(Path(args.profile))
        if args.template:
            from dataclasses import replace
            profile = replace(profile,template=args.template).validate()
    params={}
    for pair in args.param:
        k, sep, v = pair.partition('=')
        if not sep or not profile or k not in {f.name for f in profile.parameters} or k in params:
            raise ValueError('请使用方案中未重复的公共字段名=值')
        params[k]=v
    paths = discover(args.inputs)
    noise = args.noise.resolve() if args.noise else None
    model = args.model.resolve() if args.model else None
    recordings = []
    for p in paths:
        if p == noise or p == model:
            continue
        if not profile and is_noise(p):
            if noise:
                raise ValueError('发现多份底噪，请仅选择一份')
            noise = p
        elif p.suffix.lower()=='.xlsx':
            if model:
                raise ValueError('发现多份模拟数据，请仅选择一份')
            model = p
        else:
            recordings.append(p)
    days = {d for p in recordings if (d:=session_date(p))}
    if not args.date and len(days)>1:
        raise ValueError('录音跨多个实验日，请分批处理或指定 --date')
    meta = Metadata(args.date or next(iter(days),today()),
                    args.group if args.group is not None else ('' if profile else Metadata.group),
                    args.people if args.people is not None else ('' if profile else Metadata.people),
                    args.temp,args.humidity,
                    args.start if args.start is not None else (profile.start if profile else 3.0),
                    args.channel if args.channel is not None else (profile.channel if profile else 1),
                    args.template or Metadata.template, profile, tuple(params.items()), args.title)
    result = analyze(recordings,meta,noise,model)
    for p,reason in result.errors:
        print(f'跳过 {p}：{reason}',file=sys.stderr)
    if result.errors and not args.allow_partial:
        raise ValueError('存在无效文件，未生成报告。确认跳过时指定 --allow-partial')
    if not result.rows:
        raise ValueError('未找到可分析的实测录音')
    for warning in result.warnings:
        print(warning,file=sys.stderr)
    output = export_pdf(result,meta,args.output)
    print(f'已写入 {output} 及 {Path(output).with_suffix(".tex")}（实测 {len(result.rows)} 条，模拟 {len(result.model)} 条）')
    return 0


def main():
    if sys.argv[1:2] == ['--batch']:
        try:
            return batch_main(sys.argv[2:])
        except Exception as exc:
            print(str(exc),file=sys.stderr)
            return 1
    from desktop import launch
    return launch(sys.argv[1:])


if __name__ == '__main__':
    raise SystemExit(main())
