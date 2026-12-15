"""Build a portable, directory-based Windows application from a clean virtual environment."""
import sys
import subprocess
import tempfile
from pathlib import Path

root = Path(__file__).resolve().parent
out = Path(sys.argv[1]).resolve() if len(sys.argv)>1 else root/'dist'
with tempfile.TemporaryDirectory(prefix='tonetrace-build-') as tmp:
    subprocess.run([sys.executable,'-m','PyInstaller','--onedir','--windowed','--noupx',
                    '--name','ToneTrace','--version-file',str(root/'version.txt'),'--icon',str(root/'ToneTrace.ico'),
                    '--distpath',str(out),'--specpath',tmp,'--workpath',str(Path(tmp)/'build'),
                    '--exclude-module','tkinter','--exclude-module','scipy','--exclude-module','matplotlib',
                    '--exclude-module','PySide6.QtWebEngineCore','--exclude-module','PySide6.QtQml',
                    '--exclude-module','PySide6.QtNetwork','--exclude-module','PySide6.QtOpenGLWidgets',
                    '--hidden-import','defusedxml.ElementTree','--hidden-import','reportlab.pdfbase._fontdata_enc_winansi',
                    str(root/'main.py')],cwd=root,check=True)
