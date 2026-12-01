# KLEE

## 18.1 Installation

KLEE building from source is tricky.

There are packages for Fedora, FreeBSD, Nix, but not Ubuntu: <https://repology.org/project/klee/versions>.

Easiest way to use KLEE is to install Nix and run it there: <https://klee-se.org/nix/>.

Or use docker and then to run KLEE docker image[^1]. To copy files to/from docker, use the “docker cp” command.

## 18.2 Unit test: HTML/CSS color

The most popular ways to represent HTML/CSS color is by English name (e.g., “red”) and by 6-digit hexadecimal number (e.g., “#0077CC”).

There is a third, less popular way: if each byte in hexadecimal number has two doubling digits, it can be abbreviated, thus, “#0077CC” can be written just as “#07C”.

Let’s write a function that identify a way of color encoding. 1) color name (if possible, first priority); 2) 3-digit hexadecimal form (if possible, second priority);

3. or as 6-digit hexadecimal form (as a last resort).

```c
#include <string.h>
#include <stdio.h>
#include <stdint.h>
#include <assert.h>

#include "klee.h"

int HTML_color(uint8_t R, uint8_t G, uint8_t B)
{
    if (R==0 && G==0 && B==0) // "black"
        return 1;

    if (R==0xFF && G==0 && B==0) // "red"
        return 2;
    if (R==0x0 && G==0xFF && B==0) // "green"
        return 3;

    if (R==0 && G==0 && B==0xFF) // "blue"
        return 4;

    // abbreviated hexadecimal
        // like "#123"
    if ((R>>4)==(R&0xF) && (G>>4)==(G&0xF) && (B>>4)==(B&0xF))
        return 5;

    // last resort
        // like "#123456"
    return 6;
};

int main()
{
    uint8_t R, G, B;
    klee_make_symbolic (&R, sizeof R, "R");
    klee_make_symbolic (&G, sizeof R, "G");
    klee_make_symbolic (&B, sizeof R, "B");

        // without passing return value out of main(), KLEE wouldn'twork correctly
        // perhaps, this is how we show that the return value is usedsomehow
        // instead of dangling as void
    return HTML_color(R, G, B);
};
```

There are 6 possible paths in function, and let’s see, if KLEE could find them all? It’s indeed so:

```
% clang -emit-llvm -c -g -O0 -Xclang -disable-O0-optnone-I /tmp/klee_src/include/klee/ color.c

% klee --libc=uclibc --optimize color.bc
...
KLEE: done: total instructions = 12232
KLEE: done: completed paths = 8
KLEE: done: partially completed paths = 0
KLEE: done: generated tests = 8
...
```

So there are 8 paths:

```
% ls klee-last
assembly.ll
info
messages.txt
run.istats
run.stats
solver-queries.smt2
test000001.ktest
test000002.ktest
test000003.ktest
test000004.ktest
test000005.ktest
test000006.ktest
test000007.ktest
test000008.ktest
warnings.txt
```

Let’s list all 8 test cases:

```
% ktest-tool klee-last/test000001.ktest | grep hex
object 0: hex : 0x00
object 1: hex : 0x00
object 2: hex : 0x00
% ktest-tool klee-last/test000002.ktest | grep hex
object 0: hex : 0xff
object 1: hex : 0x00
object 2: hex : 0x00
% ktest-tool klee-last/test000003.ktest | grep hex
object 0: hex : 0x00
object 1: hex : 0xff
object 2: hex : 0x00
% ktest-tool klee-last/test000004.ktest | grep hex
object 0: hex : 0x00
object 1: hex : 0x00
object 2: hex : 0xff
% ktest-tool klee-last/test000005.ktest | grep hex
object 0: hex : 0x01
object 1: hex : 0x01
object 2: hex : 0x01
% ktest-tool klee-last/test000006.ktest | grep hex
object 0: hex : 0x00
object 1: hex : 0x00
object 2: hex : 0x01
% ktest-tool klee-last/test000007.ktest | grep hex
object 0: hex : 0x00
object 1: hex : 0x01
object 2: hex : 0x00
% ktest-tool klee-last/test000008.ktest | grep hex
object 0: hex : 0x11
object 1: hex : 0x00
object 2: hex : 0x00
```

1st test for black, 2nd/3rd/4th tests — red/green/blue.

5th/6th/7th tests — full 6-nibble hex code.

