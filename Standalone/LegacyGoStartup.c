#include <stdlib.h>
#include <stdio.h>
#include <stdint.h>
#include <limits.h>
#include <pthread.h>
#include <crt_externs.h>
#include <mach-o/dyld.h>
/* The existing ARM Go port deliberately defers runtime init until UIKit is ready. */
extern void _gonative_ios_arm_start(int argc, char **argv);
static pthread_once_t legacy_go_once = PTHREAD_ONCE_INIT;
static char legacy_go_path[PATH_MAX];
static char legacy_go_apple[PATH_MAX+32];
static char **legacy_go_vector;
static void legacy_go_boot(void) {
    char ***ep = _NSGetEnviron();
    char **env = ep ? *ep : NULL;
    size_t n = 0;
    if (env) while (env[n]) n++;
    if (n > SIZE_MAX / sizeof(char *) - 5) abort();
    uint32_t size = sizeof(legacy_go_path);
    if (_NSGetExecutablePath(legacy_go_path, &size) != 0) abort();
    if (snprintf(legacy_go_apple, sizeof(legacy_go_apple),
                 "executable_path=%s", legacy_go_path) < 0) abort();
    char **v = calloc(n+5, sizeof(char *));
    if (!v) abort();
    v[0] = legacy_go_path;
    for (size_t i=0; i<n; i++) v[2+i]=env[i];
    v[3+n]=legacy_go_apple;
    legacy_go_vector=v;
    _gonative_ios_arm_start(1, legacy_go_vector);
}
void legacy_go_start(void) {
    if (pthread_once(&legacy_go_once, legacy_go_boot) != 0) abort();
}
