/* the Go Darwin directory reader opens fresh directory
 * descriptors. iOS 5 has opendir, but not fdopendir. Reopen only an
 * identity-verified directory at offset zero, transferring ownership on
 * success. Refuse cases we cannot emulate without losing semantics.
 */
#define _DARWIN_C_SOURCE 1
#include <sys/types.h>
#include <sys/stat.h>
#include <sys/param.h>
#include <dirent.h>
#include <fcntl.h>
#include <unistd.h>
#include <errno.h>
#include <string.h>
#ifndef WX_DIRECTORY_TEST
#ifndef F_GETPATH
#error Darwin F_GETPATH is required
#endif
static int wx_path(int fd, char *path, size_t capacity) {
    (void)capacity;
    return fcntl(fd, F_GETPATH, path);
}
DIR *wx_DIRECTORY_fdopendir(int fd) __asm__("_fdopendir");
#else
static int wx_path(int fd, char *path, size_t capacity);
#endif
__attribute__((visibility("hidden"), used, noinline))
DIR *wx_DIRECTORY_fdopendir(int fd) {
    struct stat original, reopened;
    char path[MAXPATHLEN];
    DIR *d;
    int saved, dir_fd;
    off_t offset;
    if (fstat(fd, &original) < 0) return NULL;
    if (!S_ISDIR(original.st_mode)) { errno = ENOTDIR; return NULL; }
    offset = lseek(fd, 0, SEEK_CUR);
    if (offset < 0) return NULL;
    if (offset != 0) { errno = ENOTSUP; return NULL; }
    memset(path, 0, sizeof(path));
    if (wx_path(fd, path, sizeof(path)) < 0) return NULL;
    if (path[0] != '/' || !memchr(path, '\0', sizeof(path))) {
        errno = EINVAL; return NULL;
    }
    d = opendir(path);
    if (!d) return NULL;
    dir_fd = dirfd(d);
    if (dir_fd < 0 || fstat(dir_fd, &reopened) < 0) {
        saved = errno; closedir(d); errno = saved; return NULL;
    }
    if (!S_ISDIR(reopened.st_mode) || original.st_dev != reopened.st_dev ||
            original.st_ino != reopened.st_ino) {
        closedir(d); errno = ESTALE; return NULL;
    }
    /* The caller transfers ownership of fd on success. Never retry close
     * on EINTR, since the descriptor may already have been released. */
    close(fd);
    return d;
}


