# 第三方组件

仓库内的 MIT 许可只覆盖 ToneTrace 自有代码。以下依赖通过各自项目分发；Windows 发布包另附第三方声明与许可文本，见 `licenses/`、`_internal/_soundfile_data/COPYING` 和 `_internal/numpy-*.dist-info/licenses/`。版本见 `src/requirements.txt` 和发布包的 `licenses/packages.txt`。

| 组件 | 用途 | 上游源码或发布页 |
| --- | --- | --- |
| CPython 3.13.17 | Python 运行环境 | https://www.python.org/downloads/source/ |
| Qt 6.12.1 | GUI、窗口及绘制 | https://download.qt.io/archive/qt/6.12/6.12.1/submodules/ |
| PySide6 Essentials、Shiboken 6.12.1 | Qt Python 绑定 | https://code.qt.io/cgit/pyside/pyside-setup.git/?h=v6.12.1 |
| NumPy、OpenBLAS | 频谱与数值处理 | https://github.com/numpy/numpy · https://github.com/OpenMathLib/OpenBLAS |
| SoundFile、libsndfile 1.2.2 | WAV 读取 | https://github.com/bastibe/python-soundfile · https://github.com/libsndfile/libsndfile/releases/tag/1.2.2 |
| ReportLab、Pillow、charset-normalizer | PDF 排版 | https://pypi.org/project/reportlab/ · https://github.com/python-pillow/Pillow · https://github.com/jawah/charset_normalizer |
| openpyxl、et_xmlfile、defusedxml | 可选工作簿读取 | https://pypi.org/project/openpyxl/ · https://pypi.org/project/et-xmlfile/ · https://pypi.org/project/defusedxml/ |
| CFFI、pycparser、libffi | 原生接口 | https://pypi.org/project/cffi/ · https://github.com/eliben/pycparser · https://github.com/libffi/libffi |
| OpenSSL | CPython 运行时组件 | https://github.com/openssl/openssl |
| PyInstaller | Windows 应用打包 | https://github.com/pyinstaller/pyinstaller |

Windows 包采用目录式部署。Qt、PySide6 和 Shiboken 按 LGPL v3 分发，libsndfile 按 LGPL v2.1 分发。相关动态库未经本项目修改，位于 `_internal` 及其子目录。可替换为接口兼容的修改版并为调试这些修改进行逆向工程。项目没有对这些权利另加限制。Windows 运行库受各自提供方的许可约束。报告从本机 Windows 字体目录读取字体，安装包不分发系统字体文件。
