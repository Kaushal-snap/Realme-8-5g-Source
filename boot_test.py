"""Check Android R metadata mounts and boot v2 serialization without a device."""
import hashlib
import os
from pathlib import Path
import subprocess
import sys
import tempfile

from kernel_probe import check_pair, kl_pair

REV = 'ed76fccb92950d0d1fba31cc5777944a5a636c23'
BASE = f'https://raw.githubusercontent.com/LineageOS/android_system_tools_mkbootimg/{REV}'
TOOLS = {
    'mkbootimg.py': '4a25d58bb22b2f1aac817f8b02716fdefe1979a54c531fcf981fedab2042ceed',
    'unpack_bootimg.py': '40ab93936f4fd9c72ed0acd1ba6b43dbc76b8ffa87317a727281b1dd1812333c',
}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def check_fstab(path):
    mounts = {}
    for line in path.read_text().splitlines():
        fields = line.partition('#')[0].split()
        if fields:
            mounts[fields[1]] = (fields[2], set(fields[4].split(',')))
    fs, flags = mounts['/metadata']
    require(fs == 'ext4' and 'first_stage_mount' in flags, 'metadata mount')
    fs, flags = mounts['/data']
    require(fs == 'f2fs' and 'keydirectory=/metadata/vold/metadata_encryption' in flags
            and any(f.startswith('fileencryption=') for f in flags), 'encrypted data mount')
    for path in ('/system', '/vendor', '/product'):
        fs, flags = mounts[path]
        require(fs == 'ext4' and {'logical', 'first_stage_mount'} <= flags, path)
    print('Metadata, encrypted userdata and three logical mounts verified in fstab.')


def roundtrip(tmp, limit, version, args):
    candidate = os.environ.get("RMX3241_KL_TEST_IMAGE")
    if candidate:
        kl_pair(candidate, tmp, args)
    check_pair(args[args.index("--kernel") + 1], args[args.index("--dtb") + 1], bool(candidate))
    for name, expected in TOOLS.items():
        dest = tmp / name
        subprocess.run(['curl', '--proto', '=https', '-fsSL', '--retry', '2',
                        f'{BASE}/{name}', '-o', dest], check=True)
        require(hashlib.sha256(dest.read_bytes()).hexdigest() == expected, name)
    ramdisk = tmp / 'fixture'
    ramdisk.write_bytes(b'RMX3241 test fixture only')
    image = tmp / 'test.img'
    out = tmp / 'unpacked'
    subprocess.run([sys.executable, tmp / 'mkbootimg.py', *args,
                    '--ramdisk', ramdisk, '--output', image], check=True)
    require(image.stat().st_size < limit, 'Reference boot partition overflow')
    result = subprocess.run([sys.executable, tmp / 'unpack_bootimg.py',
                             '--boot_img', image, '--out', out],
                            text=True, stdout=subprocess.PIPE, check=True)
    require(version == '2' and 'boot image header version: 2' in result.stdout.splitlines(),
            'Expected header v2')
    for part in ('kernel', 'dtb', 'ramdisk'):
        src = ramdisk if part == 'ramdisk' else Path(args[args.index('--' + part) + 1])
        require(src.read_bytes() == (out / part).read_bytes(), part)
    print(f'Boot v2 round trip PASS, {image.stat().st_size} bytes with dummy ramdisk.')


if __name__ == '__main__':
    check_fstab(Path(sys.argv[1]))
    with tempfile.TemporaryDirectory() as tmp:
        roundtrip(Path(tmp), int(sys.argv[2]), sys.argv[3], sys.argv[4:])
