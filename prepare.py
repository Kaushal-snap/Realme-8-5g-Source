"""Prepare a local LineageOS 18.1 review tree with Python 3.12 and curl."""
import argparse
import gzip
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess
import tarfile
import tempfile
import zlib
from xml.etree import ElementTree

HERE = Path(__file__).resolve().parent
LOCK = json.loads((HERE / 'sources.json').read_text())


def require(ok, message):
    if not ok:
        raise ValueError(message)


def verify(path, expected):
    with path.open('rb') as stream:
        require(hashlib.file_digest(stream, 'sha256').hexdigest() == expected,
                f'Unexpected SHA-256 for {path.name}')


def fetch(cache):
    cache.mkdir(exist_ok=True, parents=True)
    for name, (url, digest) in LOCK.items():
        dest = cache / name
        if not dest.exists():
            with tempfile.NamedTemporaryFile(dir=cache, delete=False) as tmp:
                part = Path(tmp.name)
            try:
                subprocess.run(['curl', '--proto', '=https', '-fLSs', '--retry', '2',
                                '-o', str(part), url], check=True)
                verify(part, digest)
                part.rename(dest)
            finally:
                part.unlink(missing_ok=True)
        verify(dest, digest)
        print('SHA256 PASS', name, flush=True)


def unpack(src, dest):
    with tarfile.open(src) as archive:
        archive.extractall(dest, filter='data')
    root, = dest.iterdir()
    return root


def validate_kernel(path):
    image = gzip.decompress(path.read_bytes())
    require(b'Linux version 4.14.186+ ' in image, 'Unexpected kernel')
    config = zlib.decompress(image.split(b'IKCFG_ST', 1)[1], 31)
    for k in ['ARM64', 'MACH_MT6833', 'MODULE_SIG_FORCE', 'MODVERSIONS']:
        require(f'CONFIG_{k}=y'.encode() in config.splitlines(), k)
    print('Kernel 4.14.186+ config SHA256', hashlib.sha256(config).hexdigest())


def prepare(cache, work):
    validate_kernel(cache / 'kernel')
    d = unpack(cache / 'device.tar.gz', work / 'd')
    v = unpack(cache / 'vendor.tar.gz', work / 'v')
    props = (v / 'proprietary/recovery/ramdisk/vendor/build.prop').read_text().splitlines()
    for prop in ('ro.vendor.build.version.release=11', 'ro.board.platform=mt6833',
                 'ro.vendor.build.security_patch=2022-01-05'):
        require(prop in props, prop)
    require((d / 'rootdir/etc/fstab.mt6833').read_bytes() ==
            (v / 'proprietary/vendor/etc/fstab.mt6833').read_bytes(), 'fstab mismatch')
    mk = v / 'RMX3241-vendor.mk'
    refs = re.findall(r'vendor/alps/RMX3241/(proprietary/[^:\s]+):', mk.read_text())
    missing = [p for p in refs if not (v / p).is_file()]
    require(missing == ['proprietary/bin/iwpriv'], f'Unexpected omissions {missing}')
    # Keep the device configuration when both lists target the same output.
    outputs = set(re.findall(r':(\$\(TARGET_COPY_OUT_VENDOR\)/\S+)',
                             (d / 'device.mk').read_text()))
    def keep(line):
        if '/proprietary/bin/iwpriv:' in line:
            return False
        target = re.search(r':(\$\(TARGET_COPY_OUT_VENDOR\)/\S+)', line)
        return not target or target[1] not in outputs
    lines = mk.read_text().splitlines(True)
    retained = [line for line in lines if keep(line)]
    print('Duplicate vendor copy destinations removed', len(lines)-len(retained)-1)
    mk.write_text(''.join(retained))
    print('Vendor files present', len(refs)-len(missing), 'omitted', missing)
    out = work / 'generated'
    (out / 'dtb').mkdir(parents=True)
    shutil.copy(cache / 'kernel', out)
    shutil.copy(cache / 'mt6833.dtb', out / 'dtb')
    for name in ['rootdir', 'configs', 'overlay']:
        shutil.copytree(d / name, out / name)
    # Vendor already installs fstab. Exclude the unrelated Qualcomm rule.
    skip = {'fstab.mt6833', 'fstab.emmc', 'fstab.enableswap', 'ueventd.qcom.rc',
            'install-recovery.sh'}
    lines = (d / 'device.mk').read_text().split('# Inherit vendor')[0].splitlines()
    # Android R has versioned Vulkan feature files. Wait for stock feature levels.
    skip_paths = ('frameworks/native/data/etc/android.hardware.vulkan.',
                  'frameworks/native/data/etc/android.software.vulkan.',
                  'frameworks/native/data/etc/android.hardware.microphone.xml:')
    hardware = '\n'.join(line for line in lines
                         if line.strip().split(' ')[0] not in skip
                         and not line.strip().startswith(skip_paths))
    hardware = hardware.replace('$(LOCAL_PATH)', 'device/realme/RMX3241/generated')
    hardware = re.sub(r'\\\n\s*\n', '\n\n', hardware)
    (out / 'hardware.mk').write_text(hardware.rstrip().rstrip(chr(92)) + '\n')
    for path in re.findall(r'generated/(configs/[^:\s]+):', hardware):
        require((out / path).is_file(), path)
    board = (d / 'BoardConfig.mk').read_text()
    manifests = list(dict.fromkeys(re.findall(r'\$\(DEVICE_PATH\)/([^\s]+\.xml)', board)))
    for name in manifests:
        ElementTree.parse(d / name)
        shutil.copy(d / name, out)
    prefix = '$(DEVICE_PATH)/generated/'
    files = [prefix + n for n in manifests if not n.endswith('matrix.xml')]
    require(prefix + 'manifest.xml' in files, 'Missing base manifest')
    (out / 'vintf.mk').write_text('DEVICE_MANIFEST_FILE := ' + ' '.join(files) +
        '\nDEVICE_MATRIX_FILE := ' + prefix + 'compatibility_matrix.xml\n' +
        'DEVICE_FRAMEWORK_COMPATIBILITY_MATRIX_FILE := ' + prefix +
        'framework_compatibility_matrix.xml\n')
    print('Parsed XML files', len(manifests))
    return out, v


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--cache', type=Path, default=HERE / 'inputs')
    parser.add_argument('--install', action='store_true')
    args = parser.parse_args()
    dest = HERE / 'generated'
    vendor = HERE.parents[2] / 'vendor/alps/RMX3241'
    if args.install:
        require(HERE.parts[-3:] == ('device', 'realme', 'RMX3241'), 'Wrong checkout path')
        require(not dest.exists() and not vendor.exists(), 'Use a fresh tree')
    fetch(args.cache)
    with tempfile.TemporaryDirectory(dir=HERE, prefix='.prepare-') as tmp:
        generated, blobs = prepare(args.cache, Path(tmp))
        if args.install:
            vendor.parent.mkdir(parents=True, exist_ok=True)
            blobs.rename(vendor)
            generated.rename(dest)
    print('Preparation PASS. ROM compilation and phone testing still pending.')
