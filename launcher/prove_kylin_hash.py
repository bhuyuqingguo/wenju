# -*- coding: utf-8 -*-
"""Build one Kylin portable tar.gz twice and require the SHA-256 values to match."""
import hashlib
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from package_release import linux_archive, stage_linux


def main():
    source = Path(sys.argv[1])
    arch = sys.argv[2]
    out = Path(sys.argv[3])
    out.mkdir(parents=True, exist_ok=True)
    hashes = []
    for index in (1, 2):
        dest = out / ('kylin-%s-pass%d.tar.gz' % (arch, index))
        with tempfile.TemporaryDirectory(prefix='wenju-kylin-') as directory:
            work = Path(directory)
            stage_linux(work)
            linux_archive(source, work, dest, arch)
        digest = hashlib.sha256(dest.read_bytes()).hexdigest()
        print('pass %d: %s  %d  %s' % (index, digest, dest.stat().st_size, dest.name), flush=True)
        hashes.append(digest)
    if hashes[0] != hashes[1]:
        raise SystemExit('Kylin tar.gz hashes differ')
    print('PASS: two Kylin tar.gz builds match')


if __name__ == '__main__':
    main()
