"""Read-only Android R kernel/DTB tests. No candidate enters PRODUCT_OUT."""
import gzip
import hashlib
from pathlib import Path
import struct
import zlib

KL_SHA256 = '45bd4456e1ade35bf231ee30166f0c80f16fa9769c1a6e83892588ad6b1700f5'
REQUIRED = """
ARM64 MACH_MT6833 MODVERSIONS MODULE_SIG MODULE_SIG_FORCE SECURITY_SELINUX
THERMAL MTK_CHARGER OPLUS_CHARGER MTK_CAMERA_ISP MTK_ECCCI_DRIVER
MTK_COMBO_WIFI MTK_COMBO_CHIP_CONSYS_6833 ANDROID_BINDER_IPC ANDROID_BINDERFS
DM_CRYPT DM_VERITY DM_DEFAULT_KEY FS_ENCRYPTION F2FS_FS FS_VERITY
BLK_INLINE_ENCRYPTION FS_ENCRYPTION_INLINE_CRYPT
""".split()


def require(ok, message):
    if not ok:
        raise ValueError(message)


def check_config(config):
    enabled = set(config.splitlines())
    missing = [name for name in REQUIRED if f'CONFIG_{name}=y' not in enabled]
    require(not missing, f'Missing built-in options: {missing}')


def check_dtb(blob, table):
    if table:
        require(len(blob) >= 64, 'Truncated DT table')
        header = struct.unpack_from('>8I', blob)
        require(header == (0xd7b7ab1e, len(blob), 32, 32, 1, 32, 2048, 0),
                'Unexpected KL DT table geometry')
        size, offset = struct.unpack_from('>II', blob, 32)
        require(offset == 64 and size == len(blob) - offset, 'Invalid DT entry')
        blob = blob[offset:]
    require(len(blob) >= 40 and struct.unpack_from('>II', blob) == (0xd00dfeed, len(blob)),
            'Invalid flattened device tree')
    require(b'mediatek,MT6833\x00' in blob, 'Unexpected DTB target')


def check_pair(kernel, dtb, candidate):
    image = gzip.decompress(Path(kernel).read_bytes())
    require(image[56:60] == b'ARM\x64', 'Expected ARM64 Image')
    version = '4.19.236-KL-Kernel+' if candidate else '4.14.186+'
    require(f'Linux version {version} '.encode() in image, 'Unexpected release')
    start = image.index(b'IKCFG_ST') + 8
    config = zlib.decompress(image[start:], 31).decode()
    check_config(config)
    check_dtb(Path(dtb).read_bytes(), candidate)
    print(f'{version}: {len(REQUIRED)} built-in options checked, MT6833 DTB validated')


def kl_pair(source, tmp, args):
    """Extract only kernel and DT table from the pinned F.11 release."""
    source = Path(source)
    require(source.stat().st_size == 20756480, 'Unexpected F.11 file length')
    data = source.read_bytes()
    require(hashlib.sha256(data).hexdigest() == KL_SHA256, 'Unexpected F.11 SHA-256')
    require(data[:8] == b'ANDROID!', 'Invalid boot magic')
    def number(flag):
        return int(args[args.index(flag) + 1], 0)
    base = number('--base')
    ks, ka, rs, ra, second, _, tags, page, version = struct.unpack_from('<9I', data, 8)
    require((version, page, second) == (2, number('--pagesize'), 0), 'Boot geometry')
    ds, da = struct.unpack_from('<IQ', data, 1648)
    for addr, label in [(ka, 'kernel'), (ra, 'ramdisk'), (tags, 'tags'), (da, 'dtb')]:
        require(addr == base + number('--' + label + '_offset'), label + ' address differs')
    require(struct.unpack_from('<I', data, 1632)[0] == 0, 'Unexpected recovery DTBO')
    def align(n):
        return ((n + page - 1) // page) * page
    pos = page + align(ks) + align(rs)
    require(ks and ds and pos + ds <= len(data), 'Truncated candidate')
    for flag, payload in [('--kernel', data[page:page+ks]), ('--dtb', data[pos:pos+ds])]:
        path = tmp / ('kl' + flag)
        path.write_bytes(payload)
        args[args.index(flag) + 1] = str(path)
    print('F.11 release hash and Android R boot addresses match')
