PRODUCT_SHIPPING_API_LEVEL := 30
PRODUCT_USE_DYNAMIC_PARTITIONS := true
PRODUCT_CHARACTERISTICS := phone
$(call inherit-product, device/realme/RMX3241/generated/hardware.mk)
$(call inherit-product, vendor/alps/RMX3241/RMX3241-vendor.mk)
PRODUCT_COPY_FILES += \
    frameworks/native/data/etc/android.hardware.camera.front.xml:$(TARGET_COPY_OUT_VENDOR)/etc/permissions/android.hardware.camera.front.xml

# Select optional OEM modules using the ROM API, never the device launch API.
include device/realme/RMX3241/odialer.mk
