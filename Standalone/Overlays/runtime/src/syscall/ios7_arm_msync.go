//go:build darwin && arm

package syscall

import (
    "internal/abi"
    "unsafe"
)

// Go 1.27 expects this private Darwin syscall entry point.
// Preserve the existing Darwin semantics, using the ARM32 ABI0 trampoline.
func msync(b []byte, flags int) (err error) {
    var p unsafe.Pointer
    if len(b) > 0 {
        p = unsafe.Pointer(&b[0])
    } else {
        p = unsafe.Pointer(&_zero)
    }
    _, _, e1 := syscall(abi.FuncPCABI0(libc_msync_trampoline), uintptr(p), uintptr(len(b)), uintptr(flags))
    if e1 != 0 {
        err = errnoErr(e1)
    }
    return
}

func libc_msync_trampoline()

//go:cgo_import_dynamic libc_msync msync "/usr/lib/libSystem.B.dylib"
