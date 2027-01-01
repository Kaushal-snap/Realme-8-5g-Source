# Realme 8 5G • RMX3241 • Android 11

Experimental LineageOS 18.1 device tree for MT6833. **Do not flash.**
The current target is a repeatable host check. A complete ROM has not been built.
Use the standalone repository at `device/realme/RMX3241`.

## Reproduce the host check

Use Linux, Python 3.12, curl, GNU Make and at least 4 GiB of free scratch space.
Start in a fresh directory. Clone the device tree using the command below. An existing
LineageOS 18.1 tree already supplies frameworks/native, so skip the archive step there.

```sh
set -eu
git clone -b lineage-18.1 https://github.com/Kaushal-snap/Realme-8-5g-Source.git device/realme/RMX3241
mkdir -p frameworks/native
curl -fLSs https://codeload.github.com/LineageOS/android_frameworks_native/tar.gz/af2023f0bd5690feac6cfc8bcc08179a8021ce60 -o native.tar.gz
echo '497c473b59eeceac347fa188fd8dbb56e23d44ecc0cde24bf3e6c27e23688aea  native.tar.gz' | sha256sum -c -
tar -xzf native.tar.gz -C frameworks/native --strip-components=1 --wildcards '*/data/etc/*'
python3 device/realme/RMX3241/prepare.py --install
make -f device/realme/RMX3241/check.mk boot-test
```

Without --install, preparation checks the archives in temporary storage.
For a second checkout, reuse downloads with --cache /absolute/path/to/inputs.
Installation requires empty destinations. It creates generated/ and
vendor/alps/RMX3241. Keep both local. Review third-party init files, executables
and module definitions before a platform build. Do not publish proprietary blobs.
SHA-256 identifies the downloaded bytes. It cannot establish OEM authenticity.

## Source review

