# ToneTrace

**把一批 WAV 变成有来源索引的声学实验报告。** Windows 桌面应用，支持按文件名提取实验条件、FFT 寻峰和自定义计算。录音在本地处理，不回写源文件。

[下载 Windows x64 版](https://github.com/HanshanSnow/ToneTrace/releases/latest) · [使用说明 PDF](docs/ToneTrace-Guide-zh-CN.pdf) · [示例报告](docs/example-report.pdf) · [示例方案和录音](examples/参考电平对比/)

![ToneTrace 实机运行：四条合成测试音的结果和来源编号](docs/results.png)

## 先试一次

1. 在 Releases 下载 `ToneTrace-2.0.0-Windows-x64.zip`，完整解压，双击 `ToneTrace.exe`。不要单独移动 EXE；请保留 `_internal` 目录。使用简体中文 Windows 字体和 Times New Roman。
2. 选择 **新建方案 → 导入方案**，打开 `examples/参考电平对比/参考电平对比.json`，点击 **保存并使用**。
3. 把同目录下的 **合成录音** 文件夹拖入主窗口。点击 **生成报告**，在弹窗的 **参考电平 / dBFS** 里填 `-20`，确认生成。
4. 查看报告的 **W02**：标称 750 Hz，实测 750.5000 Hz，幅值 −26.0000 dBFS，相对电平 −6 dB。点击编号可在表格和 WAV 来源索引间跳转。

默认保存到 `%USERPROFILE%\ToneTrace\实验报告`，也可在窗口底部更改。重名报告自动编号。仓库仅提供合成录音；示例 PDF 的目录是生成时的演示路径。

## 哪种方案适合我？

| 方案 | 输入 | 输出与用途 |
| --- | --- | --- |
| 通用频谱 | 任意文件名 | 主频、峰值电平、有效电平、峰均比 |
| 频率响应 | `样品A_25cm_500Hz.wav` | 在标称频率附近寻峰，给出频偏和按 343 m/s 估算的波长 |
| 分段电平差 | 任意文件名、公共分界时间 | 比较同一录音前后两段的有效值与电平差 |
| 门缝隔音 | 测点、音响位置、开角、频率、伸出长 | 默认截取第 3–13 秒，闭门时开角归零；可附底噪和 COMSOL 工作簿 |

## 自定义字段和函数

可以定义文本、数值及整批共用的参数。`{样品}_{距离}cm_{频率}Hz` 对应三列文件名字段；不提取文件名时用 `*`。支持按顺序提取的 `{}`、段内通配符 `*` 和补齐剩余顺序字段的 `...`。可保存、另存和导出 JSON 方案。

![函数编辑器实机截图](docs/calculations.png)

| 名称 | 单位 | 表达式 |
| --- | --- | --- |
| `电平差(x, y)` | | `x - y` |
| `相对电平` | dB | `round(电平差(幅值, 参考电平), 4)` |
| `频偏` | Hz | `round(主频 - 频率, 4)` |

函数按定义顺序逐份录音计算，可访问 `峰频(a,b)`、`峰电平(a,b)`、`频点幅值(f)`、`区间有效值(t1,t2)` 等。数值表达式不支持任意 Python、文件访问或跨录音聚合。每份方案最多 20 个字段、24 行函数和结果列。

### 如何解释结果

- **目标频率**：只在目标附近寻找清晰的局部峰，再做三点抛物线插值。不会用远处更强的谐波代替目标音。
- **频段最强峰**：取频带内最大的非直流 FFT 频点，不插值。最强峰不一定是基频。自定义方案在完整选段上分析，最多 4,194,304 个采样点。
- **电平**：dBFS 是相对数字满量程的电平，不能直接当作校准声压级。程序不自动做冲击降噪或底噪扣减。报告小数位数不代表设备测量精度。
- **隐私**：PDF 的来源索引含完整录音目录、文件名。对外分享前请检查路径和人员信息，反馈问题请用合成或匿名样本。

## 从源码运行

开发与测试环境：Windows x64、Python 3.13。请在仓库根目录打开 PowerShell，执行：

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r .\src\requirements.txt
.\.venv\Scripts\python.exe .\src\main.py
```

批处理示例（在仓库根目录执行）：

```powershell
$d = '.\examples\参考电平对比'
.\.venv\Scripts\python.exe .\src\main.py --batch "$d\合成录音" `
  --profile "$d\参考电平对比.json" --param '参考电平=-20' --output '.\试算'
```

`--profile` 也可传内置方案名。命令行省略此项时按门缝隔音方案处理；图形界面首次启动选中通用频谱。运行 `main.py --batch --help` 查看所有参数。

### 测试与打包

进入源码目录运行测试及构建桌面程序：

```powershell
cd src
..\.venv\Scripts\python.exe -m unittest discover -s tests -v
..\.venv\Scripts\python.exe build.py
```

构建目录为 `src/dist/ToneTrace/`。手动构建只产生运行文件；示例和手册分别位于 `examples/`、`docs/`。发布压缩包另含手册、示例及第三方许可文本。

## 许可

ToneTrace 源码采用 [MIT 许可证](LICENSE)。第三方组件遵循各自的许可条款，见 [第三方说明](THIRD_PARTY_NOTICES.md)。