8th test — abbreviated 3-nibble hex code.

The test set could be a bit shorter (6 against 8), but this is not bad too.

## 18.3 Unit test: strcmp() function

The standard `strcmp()` function from C library can return 0, -1 or 1, depending of comparison result.

Here is my own implementation of `strcmp()`:

```c
#include "klee.h"

int my_strcmp(const char *s1, const char *s2)
{
    int ret = 0;

    while (1)
     {
        ret = *(unsigned char *) s1 - *(unsigned char *) s2;
        if (ret!=0)
            break;
        if ((*s1==0) || (*s2)==0)
            break;
        s1++;
        s2++;
     };

    if (ret < 0)
     {
        return -1;
    } else if (ret > 0)
     {
        return 1;
     }

    return 0;
}

int main()
{
    char input1[2];
    char input2[2];

    klee_make_symbolic(input1, sizeof input1, "input1");
    klee_make_symbolic(input2, sizeof input2, "input2");

    klee_assume((input1[0]>='a') && (input1[0]<='z'));
    klee_assume((input2[0]>='a') && (input2[0]<='z'));

    klee_assume(input1[1]==0);
    klee_assume(input2[1]==0);

        // without passing return value out of main(), KLEEwouldn't work correctly
        // perhaps, this is how we show that the return valueis used somehow
        // instead of dangling as void
    return my_strcmp (input1, input2);
};
```

Let’s find out, if KLEE is capable of finding all three paths? I intentionally made things simpler for KLEE by limiting input arrays to two 2 bytes or to 1 character + terminal zero byte.

```
% clang -emit-llvm -c -g -O0 -Xclang -disable-O0-optnone
```

```
       \
        -I /tmp/klee_src/include/klee/ strcmp.c

% klee --libc=uclibc --optimize strcmp.bc
KLEE: done: completed paths = 3
KLEE: done: partially completed paths = 0
KLEE: done: generated tests = 3

% ls klee-last
assembly.ll
info
messages.txt
run.istats
run.stats
test000001.ktest
test000002.ktest
test000003.ktest
warnings.txt
```

These are the input values for each path inside of my implementation of

```
strcmp():

% ktest-tool klee-last/test000001.ktest | grep data
object 0: data: b'a\x00'
object 1: data: b'c\x00'

% ktest-tool klee-last/test000002.ktest | grep data
object 0: data: b'a\x00'
object 1: data: b'a\x00'

% ktest-tool klee-last/test000003.ktest | grep data
object 0: data: b'c\x00'
object 1: data: b'a\x00'
```

1st is if first argument (“a”) is lesser than the second (“c”), 2nd is if they are equal (“a” and “a”), 3rd is fi first argument (“c”) is greater than the second (“a”).

Using these 3 test cases, we’ve got full coverage of our (toy) implementation of `strcmp()`.

## 18.4 UNIX date/time

UNIX date/time is a number of seconds that have elapsed since 1-Jan-1970 00:00 UTC. C/C++ gmtime() function is used to decode this value into human-readable date/time.

Here is a piece of code I’ve copypasted from some ancient version of Minix OS[^2] and reworked slightly:

<https://smt.st/current_tree/KLEE/klee_time1.c> Let’s try it[^3].

```
% clang -emit-llvm -c -g -O0 -Xclang -disable-O0-optnone-I /tmp/klee_src/include/klee/ klee_time1.c

...

% time klee --libc=uclibc --optimize klee_time1.bc
KLEE: ERROR: klee_time1.c:89: external call withsymbolic argument: printf
KLEE: NOTE: now ignoring this error at this location
KLEE: ERROR: klee_time1.c:86: ASSERTION FAIL: 0
KLEE: NOTE: now ignoring this error at this location

KLEE: done: total instructions = 68809
KLEE: done: completed paths = 0
KLEE: done: partially completed paths = 1635
KLEE: done: generated tests = 2

real    1m42.781s
user    1m32.635s
...
```

Wow, assert() at line 86 has been triggered, why? Let’s see a value of UNIX time which triggers it:

```
% ls klee-last
assembly.ll
info
messages.txt
run.istats
run.stats
solver-queries.smt2
test000001.exec.err
test000001.kquery
test000001.ktest
test000002.assert.err
test000002.kquery
test000002.ktest
warnings.txt

% ktest-tool klee-last/test000002.ktest | grep uint
object 0: uint: 978243712
```

