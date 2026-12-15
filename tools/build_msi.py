"""Package a vetted, expanded ToneTrace Community Windows x64 release with WiX 3."""
from pathlib import Path
from xml.etree import ElementTree as ET
import argparse
import hashlib
import subprocess
import tempfile
import uuid


ROOT = Path(__file__).resolve().parents[1]
VERSION = '2.1.0'
UPGRADE = uuid.UUID('080964fa-ba19-4779-b87c-3f828caa4a2b')
NAME = 'ToneTrace Community'
HOMEPAGE = 'https://github.com/HanshanSnow/ToneTrace'


def identity(prefix, relative):
    return prefix + uuid.uuid5(UPGRADE, relative.casefold()).hex


def check_payload(folder):
    """Require the community samples and guide, never a local installation's reports."""
    extras = {'ToneTrace.exe', '启动说明.txt', 'LICENSE', 'THIRD_PARTY_NOTICES.md',
              'ToneTrace-Guide-zh-CN.pdf', 'example-report.pdf', 'example-report.tex'}
    for name in extras:
        if not (folder / name).is_file():
            raise ValueError(f'Missing release file: {name}')
    for name in ('examples', 'licenses', '_internal'):
        if not (folder / name).is_dir():
            raise ValueError(f'Missing release directory: {name}')
    files = []
    for p in sorted(folder.rglob('*')):
        if p.is_symlink() or p.is_junction():
            raise ValueError(f'Unsafe link: {p}')
        if not p.is_file():
            continue
        rel = p.relative_to(folder)
        if rel.as_posix() not in extras and rel.parts[0] not in ('examples', 'licenses', '_internal'):
            raise ValueError(f'Unexpected file: {rel}')
        if rel.parts[0] == 'examples' or p.suffix.lower() in {'.wav', '.tex', '.pdf', '.xlsx', '.ini'}:
            ref = ROOT / (rel if rel.parts[0] == 'examples' else Path('docs') / rel)
            if not ref.is_file() or hashlib.sha256(p.read_bytes()).digest() != hashlib.sha256(ref.read_bytes()).digest():
                raise ValueError(f'Not a distributed example or document: {rel}')
        files.append(rel)
    return files


def installer(payload, paths, license_path):
    root = ET.Element('Wix', xmlns='http://schemas.microsoft.com/wix/2006/wi')
    sub = ET.SubElement
    product = sub(root, 'Product', Id='*', Name=NAME, Manufacturer='ToneTrace contributors',
                  Language='2052', Codepage='936', Version=VERSION, UpgradeCode=str(UPGRADE))
    sub(product, 'Package', InstallerVersion='500', Compressed='yes', InstallScope='perUser',
        InstallPrivileges='limited', SummaryCodepage='936', Languages='2052', Platform='x64')
    sub(product, 'MajorUpgrade', DowngradeErrorMessage='已安装更高版本的 ToneTrace Community。')
    sub(product, 'MediaTemplate', EmbedCab='yes', CompressionLevel='high')
    sub(product, 'Icon', Id='ToneTrace.ico', SourceFile=str(ROOT / 'src' / 'ToneTrace.ico'))
    for key, value in [('ARPPRODUCTICON', 'ToneTrace.ico'), ('ARPURLINFOABOUT', HOMEPAGE),
                       ('ARPHELPLINK', HOMEPAGE + '/issues')]:
        sub(product, 'Property', Id=key, Value=value)
    sub(product, 'UIRef', Id='WixUI_Minimal')
    sub(product, 'WixVariable', Id='WixUILicenseRtf', Value=str(license_path))
    target = sub(product, 'Directory', Id='TARGETDIR', Name='SourceDir')
    start = sub(target, 'Directory', Id='ProgramMenuFolder')
    appdata = sub(target, 'Directory', Id='LocalAppDataFolder')
    install = sub(appdata, 'Directory', Id='INSTALLFOLDER', Name=NAME)
    dirs = {Path('.'): install}
    feature = sub(product, 'Feature', Id='Main', Title=NAME, Level='1', Absent='disallow')

    def component(directory, key):
        ident = identity('c', key)
        obj = sub(directory, 'Component', Id=ident, Guid=str(uuid.uuid5(UPGRADE, key.casefold())), Win64='yes')
        sub(obj, 'RegistryValue', Root='HKCU', Key=r'Software\ToneTrace\CommunityInstaller\Components',
            Name=ident, Type='integer', Value='1', KeyPath='yes')
        sub(feature, 'ComponentRef', Id=ident)
        return obj

    # Each file has a stable per-user component. Only remove empty directories on uninstall.
    cleanup = component(install, 'directory-cleanup')
    sub(cleanup, 'RemoveFolder', Id='CleanInstallFolder', On='uninstall')
    for rel in paths:
        key = rel.as_posix()
        for parent in reversed(rel.parents):
            if parent not in dirs:
                directory_id = identity('d', parent.as_posix())
                dirs[parent] = sub(dirs[parent.parent], 'Directory', Id=directory_id, Name=parent.name)
                sub(cleanup, 'RemoveFolder', Id='clean' + directory_id, Directory=directory_id, On='uninstall')
        obj = component(dirs[rel.parent], 'file:' + key)
        file_id = 'AppExe' if key == 'ToneTrace.exe' else identity('f', key)
        sub(obj, 'File', Id=file_id, Source=str(payload / rel), Name=rel.name)
    link = component(start, 'menu-link')
    sub(link, 'Shortcut', Id='CommunityShortcut', Target='[INSTALLFOLDER]ToneTrace.exe', Name=NAME,
        WorkingDirectory='INSTALLFOLDER', Description='批量分析 WAV，生成 PDF 和 TeX 报告', Icon='ToneTrace.ico')
    return ET.ElementTree(root)


def main():
    args = argparse.ArgumentParser(description=__doc__)
    for option in ('--payload', '--wix', '--out'):
        args.add_argument(option, type=Path, required=True)
    opts = args.parse_args()
    payload, wix, out = (p.resolve() for p in (opts.payload, opts.wix, opts.out))
    if out.suffix.lower() != '.msi' or out.is_relative_to(payload) or out.exists():
        args.error('Choose a new .msi file outside the payload directory.')
    out.parent.mkdir(exist_ok=True, parents=True)
    paths = check_payload(payload)
    with tempfile.TemporaryDirectory(prefix='tonetrace-msi-') as temp:
        tmp = Path(temp)
        rtf = tmp / 'LICENSE.rtf'
        content = (ROOT / 'LICENSE').read_text('ascii').replace('\n', r'\par ')
        rtf.write_text(r'{\rtf1\ansi{\fonttbl{\f0 Segoe UI;}}\f0\fs18 ' + content + '}', encoding='ascii')
        installer(payload, paths, rtf).write(tmp / 'app.wxs', encoding='utf-8', xml_declaration=True)
        subprocess.run([wix / 'candle.exe', '-nologo', '-arch', 'x64', 'app.wxs'], cwd=tmp, check=True)
        # Keep ICE validation enabled. ICE91 is expected for this strictly per-user package.
        subprocess.run([wix / 'light.exe', '-nologo', '-cultures:zh-cn', '-ext', 'WixUIExtension',
                        '-spdb', '-out', 'ToneTrace.msi', 'app.wixobj'], cwd=tmp, check=True)
        with out.open('xb') as handle:
            handle.write((tmp / 'ToneTrace.msi').read_bytes())
    print(f'Created {out.name}: {len(paths)} files')


if __name__ == '__main__':
    main()
