# LegacyGo

Go 1.27.4 host tools with iOS ARMv7 compatibility overlays and Mach-O linker support. `legacy-go.py --help` describes offline c-archive compilation. Link the archive with `LegacyGoStartup.c`; call `legacy_go_start()` before invoking Go exports. One package directory; module dependencies and go:embed are not supported by this standalone helper. Host binaries and a compatible Apple SDK are required.
