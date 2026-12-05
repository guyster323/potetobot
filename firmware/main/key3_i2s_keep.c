#include "key3_i2s_keep.h"

size_t poteto_i2s_kept(int ok, int timeout, size_t got) {
    if (!ok && !timeout) {
        return 0;
    }
    return got & ~(size_t)1;
}