Let’s decode this value using UNIX date utility:

```
% date -u --date='@978243712'
Sun Dec 31 06:21:52 AM UTC 2000
```

After my investigation, I’ve found that `month` variable can hold incorrect value of 12 (while 11 is maximal, for December), because LEAPYEAR() macro must receive year number as 2000, not as 100.

Correct fix would be moving year substraction expression down:

```
% diff -u klee_time1.c klee_time1_fixed.c
--- klee_time1.c        2023-12-04 18:25:34.077200826
```

 `+0200 +++ klee_time1_fixed.c 2023-12-04 18:48:28.352408590` ⤦

 `+0200`

```c
@@ -57,8 +57,6 @@
                 year++;
         }

-       year = year - YEAR0;
-
        int month = 0;

        while (dayno >= _ytab[LEAPYEAR(year)][month])
@@ -66,6 +64,8 @@
                dayno -= _ytab[LEAPYEAR(year)][month];
                 month++;
         }
+
+       year = year - YEAR0;
```

So I’ve introduced a bug during rewriting this function, and KLEE found it! Or was it bug in the original code?

Just interesting, what would be if I’ll replace switch() to array of strings, like it usually happens in concise C/C++ code?

```
% diff -u klee_time1.c klee_time2.c
--- klee_time1.c        2023-12-04 18:25:34.077200826
```

 `+0200 +++ klee_time2.c 2023-12-04 18:34:34.388646376` ⤦

 `+0200`

```
@@ -67,24 +67,7 @@
                 month++;
         }

-       char *s;
-       switch (month)
-        {
-               case 0: s="January"; break;
-               case 1: s="February"; break;
-               case 2: s="March"; break;
-               case 3: s="April"; break;
-               case 4: s="May"; break;
-               case 5: s="June"; break;
-               case 6: s="July"; break;
-               case 7: s="August"; break;
-               case 8: s="September"; break;
-               case 9: s="October"; break;
-               case 10: s="November"; break;
-               case 11: s="December"; break;
-               default:
-                        assert(0);
-        };
+        const char *s=_months[month];
```

KLEE detects attempt to read beyond array boundaries:

```
% time klee --libc=uclibc --optimize klee_time2.bc
...
KLEE: ERROR: klee_time2.c:72: external call withsymbolic argument: printf
KLEE: NOTE: now ignoring this error at this location
KLEE: ERROR: klee_time2.c:70: memory error: out of boundpointer
KLEE: NOTE: now ignoring this error at this location

KLEE: done: total instructions = 69094
KLEE: done: completed paths = 0
KLEE: done: partially completed paths = 1635
KLEE: done: generated tests = 2

real    1m44.795s
user    1m33.958s
...
```

This is the same UNIX time value we’ve already seen:

```
% ls klee-last | grep err
test000001.exec.err
test000002.ptr.err

% ktest-tool klee-last/test000002.ktest | grep uint
object 0: uint: 978243712
```

So, if this piece of code can be triggered on remote computer, with this input value (input of death), it’s possible to crash the process (with some luck, though).

OK, now I’m fixing a bug by moving year subtracting expression down, and let’s find, what UNIX time value corresponds to some fancy date like 2022-February-2?

```
 1  ...
 2
 3      while (dayno >= _ytab[LEAPYEAR(year)][month])
 4      {
 5          dayno -= _ytab[LEAPYEAR(year)][month];
 6          month++;
 7      }
 8      year = year - YEAR0;
 9
10      if (YEAR0+year==2022 && month==1 && dayno+1==22)
11          assert(0);
12  }

   % klee --libc=uclibc --optimize klee_time3.bc
    ...

   KLEE: ERROR: klee_time3.c:49: ASSERTION FAIL: 0
   KLEE: NOTE: now ignoring this error at this location

   KLEE: done: total instructions = 175170
   KLEE: done: completed paths = 1634
   KLEE: done: partially completed paths = 1
   KLEE: done: generated tests = 1635

    real    0m56.272s
    user    0m51.168s

   % ls klee-last | grep err
   test000569.assert.err

   % ktest-tool klee-last/test000569.ktest | grep uint
   object 0: uint: 1645488640

   % date -u --date='@1645488640'
    Tue Feb 22 00:10:40 UTC 2022
```

