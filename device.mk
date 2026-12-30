PRODUCT_SHIPPING_API_LEVEL := 30
PRODUCT_USE_DYNAMIC_PARTITIONS := true
PRODUCT_CHARACTERISTICS := phone
$(call inherit-product, device/realme/RMX3241/generated/hardware.mk)
$(call inherit-product, vendor/alps/RMX3241/RMX3241-vendor.mk)
