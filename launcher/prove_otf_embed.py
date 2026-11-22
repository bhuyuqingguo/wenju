# -*- coding: utf-8 -*-
"""Embed the real Noto Sans CJK SC .otf through the packaged formatter and record the font list."""
import json
import os
import re
import sys
import tempfile
import zipfile
from pathlib import Path

FAMILY = 'Noto Sans CJK SC'
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'core'))

import fontembed  # noqa: E402
import docx_fmt  # noqa: E402


def rewrite_fonts(xml, family):
    def repl(match):
        tag = match.group(0)
        return re.sub(
            r'\bw:(?:ascii|hAnsi|cs|eastAsia)="[^"]*"',
            lambda item: item.group(0).split('="', 1)[0] + '="%s"' % family,
            tag,
        )
    return re.sub(r'<w:rFonts\b[^>]*/?>', repl, xml)


def deobfuscate(data, guid):
    key = bytes.fromhex(guid.replace('{', '').replace('}', '').replace('-', ''))[::-1]
    out = bytearray(data)
    for i in range(min(32, len(out))):
        out[i] ^= key[i % 16]
    return bytes(out)


def prepare_docx(source, dest):
    with zipfile.ZipFile(source) as archive:
        items = {info.filename: archive.read(info.filename) for info in archive.infolist()}
    for name, blob in list(items.items()):
        if name.startswith('word/') and name.endswith('.xml'):
            text = blob.decode('utf-8')
            items[name] = rewrite_fonts(text, FAMILY).encode('utf-8')
    with zipfile.ZipFile(dest, 'w', compression=zipfile.ZIP_DEFLATED) as archive:
        for name, blob in items.items():
            archive.writestr(name, blob)


def embedded_faces(docx):
    with zipfile.ZipFile(docx) as archive:
        table = archive.read('word/fontTable.xml').decode('utf-8')
        rels = archive.read('word/_rels/fontTable.xml.rels').decode('utf-8')
        faces = []
        for match in re.finditer(
                r'<w:font w:name="([^"]+)"[^>]*>(.*?)</w:font>', table, re.S):
            body = match.group(2)
            for embed in re.finditer(
                    r'<w:(embed\w+)[^>]*r:id="([^"]+)"[^>]*w:fontKey="\{([^}]+)\}"', body):
                target = re.search(
                    r'Id="%s"[^>]*Target="([^"]+)"' % re.escape(embed.group(2)), rels)
                member = 'word/' + target.group(1)
                raw = deobfuscate(archive.read(member), embed.group(3))
                names, _tables = fontembed._read_name_table(raw, 0)
                faces.append({
                    'slot': embed.group(1),
                    'requested': match.group(1),
                    'member': member,
                    'bytes': len(raw),
                    'magic': raw[:4],
                    'families': sorted(names.get(1, ())),
                })
        return faces


def write_proof(lines, dest, fontfile):
    os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
    try:
        from PySide6.QtGui import QColor, QFont, QFontDatabase, QImage, QPainter
        from PySide6.QtWidgets import QApplication
    except ImportError:
        from PySide2.QtGui import QColor, QFont, QFontDatabase, QImage, QPainter
        from PySide2.QtWidgets import QApplication
    app = QApplication.instance() or QApplication([])
    family = ''
    font_id = QFontDatabase.addApplicationFont(str(fontfile))
    if font_id >= 0:
        found = QFontDatabase.applicationFontFamilies(font_id)
        family = found[0] if found else ''
    image = QImage(1180, 64 + 36 * (len(lines) + 2), QImage.Format_RGB32)
    image.fill(QColor('white'))
    painter = QPainter(image)
    painter.setPen(QColor('#1a1a1a'))
    painter.setFont(QFont(family or 'sans-serif', 18))
    y = 40
    for line in lines:
        painter.drawText(28, y, line)
        y += 36
    painter.end()
    if not image.save(str(dest)):
        raise SystemExit('failed to write ' + str(dest))
    return app


def main():
    font = Path(os.environ['WENJU_OTF'])
    proof = Path(os.environ.get('WENJU_PROOF', ROOT / 'dist' / 'otf-proof'))
    proof.mkdir(parents=True, exist_ok=True)
    sample = ROOT / 'core' / 'tutorial' / 'cases' / 'template' / '归档试点报告_排版样文.docx'
    with tempfile.TemporaryDirectory(prefix='wenju-otf-') as temp:
        source = Path(temp) / 'noto-sample.docx'
        prepare_docx(sample, source)
        rules = json.loads((ROOT / 'core' / 'rules.json').read_text(encoding='utf-8'))
        rules['字体']['模式'] = '原文档'
        rules['字体嵌入']['启用'] = True
        rules['字体嵌入']['字体目录'] = [str(font.parent)]
        rules['输出']['生成报告'] = True
        dst, report = docx_fmt.process_file(str(source), rules)
        if not dst:
            raise SystemExit(report)
        faces = embedded_faces(dst)
        report_text = Path(report).read_text(encoding='utf-8') if report else ''
        (proof / 'noto_整理报告.txt').write_text(report_text, encoding='utf-8')
    lines = [
        '文矩字体嵌入证明  %s' % FAMILY,
        '源文件：归档试点报告_排版样文.docx（字体名改为 %s）' % FAMILY,
        '字体文件：%s' % font.name,
    ]
    if not faces:
        raise SystemExit('no embedded face\n' + report_text)
    for face in faces:
        magic = face['magic'].decode('latin1')
        lines.append('%s  %s  %s  %d bytes  %s' % (
            face['requested'], face['slot'], magic, face['bytes'],
            '、'.join(face['families'])))
        if face['magic'] != b'OTTO':
            raise SystemExit('embedded font is not OTF: %r' % (face['magic'],))
        if FAMILY not in face['families']:
            raise SystemExit('name table missing %s: %s' % (FAMILY, face['families']))
    lines.append('样字：文矩离线包已嵌入中文 Noto CJK。')
    (proof / 'font-list.txt').write_text('\n'.join(lines) + '\n\n' + report_text, encoding='utf-8')
    write_proof(lines, proof / 'font-list.png', font)
    print('\n'.join(lines))
    print('PASS: Noto CJK OTF embedded')


if __name__ == '__main__':
    main()