Success, but hours/minutes/seconds are seems random—they are random indeed, because KLEE satisfied all constraints we’ve put, nothing else. We didn’t ask it to set hours/minutes/seconds to zeroes.

Let’s add constraints to hours/minutes/seconds as well:

```
1          if (YEAR0+year==2022 && month==1 && dayno+1==22 &&hour==22 && minutes==22 && seconds==22)
2                  klee_assert(0);
```

Let’s run it and check …

```
% ls klee-last | grep err
test000578.assert.err
% ktest-tool klee-last/test000578.ktest | grep uint
object 0: uint: 1645568542

% date -u --date='@1645568542'
Tue Feb 22 22:22:22 UTC 2022
```

Now that is precise.

Yes, of course, C/C++ libraries has function(s) to encode human-readable date into UNIX time value, but what we’ve got here is KLEE working antipode of decoding function, inverse function in a way.

## 18.5 Inverse function for base64 decoder

It’s piece of cake for KLEE to reconstruct input base64 string given just base64 decoder code without corresponding encoder code. I’ve copypasted this piece of code from <http://www.opensource.apple.com/source/QuickTimeStreamingServer/QuickTimeStreamingServer-452/CommonUtilitiesLib/base64.c>.

We add constraints (lines 86, 87) so that output buffer must have byte values from 0 to 15. We also tell to KLEE that the Base64decode() function must return 16 (i.e., size of output buffer in bytes, line 84).

