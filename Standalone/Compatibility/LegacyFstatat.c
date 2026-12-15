/* LegacyGo ARMv7 compatibility. Descriptor-relative lookup must not be
 * implemented via a reconstructed pathname or process-wide chdir.
 * Darwin's per-thread working directory is confined to a disposable pthread.
 */
#define _DARWIN_C_SOURCE 1
#include <sys/types.h>
#include <sys/stat.h>
#include <fcntl.h>
#include <unistd.h>
#include <pthread.h>
#include <signal.h>
#include <dlfcn.h>
#include <errno.h>
#include <stddef.h>
#include <stdlib.h>
#include <string.h>
#ifdef __APPLE__
_Static_assert(AT_FDCWD == -2, "Go Darwin AT_FDCWD ABI");
_Static_assert(AT_SYMLINK_NOFOLLOW == 0x20, "Go Darwin flag ABI");
#if defined(__arm__) && !defined(__aarch64__)
_Static_assert(sizeof(struct stat) == 108, "Go ARMv7 Stat_t ABI size");
_Static_assert(offsetof(struct stat, st_ino) == 8, "Go ARMv7 inode ABI");
_Static_assert(offsetof(struct stat, st_size) == 60, "Go ARMv7 file size ABI");
#endif
#endif
struct lookup {
    int fd, flags, result, error;
    int (*thread_fchdir)(int);
    char *path;
    struct stat value;
};
static int lookup_stat(const char *path, struct stat *out, int flags) {
    return flags == AT_SYMLINK_NOFOLLOW ? lstat(path, out) : stat(path, out);
}
static void *lookup_worker(void *arg) {
    struct lookup *q = arg;
    sigset_t all;
    sigfillset(&all);
    int e = pthread_sigmask(SIG_BLOCK, &all, NULL);
    q->result = -1;
    if (e) q->error = e;
    else {
        int rc = q->thread_fchdir(q->fd);
        if (rc != 0) q->error = rc < 0 ? errno : rc;
        else {
            q->result = lookup_stat(q->path, &q->value, q->flags);
            q->error = q->result < 0 ? errno : 0;
        }
    }
    close(q->fd);
    /* The worker exits with its private cwd. No process cwd is modified. */
    return NULL;
}
#ifdef __APPLE__
int legacy_go_fstatat(int fd, const char *path, struct stat *out, int flags) __asm__("_fstatat");
#endif
__attribute__((visibility("hidden"),used,noinline))
int legacy_go_fstatat(int fd, const char *path, struct stat *out, int flags) {
    if (flags != 0 && flags != AT_SYMLINK_NOFOLLOW) { errno = EINVAL; return -1; }
    if (!path || !out) { errno = EFAULT; return -1; }
    if (!path[0]) { errno = ENOENT; return -1; }
    if (path[0] == '/' || fd == AT_FDCWD) return lookup_stat(path, out, flags);
    int duplicate = dup(fd);
    if (duplicate < 0) return -1;
    struct stat dir;
    if (fstat(duplicate, &dir) < 0) { int e = errno; close(duplicate); errno = e; return -1; }
    if (!S_ISDIR(dir.st_mode)) { close(duplicate); errno = ENOTDIR; return -1; }
    /* Resolve the native per-thread primitive, never use process-wide fchdir. */
    int (*setdir)(int) = (int (*)(int))dlsym(RTLD_DEFAULT, "__pthread_fchdir");
    if (!setdir) setdir = (int (*)(int))dlsym(RTLD_DEFAULT, "pthread_fchdir_np");
    if (!setdir) { close(duplicate); errno = ENOSYS; return -1; }
    struct lookup *q = calloc(1, sizeof(*q));
    if (!q) { int e = errno; close(duplicate); errno = e; return -1; }
    q->path = strdup(path);
    if (!q->path) { int e = errno; free(q); close(duplicate); errno = e; return -1; }
    q->fd = duplicate; q->flags = flags; q->thread_fchdir = setdir;
    pthread_t thread;
    int oldcancel, e = pthread_setcancelstate(PTHREAD_CANCEL_DISABLE, &oldcancel);
    if (e) { free(q->path); free(q); close(duplicate); errno = e; return -1; }
    e = pthread_create(&thread, NULL, lookup_worker, q);
    if (e) {
        close(duplicate); free(q->path); free(q);
        pthread_setcancelstate(oldcancel, NULL); errno = e; return -1;
    }
    e = pthread_join(thread, NULL);
    if (e) {
        /* An unexpected failed join cannot justify freeing live worker memory. */
        pthread_setcancelstate(oldcancel, NULL); errno = e; return -1;
    }
    int result = q->result, saved = q->error;
    if (result == 0) *out = q->value;
    free(q->path); free(q);
    pthread_setcancelstate(oldcancel, NULL);
    if (result < 0) errno = saved;
    return result;
}
