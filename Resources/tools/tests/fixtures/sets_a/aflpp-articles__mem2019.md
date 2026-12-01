# AFL Reading Notes 2: Virgin Bits, Calibration and Queue Culling

Aug 26, 2019

## 0x00 Overview

This is the second part of my notes about AFL source code. Firstly I will discuss virgin bits, which is used to record bits in `trace_bits` of all executions that are never touched. (e.i. always 0) Secondly I will discuss calibration, which is called when a new test case is added to queue. Finally queue culling, which is used to choose the favored test cases in the queue to mutate and fuzz, will be discussed.

## 0x01 Virgin Bits

Such information is recorded in a global variable `u8 virgin_bits[MAP_SIZE]`, which has same size as `trace_bits` shared memory. Initially all of its bits are `1`. Bit 1 suggests that corresponding bits in `trace_bits` is always 0 in all past execution; bit 0 suggests that corresponding bits in `trace_bits` is sometimes set to 1 in one or more previous execution(s).

### `has_new_bits`

This function is used to update `virgin_bits` and return the state about the new coverage.

``` c
/* Check if the current execution path brings anything new to the table.
   Update virgin bits to reflect the finds. Returns 1 if the only change is
   the hit-count for a particular tuple; 2 if there are new tuples seen.
   Updates the map, so subsequent calls will always return 0.

   This function is called after every exec() on a fairly large buffer, so
   it needs to be fast. We do this in 32-bit and 64-bit flavors. */

static inline u8 has_new_bits(u8* virgin_map) {

#ifdef __x86_64__ // use 64-bit pointer in 64-bit OS

  u64* current = (u64*)trace_bits;
  u64* virgin  = (u64*)virgin_map;

  u32  i = (MAP_SIZE >> 3); // number of iteration

#else

  u32* current = (u32*)trace_bits;
  u32* virgin  = (u32*)virgin_map;

  u32  i = (MAP_SIZE >> 2);

#endif /* ^__x86_64__ */

  u8   ret = 0;

  while (i--) {

    /* Optimize for (*current & *virgin) == 0 - i.e., no bits in current bitmap
       that have not been already cleared from the virgin map - since this will
       almost always be the case. */
    // `unlikely` and `likely` are simply compiler hints
    // so we can ignore it
    if (unlikely(*current) && unlikely(*current & *virgin)) {
    // non-zero (*current) means corresponding path is hitted
    // non-zero (*current & *virgin)
    // means there is an untouched bit being touched now
      if (likely(ret < 2)) {
      // try to update ret only if ret can be a higher value
      // if ret == 2, we don't want ret to be reassigned to 1
        u8* cur = (u8*)current;
        u8* vir = (u8*)virgin;

        /* Looks like we have not found any new bytes yet; see if any non-zero
           bytes in current[] are pristine in virgin[]. */

#ifdef __x86_64__

        if ((cur[0] && vir[0] == 0xff) || (cur[1] && vir[1] == 0xff) ||
            (cur[2] && vir[2] == 0xff) || (cur[3] && vir[3] == 0xff) ||
            (cur[4] && vir[4] == 0xff) || (cur[5] && vir[5] == 0xff) ||
            (cur[6] && vir[6] == 0xff) || (cur[7] && vir[7] == 0xff)) ret = 2;
        // if there is a untouched byte being touched now
        // it will mean there is a new path being covered
        else ret = 1;
        // otherwise, the changes are hit counts only
#else

        if ((cur[0] && vir[0] == 0xff) || (cur[1] && vir[1] == 0xff) ||
            (cur[2] && vir[2] == 0xff) || (cur[3] && vir[3] == 0xff)) ret = 2;
        else ret = 1;

#endif /* ^__x86_64__ */

      }

      *virgin &= ~*current;
      // clear bits in virgin where corresponding bits in *current is 1
    }

    current++;
    virgin++;

  }

  if (ret && virgin_map == virgin_bits) bitmap_changed = 1;

  return ret;

}
```

## 0x03 Queue Culling

As the fuzzing goes, total number of test cases in the queue increases. However, in order to hit all paths being covered in these queue, only a subset of these test cases are needed. By culling the queue, AFL tries choose the optimal such subset that the file execution time and file size are minimized.

There is a global variable `struct queue_entry* top_rated[MAP_SIZE]`, which is used to record the optimal test case that is able to cover a particular path (e.i. the index of the array). This `top_rated` is updated by function `update_bitmap_score`.

After this operation, `favored` fields of some element of `queue` will be set to represent the subset. Here the subset selection is sequential and done in a for loop, but maybe random selection is a better approach so that equal chance will be given to every element in the `queue` regardless their order in the `queue`.
