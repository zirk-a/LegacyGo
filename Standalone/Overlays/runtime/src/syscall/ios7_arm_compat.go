// Copyright 2026. Darwin ARM32 compatibility additions.
//go:build darwin && arm

package syscall

import (
    "internal/abi"
    "unsafe"
)

// The Go 1.27 Darwin generator derives this from C.PATH_MAX (0x400).
// This is a Darwin filesystem constant, not an ARM64 structure layout.
const pathMax = 0x400

// Current syscall_bsd.go uses this internal wrapper for Getwd.
// getcwd is present in libSystem on historical Darwin/iOS.
func getcwd(buf []byte) (n int, err error) {
    var p unsafe.Pointer
    if len(buf) != 0 { p = unsafe.Pointer(&buf[0]) } else { p = unsafe.Pointer(&_zero) }
    r0, _, e1 := syscall(abi.FuncPCABI0(libc_getcwd_trampoline), uintptr(p), uintptr(len(buf)), 0)
    n = int(r0)
    if e1 != 0 { err = errnoErr(e1) }
    return
}
func libc_getcwd_trampoline()
//go:cgo_import_dynamic libc_getcwd getcwd "/usr/lib/libSystem.B.dylib"

// Go 1.14 ARM32 Darwin returns ENOSYS for utimensat, allowing the
// existing Go 1.27 UtimesNano -> utimes compatibility fallback.
// Do not hard-link a potentially unavailable iOS 7 utimensat symbol.
func utimensat(dirfd int, path string, times *[2]Timespec, flag int) error {
    return ENOSYS
}

// Go 1.27 exec_libc2.go requires this symbol; the historic ARM32 generated
// bindings did not declare it because Ptrace returned ENOTSUP on iOS.
func libc_ptrace_trampoline()
//go:cgo_import_dynamic libc_ptrace ptrace "/usr/lib/libSystem.B.dylib"
