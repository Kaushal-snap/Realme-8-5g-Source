"""Prepare a local LineageOS 18.1 review tree with Python 3.12 and curl."""
import argparse
from collections import Counter
import zipfile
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


def platform_apps(cache, work):
    """Read the pinned Android R product lists, without running upstream Make."""
    build = unpack(cache / 'lineage-build.tar.gz', work / 'build')
    products = build / 'target/product'
    apps = set()
    for name in ('base_system', 'media_system', 'handheld_system',
                 'handheld_system_ext', 'handheld_product'):
        raw = (products / (name + '.mk')).read_text()
        for line in raw.replace(chr(92) + '\n', ' ').splitlines():
            match = re.match(r'^PRODUCT_PACKAGES\s*[:+]?=\s*(.*)', line.partition('#')[0])
            if match:
                apps.update(match[1].split())
    for bp, name in [('Nfc.bp', 'NfcNci'), ('Stk.bp', 'Stk')]:
        require('name: "' + name + '",' in (cache / bp).read_text(), bp)
        apps.add(name)
    return apps


def filter_app_imports(vendor, platform):
    """Handle the pinned generator's APK fragment rules, never modify raw inputs."""
    bp = vendor / 'Android.bp'
    skipped = Counter()
    delegated = Counter()

    def inspect(match):
        block = match[0]
        name = re.search(r'^\s*name: "([^"]+)"', block, re.M)[1]
        path = re.search(r'^\s*apk: "([^"]+)"', block, re.M)[1]
        if re.search(r'\.apk\.a[a-z]$', path):
            skipped[name] += 1
            return ''
        require(path.endswith('.apk'), path)
        if name in platform:
            require(path.startswith('proprietary/system_ext/'), path)
            delegated[name] += 1
            return ''
        with zipfile.ZipFile(vendor / path) as apk:
            require('AndroidManifest.xml' in apk.namelist(), path)
            require(apk.testzip() is None, path)
        return block

    # In this exact archive only top-level closing braces start in column zero.
    cleaned = re.sub(r'^android_app_import \{.*?^\}\n', inspect,
                     bp.read_text(), flags=re.M | re.S)
    expected = {'Settings.apk': 3, 'SystemUI.apk': 3, 'OppoEngineerCamera.apk': 2}
    require(skipped == expected, 'APK fragment inventory changed')
    expected_apps = set("""
        BlockedNumberProvider BuiltInPrintService CertInstaller ContactsProvider
        DownloadProvider HTMLViewer KeyChain MmsService NfcNci PrintSpooler
        SecureElement SettingsIntelligence SettingsProvider Stk StorageManager
        TeleService Telecom TelephonyProvider VpnDialogs WallpaperCropper
    """.split())
    require(delegated == Counter(expected_apps), f'Changed platform overlap: {delegated}')
    # Keep PRODUCT_PACKAGES requests so Make selects the platform implementations.
    packages = (vendor / 'RMX3241-vendor.mk').read_text().split('PRODUCT_PACKAGES +=', 1)[1]
    require(expected_apps <= set(packages.split()), 'Missing platform package requests')
    names = re.findall(r'^\s*name: "([^"]+)"', cleaned, re.M)
    require(len(names) == len(set(names)) == 90, 'Unexpected Soong modules')
    require(cleaned.count('android_app_import {') == 49, 'Unexpected APK count')
    bp.write_text(cleaned)
    print('Soong inventory: 90 unique names, 49 APK ZIP checks passed, 20 platform apps')
    return skipped


def prepare_camera(vendor):
    """Validate the pinned HAL inputs before declaring the camera provider."""
    root = vendor / 'proprietary'
    server = (root / 'vendor/bin/hw/camerahalserver').read_bytes()
    for marker in (b'camera8provider4V2_615ICameraProvider', b'internal/0\x00'):
        require(marker in server, 'Unexpected camera provider binary')
    impl = root / 'vendor/lib64/hw/android.hardware.camera.provider@2.6-impl-mediatek.so'
    require(impl.read_bytes()[:5] == b'\x7fELF\x02', 'Missing 64-bit camera provider')
    service = (root / 'vendor/etc/init/camerahalserver.rc').read_text()
    require('service camerahalserver /vendor/bin/hw/camerahalserver' in service,
            'Camera service declaration missing')
    manifest = ElementTree.parse(HERE / 'camera-provider.xml')
    require(manifest.findtext('hal/name') == 'android.hardware.camera.provider'
            and manifest.findtext('hal/fqname') == '@2.6::ICameraProvider/internal/0',
            'Unexpected camera VINTF entry')
    sdk = 'com.oppo.camera.unit.sdk'
    jar = root / f'system_ext/framework/{sdk}.jar'
    with zipfile.ZipFile(jar) as archive:
        require('classes.dex' in archive.namelist() and archive.testzip() is None, sdk)
    xml = root / f'system_ext/etc/permissions/{sdk}.xml'
    # The stock declaration starts with an invalid "<? xml" processing instruction.
    data = xml.read_text().replace('<? xml ', '<?xml ', 1)
    library = ElementTree.fromstring(data).find('library')
    require(library is not None and library.get('name') == sdk and
            library.get('file') == f'/system/system_ext/framework/{sdk}.jar', sdk)
    xml.write_text(data)
    ElementTree.parse(xml)
    print('Camera inputs verified: provider 2.6 internal/0, init and SDK XML/JAR')


def prepare(cache, work):
    validate_kernel(cache / 'kernel')
    d = unpack(cache / 'device.tar.gz', work / 'd')
    v = unpack(cache / 'vendor.tar.gz', work / 'v')
    prepare_camera(v)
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
    skipped = filter_app_imports(v, platform_apps(cache, work))
    packages = Counter()
    output = []
    recovery = 0
    for line in retained:
        name = line.strip().rstrip(chr(92)).strip()
        if name in skipped:
            packages[name] += 1
        elif ':$(TARGET_COPY_OUT_SYSTEM)/recovery/ramdisk/' in line:
            recovery += 1
        else:
            output.append(line)
    require(packages == skipped, 'Make and Soong fragment counts disagree')
    require(recovery == 134, 'Recovery copy inventory changed')
    mk.write_text(''.join(output))
    print('Omitted 8 APK fragment rules and 134 misplaced recovery copies')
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
