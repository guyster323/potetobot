#include "destination.h"
#include <string.h>

int poteto_decide_submission(poteto_destination *out) {
    if (out == NULL) {
        return 0;
    }
    memset(out, 0, sizeof(*out));
    out->status = POTETO_DEST_STATUS_NOT_SENT;
    return 0;
}
