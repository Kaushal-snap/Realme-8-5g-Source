# Host-only structural test, run from the Android workspace root.
LOCAL_DIR := device/realme/RMX3241
TARGET_COPY_OUT_VENDOR := vendor
inherit-product = $(if $(filter device/% vendor/alps/%,$(1)),$(eval include $(1)))
include $(LOCAL_DIR)/AndroidProducts.mk
include $(PRODUCT_MAKEFILES)
include $(LOCAL_DIR)/BoardConfig.mk
sources := $(foreach item,$(PRODUCT_COPY_FILES),$(firstword $(subst :, ,$(item))))
required := $(sources) $(TARGET_PREBUILT_KERNEL) $(BOARD_PREBUILT_DTBIMAGE_DIR)/mt6833.dtb $(DEVICE_MANIFEST_FILE) $(DEVICE_MATRIX_FILE) $(DEVICE_FRAMEWORK_COMPATIBILITY_MATRIX_FILE)
absent := $(filter-out $(wildcard $(required)),$(required))
check:
	@test -z "$(filter %/md1img.img %/md1img.bin %/md1img,$(sources))"
	@python3 -m py_compile $(LOCAL_DIR)/oem_inputs.py
	@python3 $(LOCAL_DIR)/test_odialer.py
	@test "$(PRODUCT_NAME)" = lineage_RMX3241
	@test "$(TARGET_BOARD_PLATFORM)" = mt6833
	@test "$(BOARD_AVB_ENABLE)" = true
	@test "$(words $(sources))" -eq 3472
	@echo "Copy rules $(words $(sources)), missing $(words $(absent))"
	$(if $(absent),$(error Missing $(wordlist 1,5,$(absent))))

.PHONY: check boot-test
boot-test: check
	@test "$(BOARD_USES_METADATA_PARTITION)" = true
	@python3 $(LOCAL_DIR)/boot_test.py $(TARGET_RECOVERY_FSTAB) \
	    $(BOARD_BOOTIMAGE_PARTITION_SIZE) $(BOARD_BOOTIMG_HEADER_VERSION) \
	    --kernel $(TARGET_PREBUILT_KERNEL) --dtb $(BOARD_PREBUILT_DTBIMAGE_DIR)/mt6833.dtb \
	    --base $(BOARD_KERNEL_BASE) --pagesize $(BOARD_KERNEL_PAGESIZE) \
	    --cmdline "$(BOARD_KERNEL_CMDLINE)" $(BOARD_MKBOOTIMG_ARGS)

.PHONY: kl419-test
kl419-test:
	@test -n "$(KL_BOOT)" || { echo 'Set KL_BOOT to the pinned F.11 release image'; exit 1; }
	@RMX3241_KL_TEST_IMAGE="$(KL_BOOT)" $(MAKE) -f $(LOCAL_DIR)/check.mk boot-test
