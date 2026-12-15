# LegacyGo

A Go 1.27.4 toolchain for compiling Go code into native ARMv7 iOS applications. LegacyGo restores the legacy iOS target with compiler/linker support and runtime compatibility overlays. It is useful for adding networking, protocol implementations or other Go-based libraries to applications for older Apple devices.

## Features

- macOS ARM64 and x86_64 host compiler packages.
- ARMv7 iOS c-archive builds for linking with Objective-C, Swift, C and other native code.
- Legacy clock, runtime, signal handling and Mach-O/PIE compatibility.
- Integration with [LegacyXcode](https://github.com/zirk-a/LegacyXcode), plus an explicit standalone build helper.

## Downloads

| Package | Purpose |
| --- | --- |
| [macOS ARM64](https://github.com/zirk-a/LegacyGo/releases/download/v0.1/LegacyGo-0.1-macos-arm64.tar.gz) | Apple Silicon host |
| [macOS x86_64](https://github.com/zirk-a/LegacyGo/releases/download/v0.1/LegacyGo-0.1-macos-x86_64.tar.gz) | Intel host |
| [Source archive](https://github.com/zirk-a/LegacyGo/releases/download/v0.1/LegacyGo-0.1-sources.tar.gz) | Compatibility overlays and helper sources |

## Use with LegacyXcode

Download the package for your Mac and place the compressed archive with the other [LegacyXcode packages](https://github.com/zirk-a/LegacyXcode#install). Select Go in the installer. Create a Legacy Go or Legacy Full Stack project and add your `.go` sources to the target. Building the Legacy Build scheme compiles Go into a static archive and links it into the IPA.

## Standalone use

Extract the host archive, use a matching Apple SDK and invoke the packaged `legacy-go.py` helper with the package layout, sources and output location. See [Standalone/](Standalone/) and `legacy-go.py --help`. Link the resulting archive with `LegacyGoStartup.c` and call `legacy_go_start()` before using the exported Go functions.

## Compatibility and limitations

The primary target is ARMv7 iOS 5–10, with experimental iOS 4.1 compatibility through LegacyXcode. The ARMv7 runtime uses cooperative preemption and a compatible clock implementation. The standalone helper accepts sources from one package directory; module dependencies and `go:embed` are not supported by that helper. More complex libraries require their own dependency build configuration. Host packages are available for Apple Silicon and Intel Macs. Host validation to date covers Apple Silicon only.

## Related projects

| Project | Purpose |
| --- | --- |
| [LegacyXcode](https://github.com/zirk-a/LegacyXcode) | Xcode integration, project templates and application packaging |
| [LegacySwift](https://github.com/zirk-a/LegacySwift) | Swift runtime and compatibility linkers |
| [LegacyGo](https://github.com/zirk-a/LegacyGo) | Go compiler and ARMv7 runtime |
| [LegacyRust](https://github.com/zirk-a/LegacyRust) | Rust compiler and ARMv7 target |
| [LegacyWasm](https://github.com/zirk-a/LegacyWasm) | WAMR and CyberKit embedded runtimes |

## Credits and licenses

See [THIRD-PARTY-NOTICES.md](THIRD-PARTY-NOTICES.md) and the `licenses/` directory for upstream components and their respective licenses. Apple SDKs and tools must be obtained separately through legitimate installations.

Based on the Go project. Upstream copyright and license notices are preserved.