- [Device configuration](https://github.com/autoandroida/device_alps_RMX3241/tree/54ee5ed8b9b4bb92f18094a3fba7e8b826b902f1) and [vendor files](https://github.com/autoandroida/vendor_alps_RMX3241/tree/99ea8bd2ba356c73ac4cc720f81a3e80f88fd7a4) have matching January 2022 build labels. Android 11 vendor properties indicate MT6833 and patch 2022-01-05. India OTA revision remains unknown.
- [TeamWin](https://github.com/TeamWin/android_device_realme_RMX3241/tree/2865b4f0c0dfb8918c67e05f0095148bcd5269e8) supplies the reference kernel, DTB and provisional geometry. Its recovery configuration is not imported. The gzip kernel contains Linux 4.14.186+, CONFIG_MACH_MT6833=y, CONFIG_MODVERSIONS=y and CONFIG_MODULE_SIG_FORCE=y.
- [OEM kernel](https://github.com/realme-kernel-opensource/realme_8-5G_Narzo30-5G_8S-5G-AndroidR-kernel-source/tree/82cb353ec6c4106d24b226d779278497f2b02989) provides oppo6833_defconfig for comparison. [OEM vendor source](https://github.com/realme-kernel-opensource/realme_8-5G_Narzo30-5G_8S-5G-AndroidR-vendor-source/tree/ae96d15c3199ad6be26f7fbd7181ab79215550f6) is a module source reference. The current check uses a prebuilt kernel.
- sources.json pins the eight preparation inputs. Original upstream licenses apply. Do not change a hash until the corresponding upstream revision and contents are reviewed.

## Before a ROM build

1. Obtain a matching full India Android 11 package. Compare unpacked boot header, DTB, DTBO, fstab, AVB descriptors and lpdump output. Define super groups only after accounting for ODM and OEM partitions.
2. Resolve the missing iwpriv utility if required. Verify Vulkan feature levels and radio modules against the same firmware. Preserve signature enforcement, SELinux enforcing, thermal and charging controls. No modem changes.
3. Review HAL module declarations, VINTF and SELinux policy. Validate with a complete LineageOS 18.1 source sync. Intended target is lineage_RMX3241-userdebug. Run m nothing before attempting m bacon. The host check does not run Soong or compile platform code.
4. Verify the 449/449 radio CRC requirement separately from hardware tests. Require owner approval and a tested recovery path before phone testing.

Report failures with the source revision, command and first error. Keep changes scoped to one subsystem per commit and preserve upstream attribution.

## Validation status

| Check | Result |
| --- | --- |
| Local host preparation | PASS, eight input hashes and 18 XML files |
| Local Make source inventory | PASS, 3,472 copy rules and zero missing sources |
| Full India firmware and partition layout | Pending verification |
| Android build, module compatibility and phone testing | Untested |

The GitHub Actions host check runs on main pushes and manual dispatch.
For review, keep one functional change per commit. Submit source files only.
Exclude generated directories, firmware images, backups, credentials, logs and device identifiers.

## Android 11 partition evidence

The January 2022 vendor fstab mounts ext4 metadata during first-stage init.
F2FS userdata uses file-based encryption with keys under /metadata/vold.
The device and vendor fstab files match byte for byte. They name system,
vendor and product as logical mounts. The [TeamWin recovery configuration](https://github.com/TeamWin/android_device_realme_RMX3241/blob/2865b4f0c0dfb8918c67e05f0095148bcd5269e8/BoardConfig.mk)
also lists ODM. Mount entries alone cannot establish the exact super layout.
Keep group sizes and membership pending a matching India firmware lpdump.

The boot-test target downloads two SHA-256 pinned LineageOS 18.1 tools,
builds a temporary v2 container using a dummy ramdisk and compares the
unpacked kernel, DTB and ramdisk byte for byte. The container is discarded.
This test cannot confirm stock offsets, real ramdisk size, AVB signatures,
ROM compilation or bootability. No flashable image is produced.

## Vendor input review

The pinned upstream package list treated eight archive fragments as APKs,
creating duplicate Settings, SystemUI and OppoEngineerCamera imports.
Preparation drops those imports and matching package entries. LineageOS
supplies Settings and SystemUI. The OEM engineering camera is excluded.
The check validates ZIP integrity and manifest presence for 49 remaining
APKs and checks 90 names within the generated vendor namespace. Cross-tree
module collisions and runtime compatibility still need a platform build.

The inventory decreased from 3,605 to 3,471 copy rules because 134 recovery
ramdisk files targeted a directory inside the Android system image.
Preparation excludes those copies. The front camera rule brings the count to 3,472.
For an existing checkout, use a fresh workspace to regenerate both trees.

### Platform package selection

The preparation step omits 20 stock system_ext APK imports while retaining
their Make package requests. Eighteen names appear in PRODUCT_PACKAGES in the
pinned Android R base, media and handheld product files. Two more, Stk and
NfcNci, have Android app definitions in their respective platform projects.
The explicit list in prepare.py must match the overlap before installation.
This is a static comparison. It does not evaluate Make conditions, confirm
the final Soong provider or establish NFC hardware support.

Use a fresh tree when updating from an earlier preparation. Existing generated
files are never replaced automatically. Only the APK inputs and product
definitions listed in sources.json are checked for this overlap.

## Camera, ODialer and modem inputs

### RMX3241 camera

The Android 11 vendor service references ICameraProvider 2.6 and internal/0.
The device manifest now declares that instance. Preparation checks the
64-bit HAL, service and init file and corrects the malformed XML declaration
for the com.oppo.camera.unit.sdk library. The product advertises a front camera.
These are static checks. Validate service registration, SELinux, camera IDs,
photo capture, recording, switching and flash on hardware. The OEM camera
APK is not included. App compatibility may require other OEM framework APIs.

### Optional local app testing

Keep all APKs, split directories and firmware outside the repository. Use
Python 3.12 in a virtual environment. The app checker uses Androguard 4.1.4.
Use original trusted packages for this device. A matching signer certificate
across splits does not prove that an APK signature is valid.

```sh
python3 -m pip install androguard==4.1.4
python3 oem_inputs.py dialer /path/to/dialer-split-directory
python3 oem_inputs.py camera /path/to/stock-camera.apk
```

These commands inspect files offline. A single APK, a directory of matching
APKs or a ZIP containing one matching split set is accepted. Select splits
for this device before use. To request a normal Android installation, append
--install to an app command with one authorized API 30 test phone attached.
Android verifies packages at installation. The tool does not replace system
apps, assign roles, grant privileged permissions or change firmware. Keep the
Lineage dialer available while testing incoming and outgoing calls.
ODialer 13.3.4 requires API 31. An Android 11 build needs a compatible app
and working framework dependencies. A lower manifest minimum alone does not
provide those dependencies. OEM recording services are not included.

### Modem compatibility

```sh
python3 oem_inputs.py modem /path/to/md1img.img
```

The modem command reads the MT6833 header and reports build markers and a
local SHA-256. It never installs anything. A build date or NR15 string does
not establish the Realme UI release or prove 5G operation. Keep the stock
modem. Check exact firmware provenance, vendor RIL and IMS compatibility,
carrier registration, calls and data before considering a modem change.

### Selecting ODialer at ROM build time

The optional product include uses PLATFORM_SDK_VERSION. Keep the original
shipping API at 30. Each ROM port needs its own device, kernel, VINTF and
SELinux validation before the selector can be used in a real build.
Only the Android 11 device configuration is under development here.

For a local Android 13 build, for example, first check the exact split set:

```sh
python3 oem_inputs.py dialer /path/to/one/split-set --api 33
```

Define your signed app and any reviewed libraries or services as Android
build modules in the local ROM checkout. Register their namespace if needed.
Use the real module names in
`vendor/realme/RMX3241/odialer/api-33/modules.mk`. Example names below
are placeholders. The minimum SDK must come from the base APK manifest.

```makefile
RMX_ODIALER_MODULE := LocalODialer
RMX_ODIALER_MIN_SDK := 31
RMX_ODIALER_DEPS := LocalReviewedLibrary
```

Leave RMX_ODIALER_DEPS empty when the platform supplies everything needed.
Do not list shared library identifiers unless they are also valid build
module names. No profile is selected by default. A missing profile leaves
the platform Dialer in place. A selected profile with an incompatible
minimum SDK stops Make. The selector does not grant privileges, replace
the default phone role, or obtain proprietary files.

ODialer 13.3.4 lists org.apache.http.legacy, com.oplus.statistics,
androidx.window.extensions and androidx.window.sidecar as optional.
Android R base_system.mk already requests org.apache.http.legacy.
OEM telephony classes and services may still be needed at runtime.
Do not transplant a newer framework or radio stack into the vendor image.

Run `python3 test_odialer.py` to exercise API 30–37 selection with synthetic
module names. This does not compile those platforms or test ODialer calls.

## Testing the newer KL-Kernel on the Android 11 host tools

The ROM still uses the Android 11 reference 4.14.186+ pair. The optional
test takes the [F.11 KL-Kernel release image](https://github.com/Kaushal-snap/KL-Kernel-Realme-8-5G/releases/tag/v1.0-img-rc1)
as a read-only input. Keep it outside the checkout. Run from the prepared
Android workspace root.

```sh
make -f device/realme/RMX3241/check.mk boot-test
make -f device/realme/RMX3241/check.mk kl419-test KL_BOOT=/absolute/path/to/kl.img
```

The second test pins the public image SHA-256, compares Android R load
addresses and checks 23 built-in kernel options. The 4.19.236 image contains
a single-entry Android DT table. The 4.14 reference uses a raw flattened
device tree. Each test preserves its original format. Both use a disposable
dummy ramdisk, compare unpacked bytes, and discard the temporary image.

Do not flash the F.11 image on RUI 2. The F.11 ramdisk is excluded from
the test. The Android 11 vendor archive contains no kernel modules even
though the diagnostic connectivity init script references them. Before
enabling 4.19 for an actual ROM, verify matched DTBO and board revisions,
the signed modules and all 449 radio CRCs, vendor interfaces, SELinux,
encryption and phone behavior. A packaging pass alone confirms none of these.
