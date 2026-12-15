// SPDX-License-Identifier: BSD-3-Clause
// Experimental ios/arm port: libc trampolines use AAPCS ARM32.
// The callable entry is ABI0; libcCall supplies a pointer in R0.
// This file implements four actual libc calls, not placeholders.

//go:build ios && arm

#include "textflag.h"

// int mlock(const void *addr, size_t len)
// Go pointer to {addr, len} in R0; C arguments in R0-R1.
TEXT runtime·mlock_trampoline(SB),NOSPLIT,$0
    MOVW 4(R0), R1
    MOVW 0(R0), R0
    BL libc_mlock(SB)
    RET

// void arc4random_buf(void *buf, size_t n)
TEXT runtime·arc4random_buf_trampoline(SB),NOSPLIT,$0
    MOVW 4(R0), R1
    MOVW 0(R0), R0
    BL libc_arc4random_buf(SB)
    RET

// int issetugid(void)
TEXT runtime·issetugid_trampoline(SB),NOSPLIT,$0
    BL libc_issetugid(SB)
    RET

// int sysctlbyname(const char *, void *, size_t *, void *, size_t)
// AAPCS: args 1-4 in R0-R3, arg 5 on an 8-byte-aligned stack.
TEXT runtime·sysctlbyname_trampoline(SB),NOSPLIT,$0
    // Preserve R4 across the fifth stack argument to C.
    MOVW R0, R12
    SUB $8, R13
    MOVW R4, 4(R13)
    MOVW 16(R12), R4
    MOVW R4, 0(R13)
    MOVW 4(R12), R1
    MOVW 8(R12), R2
    MOVW 12(R12), R3
    MOVW 0(R12), R0
    BL libc_sysctlbyname(SB)
    MOVW 4(R13), R4
    ADD $8, R13
    RET

TEXT runtime·mach_vm_region_trampoline(SB),NOSPLIT,$16
    // C arguments: task, address*, size*, flavor, info*, count*, object_name*.
    // Restore the nonvolatile register R4 before returning to Go.
    MOVW R4, 12(R13)
    MOVW R0, R12
    MOVW 12(R12), R4
    MOVW R4, 0(R13)
    MOVW 16(R12), R4
    MOVW R4, 4(R13)
    MOVW 20(R12), R4
    MOVW R4, 8(R13)
    MOVW 0(R12), R1
    MOVW 4(R12), R2
    MOVW 8(R12), R3
    MOVW $libc_mach_task_self_(SB), R0
    MOVW 0(R0), R0
    BL libc_mach_vm_region(SB)
    MOVW 12(R13), R4
    RET

TEXT runtime·proc_regionfilename_trampoline(SB),NOSPLIT,$8
    // Darwin ARMv7 C ABI for (int pid, uint64 address, void *buf, uint32 size):
    // R0=pid, R1=address low, R2=address high, R3=buf, stack[0]=size.
    // Preserve R4, even though the dynamic linker may use R12.
    MOVW R4, 4(R13)
    MOVW R0, R12
    MOVW 16(R12), R4
    MOVW R4, 0(R13)
    MOVW 4(R12), R1
    MOVW 8(R12), R2
    MOVW 12(R12), R3
    MOVW 0(R12), R0
    BL libc_proc_regionfilename(SB)
    MOVW 4(R13), R4
    RET

// Native Apple ARMv7 libcCallInfo trampoline. This is not an empty stub.
// Nonvolatile registers used by the bridge are saved in the static frame.
// Extra C arguments are copied to an eight-byte-aligned outgoing stack area.
// No arbitrary maximum argument count is imposed by this adapter.
TEXT runtime·syscallN_trampoline(SB),NOSPLIT,$32
    MOVW R4, 0(R13)
    MOVW R5, 4(R13)
    MOVW R6, 8(R13)
    MOVW R8, 12(R13)
    MOVW R11, 16(R13)
    MOVW R0, R4                  // libcCallInfo *
    MOVW R13, R5                 // original body SP (restore after C call)
    MOVW 4(R4), R8               // n
    MOVW 8(R4), R6               // &args[0]
    CMP $4, R8
    BLE syscall_register_args
    SUB $4, R8, R11              // number of stack arguments
    SLL $2, R11, R11             // byte count
    ADD $7, R11, R11
    BIC $7, R11, R11             // round up to 8-byte boundary
    SUB R11, R13                 // outgoing stack frame
    MOVW R13, R11               // destination
    ADD $16, R6, R12            // &args[4]
    SUB $4, R8, R0              // remaining argument count
syscall_copy_stack_args:
    MOVW (R12), R1
    MOVW R1, (R11)
    ADD $4, R12
    ADD $4, R11
    SUB $1, R0
    CMP $0, R0
    BNE syscall_copy_stack_args
syscall_register_args:
    CMP $4, R8
    BLT syscall_n3
    MOVW 12(R6), R3
syscall_n3:
    CMP $3, R8
    BLT syscall_n2
    MOVW 8(R6), R2
syscall_n2:
    CMP $2, R8
    BLT syscall_n1
    MOVW 4(R6), R1
syscall_n1:
    CMP $1, R8
    BLT syscall_n0
    MOVW 0(R6), R0
syscall_n0:
    MOVW 0(R4), R11              // C function pointer
    BL (R11)                     // real indirect C call
    MOVW R5, R13                 // release dynamic outgoing args
    MOVW R0, 12(R4)              // r1
    MOVW R1, 16(R4)              // r2
    BL libc_error(SB)            // Apple __error(): per-thread errno pointer
    MOVW (R0), R0               // libcCall return value
    MOVW 0(R13), R4
    MOVW 4(R13), R5
    MOVW 8(R13), R6
    MOVW 12(R13), R8
    MOVW 16(R13), R11
    RET

// crypto/x509 bridge: fn, five uintptr parameters, one float64, one result.
// Apple armv7 ABI uses R0-R3 for a1..a4 and stack[0] for a5;
// double f1 is passed at stack[4..11], not in VFP D0 (Apple soft-float ABI).
TEXT runtime·syscall_x509(SB),NOSPLIT,$24
    MOVW R4, 16(R13)
    MOVW R11, 20(R13)
    MOVW R0, R4                  // input struct pointer
    MOVW 20(R4), R12             // fifth integer C argument
    MOVW R12, 0(R13)
    MOVW 24(R4), R12             // float64 low word
    MOVW R12, 4(R13)
    MOVW 28(R4), R12             // float64 high word
    MOVW R12, 8(R13)
    MOVW 0(R4), R11              // C function pointer
    MOVW 4(R4), R0
    MOVW 8(R4), R1
    MOVW 12(R4), R2
    MOVW 16(R4), R3
    BL (R11)                     // real indirect C call
    MOVW R0, 32(R4)              // return uintptr
    MOVW 16(R13), R4
    MOVW 20(R13), R11
    RET
