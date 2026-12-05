#ifndef POTETO_KEY3_I2S_KEEP_H
#define POTETO_KEY3_I2S_KEEP_H

#include <stddef.h>

/* ok: the driver filled the request.
   timeout: the driver copied a short buffer, then timed out.
   Those copied bytes are PCM. Any other result keeps nothing.
   An odd tail is not a PCM16 sample. */
size_t poteto_i2s_kept(int ok, int timeout, size_t got);

#endif