```
 1  #include <string.h>
 2  #include <stdint.h>
 3  #include <stdbool.h>
 4
 5  #include "klee.h"
 6
 7  // copypasted from http://www.opensource.apple.com/source/QuickTimeStreamingServer/QuickTimeStreamingServer-452/CommonUtilitiesLib/base64.c
 8
 9  static const unsigned char pr2six[256] =
10   {
11      /* ASCII table */
12      64, 64, 64, 64, 64, 64, 64, 64, 64, 64, 64, 64, 64, 64, 64, 64,
13      64, 64, 64, 64, 64, 64, 64, 64, 64, 64, 64, 64, 64, 64, 64, 64,
14      64, 64, 64, 64, 64, 64, 64, 64, 64, 64, 64, 62, 64, 64, 64, 63,
15      52, 53, 54, 55, 56, 57, 58, 59, 60, 61, 64, 64, 64, 64, 64, 64,
16      64,  0,  1,  2,  3,  4,  5,  6,  7,  8,  9, 10, 11, 12, 13, 14,
17      15, 16, 17, 18, 19, 20, 21, 22, 23, 24, 25, 64, 64, 64, 64, 64,
18      64, 26, 27, 28, 29, 30, 31, 32, 33, 34, 35, 36, 37, 38, 39, 40,
19      41, 42, 43, 44, 45, 46, 47, 48, 49, 50, 51, 64, 64, 64, 64, 64,
20      64, 64, 64, 64, 64, 64, 64, 64, 64, 64, 64, 64, 64, 64, 64, 64,
21      64, 64, 64, 64, 64, 64, 64, 64, 64, 64, 64, 64, 64, 64, 64, 64,
22      64, 64, 64, 64, 64, 64, 64, 64, 64, 64, 64, 64, 64, 64, 64, 64,
23      64, 64, 64, 64, 64, 64, 64, 64, 64, 64, 64, 64, 64, 64, 64, 64,
24      64, 64, 64, 64, 64, 64, 64, 64, 64, 64, 64, 64, 64, 64, 64, 64,
25      64, 64, 64, 64, 64, 64, 64, 64, 64, 64, 64, 64, 64, 64, 64, 64,
26      64, 64, 64, 64, 64, 64, 64, 64, 64, 64, 64, 64, 64, 64, 64, 64,
27      64, 64, 64, 64, 64, 64, 64, 64, 64, 64, 64, 64, 64, 64, 64, 64
28   };
29
30  int Base64decode(char *bufplain, const char *bufcoded)
31   {
32      int nbytesdecoded;
33      register const unsigned char *bufin;
34      register unsigned char *bufout;
35      register int nprbytes;
36
37      bufin = (const unsigned char *) bufcoded;
38      while (pr2six[*(bufin++)] <= 63);
39      nprbytes = (bufin - (const unsigned char *) bufcoded) - 1;
40      nbytesdecoded = ((nprbytes + 3) / 4) * 3;
42      bufout = (unsigned char *) bufplain;
43      bufin = (const unsigned char *) bufcoded;
44
45      while (nprbytes > 4) {
46           *(bufout++) =
47               (unsigned char) (pr2six[*bufin] << 2 | pr2six[bufin[1]] >> 4);
48           *(bufout++) =
49               (unsigned char) (pr2six[bufin[1]] << 4 | pr2six[bufin[2]] >> 2);
50           *(bufout++) =
51               (unsigned char) (pr2six[bufin[2]] << 6 | pr2six[bufin[3]]);
52           bufin += 4;
53           nprbytes -= 4;
54       }
55
56      /* Note: (nprbytes == 1) would be an error, so just ignore that case */
57      if (nprbytes > 1) {
58           *(bufout++) =
59               (unsigned char) (pr2six[*bufin] << 2 | pr2six[bufin[1]] >> 4);
60       }
61      if (nprbytes > 2) {
62           *(bufout++) =
63               (unsigned char) (pr2six[bufin[1]] << 4 | pr2six[bufin[2]] >> 2);
64       }
65      if (nprbytes > 3) {
66           *(bufout++) =
67               (unsigned char) (pr2six[bufin[2]] << 6 | pr2six[bufin[3]]);
68       }
69
70      *(bufout++) = '\0';
71      nbytesdecoded -= (4 - nprbytes) & 3;
72      return nbytesdecoded;
73   }
74
75  int main()
76   {
77      char input[32];
78      uint8_t output[16+1];
79
80      klee_make_symbolic(input, sizeof input, "input");
81
82      klee_assume(input[31]==0);
83
84      klee_assume (Base64decode(output, input)==16);
85
86      for (int i=0; i<16; i++)
87           klee_assume (output[i]==i);
88
89      klee_assert(0);
90
91      return 0;
92   }

    % clang -emit-llvm -c -g -O0 -Xclang -disable-O0-optnone -I /tmp/klee_src/include/klee/ klee_base64.c
     ...

    % klee --libc=uclibc --optimize --use-query-log=solver:smt2 klee_base64.bc
    KLEE: ERROR: klee_base64.c:84: invalid klee_assume call (provably false)
    KLEE: NOTE: now ignoring this error at this location
    KLEE: ERROR: klee_base64.c:89: ASSERTION FAIL: 0
    KLEE: NOTE: now ignoring this error at this location
    KLEE: ERROR: klee_base64.c:70: memory error: out of bound pointer
    KLEE: NOTE: now ignoring this error at this location
    KLEE: ERROR: klee_base64.c:66: memory error: out of bound pointer
    KLEE: NOTE: now ignoring this error at this location
    KLEE: ERROR: klee_base64.c:50: memory error: out of bound pointer
    KLEE: NOTE: now ignoring this error at this location

    KLEE: done: total instructions = 19251
    KLEE: done: completed paths = 0
    KLEE: done: partially completed paths = 32
    KLEE: done: generated tests = 5
     ...
```

We’re interesting in the second error, where `klee_assert()` has been triggered:

```
% ls klee-last | grep err
test000001.user.err
test000002.assert.err
test000003.ptr.err
test000004.ptr.err
test000005.ptr.err

% ktest-tool klee-last/test000002.ktest
ktest file : 'klee-last/test000002.ktest'
args       : ['klee_base64.bc']
num objects: 1
object 0: name: 'input'
object 0: size: 32
object 0: data: b'AAECAwQFBgcICQoLDA0OD+
  \x00\xff\xff\xff\xff\xff\xff\xff\xff\x00'
object 0: hex : 0x4141454341775146426763
  4943516f4c4441304f442b00ffffffffffffffff00
object 0: text: AAECAwQFBgcICQoLDA0OD+..........
```

This is indeed a real base64 string, terminated with the zero byte, just as it’s requested by C/C++ standards. The final zero byte at 31th byte (starting at zeroth byte) is our deed: so that KLEE would report lesser number of errors.

The base64 string is indeed correct:

```
% echo AAECAwQFBgcICQoLDA0OD+ | base64 -d | xxd -g 1
base64: invalid input
00000000: 00 01 02 03 04 05 06 07 08 09 0a 0b 0c 0d 0e 0f
```

base64 decoder Linux utility I’ve just run blaming for “invalid input”—it means the input string is not properly padded. Now let’s pad it manually, and decoder utility will no complain anymore:

```
% echo AAECAwQFBgcICQoLDA0OD+== | base64 -d | xxd -g 1
00000000: 00 01 02 03 04 05 06 07 08 09 0a 0b 0c 0d 0e 0f
```

The reason our generated base64 string is not padded is because base64 decoders are usually discards padding symbols (“=”) at the end. In other words, they are not require them, so is the case of our decoder. Hence, padding symbols are left unnoticed to KLEE.

So we again made antipode or inverse function of base64 decoder.

## 18.6 LZSS decompressor

I’ve googled for a very simple LZSS decompressor and landed at this page: <https://web.archive.org/web/20151202051931/http://www.opensource.apple.com/source/boot/boot-132/i386/boot2/lzss.c>

Let’s pretend, we’re looking at unknown compressing algorithm with no compressor available. Will it be possible to reconstruct a compressed piece of data so that decompressor would generate data we need?

This is my first experiment:

```c
// copypasted from https://web.archive.org/web/20151202051931/http://www.opensource.apple.com/source/boot/boot-132/i386/boot2/lzss.c

#include <string.h>
#include <stdint.h>
#include <stdbool.h>

#define N         4096  /* size of ring buffer - must be power of 2 */
#define F         18    /* upper limit for match_length */
#define THRESHOLD 2     /* encode string into position and length
                            if match_length is greater than this */
#define NIL       N     /* index for root of binary search trees */

int
decompress_lzss(uint8_t *dst, uint8_t *src, uint32_t srclen)
{
    /* ring buffer of size N, with extra F-1 bytes to aid string comparison */
    uint8_t *dststart = dst;
    uint8_t *srcend = src + srclen;
    int  i, j, k, r, c;
    unsigned int flags;
    uint8_t text_buf[N + F - 1];

    dst = dststart;
    srcend = src + srclen;
    for (i = 0; i < N - F; i++)
        text_buf[i] = ' ';
     r = N - F;
    flags = 0;
     for ( ; ; ) {
        if (((flags >>= 1) & 0x100) == 0) {
            if (src < srcend) c = *src++; else break;
            flags = c | 0xFF00;  /* uses higher byte cleverly */
        }   /* to count eight */
        if (flags & 1) {
            if (src < srcend) c = *src++; else break;
            *dst++ = c;
            text_buf[r++] = c;
            r &= (N - 1);
        } else {
            if (src < srcend) i = *src++; else break;
            if (src < srcend) j = *src++; else break;
            i |= ((j & 0xF0) << 4);
            j  =  (j & 0x0F) + THRESHOLD;
            for (k = 0; k <= j; k++) {
                c = text_buf[(i + k) & (N - 1)];
                *dst++ = c;
                text_buf[r++] = c;
                r &= (N - 1);
              }
         }
     }

    return dst - dststart;
}

// https://en.wikipedia.org/wiki/Buffalo_buffalo_Buffalo_buffalo_buffalo_buffalo_Buffalo_buffalo
#define PLAIN_TEXT "Buffalo buffalo Buffalo"
#define PLAIN_TEXT_LEN strlen(PLAIN_TEXT)

int main()
{
#define COMPRESSED_LEN 15
//#define COMPRESSED_LEN 14 -- fail
    uint8_t input[COMPRESSED_LEN];
    uint8_t plain[PLAIN_TEXT_LEN];
    uint32_t size=COMPRESSED_LEN;

    klee_make_symbolic(input, sizeof input, "input");

    decompress_lzss(plain, input, size);
    for (int i=0; i<PLAIN_TEXT_LEN; i++)
        klee_assume (plain[i]==PLAIN_TEXT[i]);

    klee_assert(0);

    return 0;
}
```

I decreased `COMPRESSED_LEN` gradually to check, whether KLEE would find compressed piece of data, and it did:

```
% clang -emit-llvm -c -g -O0 -Xclang -disable-O0-optnone \
        -I /tmp/klee_src/include/klee/ klee_lzss1.c
...

% time klee --libc=uclibc --optimize klee_lzss1.bc
KLEE: ERROR: klee_lzss1.c:73: invalid klee_assume call (provably false
```

 `)`

