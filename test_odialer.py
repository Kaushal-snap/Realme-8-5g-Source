"""Exercise product selection using isolated Make fixtures, without OEM APKs."""
from pathlib import Path
import subprocess
import tempfile


def run(root, api, expected):
    result = subprocess.run(
        ['make', '--no-print-directory', '-s', '-f', 'fixture.mk', f'PLATFORM_SDK_VERSION={api}'],
        cwd=root, capture_output=True, text=True)
    if expected is None:
        if not result.returncode or 'incompatible' not in result.stderr:
            raise RuntimeError(f'Expected minimum SDK rejection at {api}')
    elif result.returncode or result.stdout.split() != expected:
        raise RuntimeError(f'API {api}: {result.stdout} {result.stderr}')


with tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp)
    (root / 'odialer.mk').write_bytes(Path(__file__).with_name('odialer.mk').read_bytes())
    (root / 'fixture.mk').write_text(
        'PRODUCT_PACKAGES := Dialer\nPRODUCT_SHIPPING_API_LEVEL := 30\n'
        'include odialer.mk\nall:\n\t@echo $(PRODUCT_PACKAGES)\n')
    for api in range(30, 38):
        run(root, api, ['Dialer'])
        profile = root / f'vendor/realme/RMX3241/odialer/api-{api}/modules.mk'
        profile.parent.mkdir(parents=True)
        profile.write_text(f'RMX_ODIALER_MODULE := TestApp{api}\n'
                           f'RMX_ODIALER_MIN_SDK := {api + 1}\n')
        run(root, api, None)
        profile.write_text(f'RMX_ODIALER_MODULE := TestApp{api}\n'
                           f'RMX_ODIALER_MIN_SDK := {api}\n'
                           f'RMX_ODIALER_DEPS := TestLib{api} TestService{api}\n')
    for api in range(30, 38):
        run(root, api, ['Dialer', f'TestApp{api}', f'TestLib{api}', f'TestService{api}'])
    print('ODialer product selection: 24 Make fixture checks passed, APIs 30-37')
