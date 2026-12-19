#include <unistd.h>
#include <cstdio>
__attribute__((constructor)) static void loaded() {
    std::fprintf(stderr, "CK2_PROBE_LOADED pid=%d\n", getpid());
}