```
KLEE: NOTE: now ignoring this error at this location
KLEE: ERROR: klee_lzss1.c:46: memory error: out of bound pointer
KLEE: NOTE: now ignoring this error at this location
KLEE: ERROR: klee_lzss1.c:36: memory error: out of bound pointer
KLEE: NOTE: now ignoring this error at this location
KLEE: WARNING ONCE: skipping fork (memory cap exceeded)
KLEE: WARNING: killing 2660 states (over memory cap: 2110MB)
KLEE: WARNING ONCE: calling external: klee_assert(0) at klee_lzss1.c
```

 `:77 2`

```
KLEE: ERROR: klee_lzss1.c:75: failed external call: klee_assert
KLEE: NOTE: now ignoring this error at this location

KLEE: done: total instructions = 16853770
KLEE: done: completed paths = 0
KLEE: done: partially completed paths = 184070
KLEE: done: generated tests = 2664

real    6m31.177s
user    5m43.183s
sys     0m47.280s

% ls klee-last/*err*
klee-last/test000001.user.err
klee-last/test000002.ptr.err
klee-last/test000003.ptr.err
klee-last/test002664.external.err

% ktest-tool klee-last/test002664.ktest
ktest file : 'klee-last/test002664.ktest'
args       : ['klee_lzss1.bc']
num objects: 1
object 0: name: 'input'
object 0: size: 15
object 0: data: b'\xffBuffalo \tb\xef\xf4\xee\xf4'
object 0: hex : 0xff42756666616c6f200962eff4eef4
object 0: text: .Buffalo .b....
```

KLEE consumed ≈ 2GB of RAM and worked for ≈ 6 minutes (on AMD Ryzen 5 3600).

And here is it, a 15 bytes which, if decompressed by our copypasted algorithm, will result in desired plain text!

So how LZSS works? Without peeking into Wikipedia, we can say that: if LZSS compressor observes some data it already had, it replaces the data with a link to some place in past with size. If it observes something yet unseen, it puts data as is. This is theory. This is indeed what we’ve got. Desired text is three “Buffalo” words, the first and the last are equivalent, but the second is almost equivalent, differing with first by one character.

That’s what we see (better formatted C-string):

```
"\xff" "Buffalo " "\x09" "b" "\xef\xf4\xee\xf5"
```

Here is some control byte (0xff), “Buffalo” word is placed as is, then another control byte (0x09), then we see beginning of the second word (“b”) and more control bytes, perhaps, links to the beginning of the buffer. These are command to decompressor, like, in plain English, “copy data from the buffer we’ve already done, from that place to that place”, etc.

What we’ve got here is KLEE acting like a LZSS compressor – very slow, complex and expensive, but compressor.

Interesting, is it possible to meddle into this piece of compressed data? Out of whim, can we force KLEE to find a compressed data, where not just “b” character has been placed as is, but also the second character of the word, i.e., “bu”?

I’ve modified main() function by adding `klee_assume()`: now the 11th byte of input (compressed) data (right after “b” byte) must have “u”. I has no luck with 15 byte of compressed data, so I increased it to 16 bytes:

```c
int main()
{
#define COMPRESSED_LEN 16
    uint8_t input[COMPRESSED_LEN];
    uint8_t plain[PLAIN_TEXT_LEN];
    uint32_t size=COMPRESSED_LEN;

    klee_make_symbolic(input, sizeof input, "input");

    klee_assume(input[11]=='u');

    decompress_lzss(plain, input, size);

    for (int i=0; i<PLAIN_TEXT_LEN; i++)
            klee_assume (plain[i]==PLAIN_TEXT[i]);

    klee_assert(0);

    return 0;
}
```

…et voilà: KLEE found a compressed piece of data which satisfied our whimsical constraint:

```
% time klee --libc=uclibc --optimize klee_lzss2.bc
...
% ls klee-last/*err*
klee-last/test000001.user.err  klee-last/test000003.ptr.
```

 `err`

```
klee-last/test000002.ptr.err   klee-last/test002468.external.err

% ktest-tool klee-last/test002468.ktest
ktest file : 'klee-last/test002468.ktest'
args       : ['klee_lzss2.bc']
num objects: 1
object 0: name: 'input'
object 0: size: 16
object 0: data: b'\xffBuffalo \x13bu\xf0\xf2\xed\xf5'
object 0: hex : 0xff42756666616c6f20136275f0f2edf5
object 0: text: .Buffalo .bu....
```

