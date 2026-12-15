// Copyright 2009 The Go Authors. All rights reserved.
// Use of this source code is governed by a BSD-style
// license that can be found in the LICENSE file.

//go:build unix

#include "libcgo.h"
#include "libcgo_unix.h"
#if defined(__APPLE__) && defined(__arm__)
#include <limits.h>
#include <pthread.h>
#endif

// Platform-specific hooks.
#if defined(__APPLE__) && defined(__arm__)
static void gonative_ios_arm_inittls(void **tlsg, void **tlsbase);
void (*x_cgo_inittls)(void **tlsg, void **tlsbase) = gonative_ios_arm_inittls;
#else
void (*x_cgo_inittls)(void **tlsg, void **tlsbase) __attribute__((weak));
#endif
void (*x_cgo_threadentry_platform)(void) __attribute__((weak));

static void (*setg_gcc)(void*);

// _cgo_set_stacklo sets g->stacklo based on the stack size.
// This is common code called from x_cgo_init, which is itself
// called by rt0_go in the runtime package.
static void
_cgo_set_stacklo(G *g)
{
	uintptr bounds[2];

	x_cgo_getstackbound(bounds);

	g->stacklo = bounds[0];

	// Sanity check the results now, rather than getting a
	// morestack on g0 crash.
	if (g->stacklo >= g->stackhi) {
		fprintf(stderr, "runtime/cgo: bad stack bounds: lo=%p hi=%p\n", (void*)(g->stacklo), (void*)(g->stackhi));
		abort();
	}
}

void
x_cgo_init(G *g, void (*setg)(void*), void **tlsg, void **tlsbase)
{
	setg_gcc = setg;
	_cgo_set_stacklo(g);

	if (x_cgo_inittls) {
		x_cgo_inittls(tlsg, tlsbase);
	}
}

void*
threadentry(void *v)
{
	ThreadStart ts;

	ts = *(ThreadStart*)v;
	_cgo_tsan_acquire();
	free(v);
	_cgo_tsan_release();

	if (x_cgo_threadentry_platform != NULL) {
		x_cgo_threadentry_platform();
	}

	crosscall1(ts.fn, setg_gcc, ts.g);
	return NULL;
}

#if defined(__APPLE__) && defined(__arm__)
/* Darwin/ARMv7 TLS was supported in go1.14.15, gcc_darwin_arm.c.
 * Preserve the Go 1.27 ABI: x_cgo_init, generic threading and callbacks stay intact.
 * Initialize runtime.tls_g as a per-thread slot offset from the CP15 TLS base.
 */
static void gonative_ios_arm_inittls(void **tlsg, void **tlsbase) {
    pthread_key_t key;
    int i, e;
    const uintptr sentinel = (uintptr)0xe696c4f4U;
    void **base = (void **)((uintptr)tlsbase & ~(uintptr)3U);
    if (tlsg == NULL || base == NULL) {
        fprintf(stderr, "runtime/cgo: Darwin ARMv7 TLS addresses missing\n");
        abort();
    }
    e = pthread_key_create(&key, NULL);
    if (e != 0 || pthread_setspecific(key, (void *)sentinel) != 0) {
        fprintf(stderr, "runtime/cgo: Darwin ARMv7 pthread TLS allocation failed\n");
        abort();
    }
    for (i = 0; i < PTHREAD_KEYS_MAX; ++i) {
        if (base[i] == (void *)sentinel) {
            *tlsg = (void *)((uintptr)i * sizeof(void *));
            (void)pthread_setspecific(key, NULL);
            /* Keep the key reserved for the process lifetime, as Go 1.14 did. */
            return;
        }
    }
    fprintf(stderr, "runtime/cgo: Darwin ARMv7 pthread key not found in TLS base\n");
    abort();
}
#endif

#if defined(__APPLE__) && defined(__arm__)
/* iOS 5 ARMv7 libSystem syscall ABI shim.
 * Compatible with runtime.libcCallInfo in sys_darwin.go.
 * This keeps the upstream 0..9-argument libc interface and delegates
 * larger call counts to the untouched original assembly handler.
 */
#include <stdint.h>
#include <errno.h>
typedef struct {
    uintptr_t fn;
    uintptr_t n;
    uintptr_t args;
    uintptr_t r1;
    uintptr_t r2;
} gonative_libcall_info;
__attribute__((visibility("default"),used))
int32_t gonative_ios5_syscallN_bridge(gonative_libcall_info *p) {
    /* The Go cgo toolchain enforces -Wdeclaration-after-statement as an error.
     * Declare all locals at the start of the function (C90 declaration order),
     * including v and ret, BEFORE any conditional statements. */
    uintptr_t *v;
    uint64_t ret;
    if (!p || !p->fn || (p->n && !p->args) || p->n > 9) {
        errno=EINVAL;
        return EINVAL;
    }
    v=(uintptr_t *)p->args;
    ret=0;
    errno=0;
    switch (p->n) {
        case 0: ret=((uint64_t (*)(void))p->fn)(); break;
        case 1: ret=((uint64_t (*)(uintptr_t))p->fn)(v[0]); break;
        case 2: ret=((uint64_t (*)(uintptr_t,uintptr_t))p->fn)(v[0], v[1]); break;
        case 3: ret=((uint64_t (*)(uintptr_t,uintptr_t,uintptr_t))p->fn)(v[0], v[1], v[2]); break;
        case 4: ret=((uint64_t (*)(uintptr_t,uintptr_t,uintptr_t,uintptr_t))p->fn)(v[0], v[1], v[2], v[3]); break;
        case 5: ret=((uint64_t (*)(uintptr_t,uintptr_t,uintptr_t,uintptr_t,uintptr_t))p->fn)(v[0], v[1], v[2], v[3], v[4]); break;
        case 6: ret=((uint64_t (*)(uintptr_t,uintptr_t,uintptr_t,uintptr_t,uintptr_t,uintptr_t))p->fn)(v[0], v[1], v[2], v[3], v[4], v[5]); break;
        case 7: ret=((uint64_t (*)(uintptr_t,uintptr_t,uintptr_t,uintptr_t,uintptr_t,uintptr_t,uintptr_t))p->fn)(v[0], v[1], v[2], v[3], v[4], v[5], v[6]); break;
        case 8: ret=((uint64_t (*)(uintptr_t,uintptr_t,uintptr_t,uintptr_t,uintptr_t,uintptr_t,uintptr_t,uintptr_t))p->fn)(v[0], v[1], v[2], v[3], v[4], v[5], v[6], v[7]); break;
        case 9: ret=((uint64_t (*)(uintptr_t,uintptr_t,uintptr_t,uintptr_t,uintptr_t,uintptr_t,uintptr_t,uintptr_t,uintptr_t))p->fn)(v[0], v[1], v[2], v[3], v[4], v[5], v[6], v[7], v[8]); break;
        default: errno=EINVAL; return EINVAL;
    }
    p->r1=(uintptr_t)(uint32_t)ret;
    p->r2=(uintptr_t)(uint32_t)(ret >> 32);
    return (int32_t)errno;
}
#endif
