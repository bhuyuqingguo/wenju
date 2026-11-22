# -*- coding: utf-8 -*-
"""Launch the published portable package with this branch's font code and collect proof."""
import os
import shutil
import subprocess
import sys
import time
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from package_update import open_zip


def overlay(src, app):
    for path in (src / 'core').rglob('*'):
        if not path.is_file() or '__pycache__' in path.parts or path.suffix == '.pyc':
            continue
        dest = app / path.relative_to(src)
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(path, dest)
    launcher = app / 'launcher'
    launcher.mkdir(exist_ok=True)
    shutil.copy2(src / 'launcher' / 'prove_otf_embed.py', launcher / 'prove_otf_embed.py')


def desktop_shot(dest):
    script = r'''
Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName System.Drawing
$bounds = [System.Windows.Forms.Screen]::PrimaryScreen.Bounds
$bmp = New-Object System.Drawing.Bitmap $bounds.Width, $bounds.Height
$graphics = [System.Drawing.Graphics]::FromImage($bmp)
$graphics.CopyFromScreen($bounds.Location, [System.Drawing.Point]::Empty, $bounds.Size)
$bmp.Save($env:WENJU_DESKTOP_SHOT, [System.Drawing.Imaging.ImageFormat]::Jpeg)
'''
    env = dict(os.environ, WENJU_DESKTOP_SHOT=str(dest))
    subprocess.run(['powershell', '-NoProfile', '-Command', script], env=env, check=False)


def main():
    src = Path(os.environ['WENJU_SRC'])
    proof = Path(os.environ['WENJU_PROOF'])
    proof.mkdir(parents=True, exist_ok=True)
    work = proof / 'unpacked'
    if work.exists():
        shutil.rmtree(work)
    with open_zip(os.environ['WENJU_PORTABLE_ZIP'], metadata_encoding='gbk') as archive:
        archive.extractall(work)
    app = work / '文矩'
    overlay(src, app)
    fonts = proof / 'fonts'
    fonts.mkdir()
    with zipfile.ZipFile(os.environ['WENJU_FONT_ZIP']) as archive:
        archive.extract('sans/NotoSansCJKsc-Regular.otf', fonts)
    otf = fonts / 'sans' / 'NotoSansCJKsc-Regular.otf'
    python = app / 'runtime' / 'python.exe'
    version = subprocess.run([str(python), '-c', 'import sys; print(sys.version)'],
                             cwd=app, check=True, capture_output=True, text=True)
    print(version.stdout.strip())
    env = os.environ.copy()
    env.update({
        'WENJU_OTF': str(otf),
        'WENJU_PROOF': str(proof),
        'QT_QPA_PLATFORM': 'offscreen',
        'PYTHONIOENCODING': 'utf-8',
    })
    subprocess.run([str(python), '-B', str(app / 'launcher' / 'prove_otf_embed.py')],
                   cwd=app, env=env, check=True)
    shot = app / '界面预览.png'
    gui_env = os.environ.copy()
    gui_env['WENJU_DATA_DIR'] = str(proof / 'app-data')
    gui_env['WENJU_LOW_POWER'] = '1'
    gui_env.pop('QT_QPA_PLATFORM', None)
    exe = work / '打开文矩.exe'
    print('launch', exe)
    subprocess.Popen([str(exe), '--no-shortcuts', '--safe-render', '--capture'], cwd=work, env=gui_env)
    desktop = proof / 'desktop.jpg'
    for tick in range(40):
        time.sleep(2)
        if tick == 4 and not desktop.exists():
            desktop_shot(desktop)
        if shot.is_file() and shot.stat().st_size > 20000:
            break
    else:
        log = subprocess.run(
            [str(python), '-X', 'faulthandler', '-B', str(app / 'app.py'), '--safe-render', '--capture'],
            cwd=app, env=gui_env, capture_output=True, text=True, timeout=120)
        print(log.stdout)
        print(log.stderr)
        raise SystemExit('main window screenshot was not written')
    for path in app.glob('*预览.png'):
        shutil.copy2(path, proof / path.name)
    print('PASS: portable package window captured', shot.stat().st_size)


if __name__ == '__main__':
    main()
