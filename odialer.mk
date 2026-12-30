# Only import the private profile for this exact platform version.
_rmx_profile := vendor/realme/RMX3241/odialer/api-$(PLATFORM_SDK_VERSION)/modules.mk
ifneq ($(wildcard $(_rmx_profile)),)
  RMX_ODIALER_MODULE :=
  RMX_ODIALER_MIN_SDK :=
  RMX_ODIALER_DEPS :=
  include $(_rmx_profile)
  ifneq ($(words $(RMX_ODIALER_MODULE)),1)
    $(error Expected one ODialer module in $(_rmx_profile))
  endif
  ifneq ($(words $(RMX_ODIALER_MIN_SDK)),1)
    $(error Expected numeric ODialer minimum SDK in $(_rmx_profile))
  endif
  _rmx_levels := 1 2 3 4 5 6 7 8 9 10 11 12 13 14 15 16 17 18 19 20 21 22 23 24 25 26 27 28 29 30 31 32 33 34 35 36 37
  ifeq ($(filter 30 31 32 33 34 35 36 37,$(PLATFORM_SDK_VERSION)),)
    $(error Unreviewed ODialer platform API)
  endif
  ifeq ($(filter $(wordlist 1,$(PLATFORM_SDK_VERSION),$(_rmx_levels)),$(RMX_ODIALER_MIN_SDK)),)
    $(error ODialer minimum SDK incompatible with this ROM)
  endif
  PRODUCT_PACKAGES += $(RMX_ODIALER_MODULE) $(RMX_ODIALER_DEPS)
endif