So now we found a piece of compressed data where two strings are placed as is: “Buffalo” and “bu”.

Both pieces of compressed data, if feeded into our copypasted function, produce “Buffalo buffalo Buffalo” text string.

Please note, I still have no access to LZSS compressor code, and I didn’t get into LZSS decompressor details yet. (However, yes, it must be very simple.)

Unfortunately, things are not that cool: larger texts are out of reach for KLEE.

Nevertheless, it’s very impressive, taking into account the fact that we’re not getting into internals of this specific LZSS decompressor. Once more time, we’ve created antipode of decompressor, or inverse function.

Also, as it seems, KLEE isn’t very good so far with decompression algorithms (but who’s good then?).

## 18.7 strtodx() from RetroBSD

Just found this function in RetroBSD: <https://github.com/RetroBSD/retrobsd/blob/master/src/libc/stdlib/strtod.c>. It converts a string into floating point number for given radix.

<https://smt.st/current_tree/KLEE/strtodx.c> Interestingly, KLEE cannot handle floating-point arithmetic, but nevertheless, found something[^4]:

```
% clang -emit-llvm -c -g -O0 -Xclang -disable-O0-optnone-I /tmp/klee_src/include/klee/ strtodx.c

% time klee --libc=uclibc --optimize strtodx.bc

...

KLEE: ERROR: strtodx.c:204: memory error: out of boundpointer
KLEE: NOTE: now ignoring this error at this location
KLEE: done: total instructions = 303616
KLEE: done: completed paths = 2150
KLEE: done: partially completed paths = 1904
KLEE: done: generated tests = 2151

real    3m23.710s
user    2m48.737s

...

% ls klee-last | grep err
test000155.ptr.err

% ktest-tool klee-last/test000155.ktest | grep data
object 0: data: b'.0f-79\x00'
```

As it seems, the “.0f-79” string does out of bounds array access (read) at the line 204. During further investigation, I’ve found that `powersOf10[]` array is too short: 6th element (started at 0th) has been accessed. And here we see a part of array commented (line 81)! Probably someone’s mistake? Unfixed bug?

## 18.8 Simple expression evaluator (calculator)

I has been looking for simple expression evaluator (calculator in other words) which takes expression like “2+2” on input and gives answer. I’ve found one at <http://stackoverflow.com/a/13895198>.

<https://smt.st/current_tree/KLEE/calc.c> I reworked it by commenting (f)printf() calls. Not needed anyway. KLEE found two expression strings which leads to division error:

```
% clang -emit-llvm -c -g -O0 -Xclang -disable-O0-optnone-I /tmp/klee_src/include/klee/ calc.c

% time klee --libc=uclibc --optimize calc.bc

...

KLEE: ERROR: calc.c:235: divide by zero
KLEE: NOTE: now ignoring this error at this location
KLEE: ERROR: calc.c:239: divide by zero
KLEE: NOTE: now ignoring this error at this location

(I had to interrupt it...)

KLEE: ctrl-c detected, requesting interpreter to halt.
KLEE: halting execution, dumping remaining states

KLEE: done: total instructions = 1629596851
KLEE: done: completed paths = 216
KLEE: done: partially completed paths = 8
KLEE: done: generated tests = 224

real    78m36.891s
user    78m22.369s
...

% ls klee-last | grep err
test000139.div.err
test000158.div.err

% ktest-tool klee-last/test000139.ktest | grep data
object 0: data: b'5/0\x00'

% ktest-tool klee-last/test000158.ktest | grep data
object 0: data: b'5%0\x00'
```

Maybe this is not an impressive result, nevertheless, it’s yet another reminder that division and remainder operations must be wrapped somehow in production code to avoid possible crash.

## 18.9 More examples

<https://feliam.wordpress.com/2010/10/07/the-symbolic-maze/>

## 18.10 Exercise

Here is my crackme/keygenme, which may be tricky, but easy to solve using KLEE: <http://challenges.re/74/>.

[^1]: <http://klee.github.io/docker/>
[^2]: <https://web.archive.org/web/20170413223528/http://www.cise.ufl.edu/~cop4600/cgi-bin/lxr/http/source.cgi/lib/ansi/gmtime.c>
[^3]: All timings are when KLEE 3.0 running on AMD Ryzen 5 3600.
[^4]: All timings are when KLEE 3.0 running on AMD Ryzen 5 3600.
