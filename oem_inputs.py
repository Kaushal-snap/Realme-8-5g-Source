"""Offline APK and MT6833 modem checks. No firmware writes or permission changes."""
import argparse
import hashlib
from pathlib import Path
import re
import subprocess
import tempfile
import zipfile


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def inspect_modem(path):
    with path.open('rb') as stream:
        header = stream.read(512)
        require(header[:4] == bytes.fromhex('88168858') and header[8:15] == b'md1rom\0',
                'Expected an MTK md1rom image')
        size = int.from_bytes(header[4:8], 'little')
        require(512 <= size <= min(path.stat().st_size - 512, 256 * 1024**2),
                'Invalid md1rom length')
        stream.seek(size - 512)
        tail = stream.read(1024)
        require(b'CHECK_HEADER' in tail and b'MT6833_S00' in tail, 'Wrong modem target')
        build = re.search(rb'MOLY\.NR15\.[A-Z0-9.]+', tail)
        date = re.search(rb'20\d\d/\d\d/\d\d \d\d:\d\d', tail)
        require(build and date, 'Unknown build markers')
        print('MT6833', build[0].decode(), date[0].decode())
        stream.seek(0)
        print('Local SHA-256', hashlib.file_digest(stream, 'sha256').hexdigest())
        print('Firmware release, radio compatibility and 5G remain unverified.')


def stage(source, dest):
    if source.is_dir():
        return sorted(p.resolve() for p in source.glob('*.apk') if p.is_file())
    if source.suffix.lower() == '.apk':
        return [source.resolve()]
    files = []
    with zipfile.ZipFile(source) as archive:
        entries = [f for f in archive.infolist() if f.filename.endswith('.apk')]
        require(sum(f.file_size for f in entries) <= 512 * 1024**2, 'Archive too large')
        for i, entry in enumerate(entries):
            target = dest / f'part{i}.apk'
            target.write_bytes(archive.read(entry))
            files.append(target)
    return files


def inspect_app(kind, paths, api):
    from loguru import logger
    logger.remove()
    from androguard.core.apk import APK

    allowed = {'dialer': {'com.oplus.dialer'},
               'camera': {'com.oppo.camera', 'com.oplus.camera', 'com.realme.camera'}}
    parts = {}
    identities = set()
    for path in paths:
        apk = APK(str(path))
        require(apk.package in allowed[kind], 'Unexpected package')
        certs = tuple(sorted(c.sha256 for c in apk.get_certificates()))
        require(certs, 'No signer certificate found')
        identities.add((apk.package, apk.get_androidversion_code(), certs))
        split = apk.get_attribute_value('manifest', 'split') or 'base'
        require(split not in parts, 'Duplicate split')
        parts[split] = path
        if split == 'base':
            base = apk
    require('base' in parts and len(identities) == 1, 'Missing base or mixed identity')
    sdk = int(base.get_min_sdk_version() or 1)
    for tag in ('uses-library', 'uses-native-library'):
        for node in base.get_android_manifest_xml().iter(tag):
            ns = '{http://schemas.android.com/apk/res/android}'
            state = 'optional' if node.get(ns + 'required') == 'false' else 'required'
            print(tag, state, node.get(ns + 'name'))
    print(base.package, base.get_androidversion_name(), 'minSdk', sdk, 'APKs', len(parts))
    require(sdk <= api, f'Package requires API {sdk}, target API {api}')
    if kind == 'dialer':
        require('android.telecom.InCallService' in
                [x.get('{http://schemas.android.com/apk/res/android}name')
                 for x in base.get_android_manifest_xml().iter('action')],
                'InCallService action missing')
    print('Static checks passed. Signature validity and runtime behavior still need device tests.')
    return [parts.pop('base'), *parts.values()]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('kind', choices=['dialer', 'camera', 'modem'])
    parser.add_argument('source', type=Path)
    parser.add_argument('--api', type=int, choices=range(30, 38), default=30,
                        help='Target platform SDK for static checks (default 30)')
    parser.add_argument('--install', action='store_true', help='Install app over ADB on the selected API')
    args = parser.parse_args()
    if args.kind == 'modem':
        require(not args.install, 'Modem inspection is read-only')
        return inspect_modem(args.source)
    with tempfile.TemporaryDirectory() as tmp:
        paths = inspect_app(args.kind, stage(args.source, Path(tmp)), args.api)
        if args.install:
            sdk = subprocess.check_output(['adb', 'shell', 'getprop', 'ro.build.version.sdk'],
                                          text=True).strip()
            require(sdk == str(args.api), 'Connected device API differs from selected target')
            cmd = 'install' if len(paths) == 1 else 'install-multiple'
            subprocess.run(['adb', cmd, *paths], check=True)


if __name__ == '__main__':
    try:
        main()
    except (ValueError, zipfile.BadZipFile) as exc:
        raise SystemExit(f'Blocked: {exc}')
