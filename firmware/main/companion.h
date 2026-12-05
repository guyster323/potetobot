#ifndef POTETO_COMPANION_H
#define POTETO_COMPANION_H

#include <stddef.h>
#include <stdint.h>

/* One held utterance, 16 kHz mono s16. 1920000 bytes is 60.0 s.
   The bytes live on the heap (PSRAM on the device), not in the app image.
   Zero the struct before the first init. Bytes that fit stay stored.
   A sample past this cap sets overflow and is not stored. That is a cut,
   not a drop: release still ends the kept prefix. Exact fill is not a cut. */
#define POTETO_VOICE_MAX 1920000
/* 20 ms at 16 kHz mono s16. 640 bytes is 32000 bytes/s. */
#define POTETO_AUD_CHUNK 640
#define POTETO_FACE_MAX 16
/* 32 Hangul syllables, the short bubble. The full answer stays on the PC. */
#define POTETO_BUBBLE_KEEP 96

typedef struct poteto_companion {
    int seen;
    int level;
    int overflow;
    char expression[POTETO_FACE_MAX];
    char bubble[POTETO_BUBBLE_KEEP];
    int bubble_set;
    /* 1 only when the last accepted cue stored a new history line.
       Idle keeps bubble_set and the answer text and leaves this 0. */
    int bubble_note;
    uint8_t *voice;
    size_t voice_cap;
    size_t voice_len;
    /* voice_utt is the KEY3 press that owns the screen. presses stops at 2. */
    unsigned voice_utt;
    unsigned presses;
} poteto_companion;

/* The struct must already be zeroed on the first call. Later calls keep voice. */
void poteto_companion_init(poteto_companion *st);

/* level 0 is held. Samples append only while held.
   Press selects listening and clears the capture.
   Release selects thinking and copies the capture to uplink.
   uplink_len is 0 unless this call released a non-empty capture.
   Returns 1 when the expression changed. */
int poteto_companion_button(poteto_companion *st, int level, const uint8_t *samples, size_t sample_len,
                            uint8_t *uplink, size_t uplink_cap, size_t *uplink_len);

/* "CUE v1 <utt> prepare|idle|error" and "CUE v1 <utt> speak <text>"
   change the face only when <utt> is the current KEY3 press.
   Untagged "CUE v1 prepare|idle|error|speak <text>" still applies
   before a second press, including a sim that has not seen KEY3.
   A well-formed cue for another press returns 1 and changes nothing.
   Returns 0 when the face changes, -1 when the line is not a cue.
   An accepted idle keeps bubble_set and the answer text. */
int poteto_companion_cue(poteto_companion *st, const char *line);

/* Same cue rules. *append is 1 only when this accepted speak or error
   stored a new history line. Idle, prepare, a late cue, and a bad line
   report 0. append may be NULL. */
int poteto_companion_apply(poteto_companion *st, const char *line, int *append);

/* "MIC v1 <hex>\n". Empty input is not a voice line.
   The device uplink is AUD v1, not this one-line form. */
int poteto_voice_format(const uint8_t *data, size_t len, char *line, size_t line_cap);
int poteto_voice_parse(const char *line, uint8_t *data, size_t cap, size_t *len);

/* AUD v1 <utt> <seq> <len> <hex>\n
   AUD v1 <utt> cut\n
   AUD v1 <utt> end <total> <count>\n
   AUD v1 <utt> drop <reason>\n
   len is even and at most POTETO_AUD_CHUNK. total is at most POTETO_VOICE_MAX.
   cut is one non-fatal line before end when samples were refused.
   A host that only understands end still sees a valid end. */
int poteto_aud_chunk(unsigned utt, unsigned seq, const uint8_t *data, size_t len, char *line, size_t line_cap);
int poteto_aud_cut(unsigned utt, char *line, size_t line_cap);
int poteto_aud_end(unsigned utt, size_t total, unsigned count, char *line, size_t line_cap);
int poteto_aud_drop(unsigned utt, const char *reason, char *line, size_t line_cap);

/* Queue AUD for one capture. codec_open and i2s_open are 1 only when that
   open succeeded. *reason_io may already be queue, repress, or overflow.
   A new fault is letters only, so the host can read the drop:
   codec, closed, empty, overflow, odd, queue, repress.
   "i2s" is not a reason: the digit never becomes a line.
   closing is 0 while KEY3 is held: only full chunks are queued.
   closing is 1 after release: the tail, one cut when overflow kept bytes,
   then end. A full line queue is backpressure, not a drop.
   *emitted and *seq are bytes and frames already queued.
   *cut_sent is 1 after the cut line is queued. *done is 1 after end or drop.
   fn returns 0 when the line is queued.
   Returns 0 on AUD end, 1 on drop, 2 when the caller should retry. */
int poteto_uplink_finish(poteto_companion *board, unsigned utt, int codec_open, int i2s_open,
                         const char **reason_io, size_t *emitted, unsigned *seq,
                         int closing, int *cut_sent, int *done,
                         int (*fn)(const char *line, void *ctx), void *ctx);

poteto_companion *poteto_companion_board(void);

#endif
