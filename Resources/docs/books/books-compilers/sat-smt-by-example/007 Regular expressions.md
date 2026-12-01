# Regular expressions

## 6.1 KLEE

I’ve always wanted to generate possible strings for given regular expression. This is not so hard if to dive into regular expression matcher theory and details, but can we force RE matcher to do this?

I took a lightest RE engine I’ve found: <https://github.com/cesanta/slre>, and added this:

```c
#include "klee.h"

int main(void)
{
#define BUF_SIZE 8
    char s[BUF_SIZE];
    klee_make_symbolic(s, sizeof s, "s");
    s[BUF_SIZE-1]=0;
    if (slre_match("(s|S)t(even|ephen|eve|evie)", s, BUF_SIZE-1, NULL, 0, 0)
            ==BUF_SIZE-1)
        klee_assert(0);
}
```

So I wanted a string that matches the Steven name, in both Steven and Stephen form, also couple diminutive forms (Steve, Stevie). The whole string must have size of 7 characters plus zero byte.

```
% clang -emit-llvm -c -g -O0 -Xclang -disable-O0-optnone-I /tmp/klee_src/include/klee/ slre.c

% klee --libc=uclibc --optimize --use-query-log=solver:smt2 slre.bc

...
KLEE: ERROR: slre.c:463: ASSERTION FAIL: 0
KLEE: NOTE: now ignoring this error at this location
...
% ls klee-last | grep err
test000004.assert.err

% ktest-tool klee-last/test000004.ktest | grep data
object 0: data: b'\x00steven\x00'
```

This is indeed the correct string, although, not aligned with start and end of buffer.

Now this RE can match only binary strings that are divisible by 3 ([15.3.2](016%20Synthesis.md#section-15.3.2)):

```c
#include "klee.h"

int main(void)
{
#define BUF_SIZE 10
    char s[BUF_SIZE];
    klee_make_symbolic(s, sizeof s, "s");
    s[BUF_SIZE-1]=0;
    if (slre_match("^(1(01*0)*1)*$", s, BUF_SIZE-1, NULL
```

 `, 0, 0`)

```c
            ==BUF_SIZE-1)
        klee_assert(0);
}
```

Got one:

```
% ktest-tool klee-last/test000047.ktest | grep data
object 0: data: b'111110101\xff'
```

It’s indeed so, 0b111110101=501, is divisible by 3. Last byte is supposed to be zero-terminating byte, but here is just a noise. OK.

Now, out of whim, let’s force to find such a number that two consecutive bits before last one will be both 0:

```c
#include "klee.h"

int main(void)
{
#define BUF_SIZE 10
    char s[BUF_SIZE];
    klee_make_symbolic(s, sizeof s, "s");
    s[BUF_SIZE-1]=0;
    if (slre_match("^(1(01*0)*1)*$", s, BUF_SIZE-1, NULL
```

 `, 0, 0`)

```
            ==BUF_SIZE-1)
        if (s[BUF_SIZE-3]=='0' && s[BUF_SIZE-4]=='0')
            klee_assert(0);
}

% ktest-tool klee-last/test000100.ktest | grep data
object 0: data: b'111010001\xff'
```

Indeed, 0b111010001=465, which is divisible by 3.

I tried to force last bit be 0, but KLEE can’t find anything – this is understandable. If a last bit is zero, the whole number is even, and can’t be divided by 3.

## 6.2 Fun with regular expressions

Some years ago, when i struggled to understand regular expressions, I found these experiments useful. The following is like my student’s notes. I hope, someone will find it useful too.

TL;DR: Regular expressions usually used for finding patterns in a string/text and also simple parsing tasks.

### 6.2.1 colou?r

This is a classic example in many RE tutorials – a RE that matches both U.S. ”color” and British ”colour”.

I’m going to use <https://github.com/katef/libfsm>, a tool that can produce a DFA for a specific RE. This is a DFA for it:

![Figure](media/sat-smt-by-example-p176-365-120.png)

But we are programmers, not mathematicians. *libfsm* can also produce a pure C function that will behave as this DFA:

```c
int
fsm_main(const char *s)
{
    const char *p;

    enum {
        S0, S1, S2, S3, S4, S5, S6
    } state;

    state = S0;

    for (p = s; *p != '\0'; p++) {
        switch (state) {
        case S0: /* start */
            switch ((unsigned char) *p) {
            case 'c': state = S1; break;
            default:  return -1; /* leaf */
            }
            break;

        case S1: /* e.g. "c" */
            switch ((unsigned char) *p) {
            case 'o': state = S2; break;
            default:  return -1; /* leaf */
            }
            break;

        case S2: /* e.g. "co" */
            switch ((unsigned char) *p) {
            case 'l': state = S3; break;
            default:  return -1; /* leaf */
            }
            break;

        case S3: /* e.g. "col" */
            switch ((unsigned char) *p) {
            case 'o': state = S4; break;
            default:  return -1; /* leaf */
            }
            break;

        case S4: /* e.g. "colo" */
            switch ((unsigned char) *p) {
            case 'u': state = S5; break;
            case 'r': state = S6; break;
            default:  return -1; /* leaf */
            }
            break;

        case S5: /* e.g. "colou" */
            switch ((unsigned char) *p) {
            case 'r': state = S6; break;
            default:  return -1; /* leaf */
            }
            break;

        case S6: /* e.g. "color" */
            return -1; /* leaf */

        default:
            ; /* unreached */
        }
    }

    /* end states */
    switch (state) {
    case S6: return 0x1; /* "colou?r" */
    default: return -1; /* unexpected EOT */
    }
}
```

Now this is important part – this function can be used *in place* of RE matcher. It will work exactly as it. In fact, it emulates DFA for this RE.

It can be used instead of RE matcher in practice, because it works way faster than any RE library. Of course, it has an obvious limitation – it’s hardcoded/hardwired to a single RE.

It’s very easy to implement DFA in hardware:

![Figure 6.1](media/sat-smt-by-example-p178-206-189.png)
*Figure 6.* 1

(The picture has been shamelessly stolen from [this page](https://instrumentationtools.com/topic/finite-state-machine/).) You see, there is only ROM[^1] (as a transition function) and (shift) register. Nothing else. (Please ignore ’outputs’ at ROM.) This can be implemented in FPGA[^2] or ASIC[^3] without any problem. In practice, it can filter a voluminous network traffic for a pattern or RAM[^4]: without using a CPU[^5] or GPU[^6]. So if your FPGA/ASIC is clocked at 1GHz, it can process 10^9 symbols per second, no matter how complex your RE is.

### 6.2.2 (Net|Open|Free)BSD

... to be matched with main BSD forks.

![Figure](media/sat-smt-by-example-p178-569-120.png)

```c
int
fsm_main(const char *s)
{
    const char *p;

    enum {
        S0, S1, S2, S3, S4, S5, S6, S7, S8, S9,
        S10, S11, S12
    } state;

    state = S0;

    for (p = s; *p != '\0'; p++) {
        switch (state) {
        case S0: /* start */
            switch ((unsigned char) *p) {
            case 'N': state = S1; break;
            case 'O': state = S2; break;
            case 'F': state = S3; break;
            default:  return -1; /* leaf */
            }
            break;

        case S1: /* e.g. "N" */
            switch ((unsigned char) *p) {
            case 'e': state = S12; break;
            default:  return -1; /* leaf */
            }
            break;

        case S2: /* e.g. "O" */
            switch ((unsigned char) *p) {
            case 'p': state = S10; break;
            default:  return -1; /* leaf */
            }
            break;

        case S3: /* e.g. "F" */
            switch ((unsigned char) *p) {
            case 'r': state = S4; break;
            default:  return -1; /* leaf */
            }
            break;

        case S4: /* e.g. "Fr" */
            switch ((unsigned char) *p) {
            case 'e': state = S5; break;
            default:  return -1; /* leaf */
    }
    break;

case S5: /* e.g. "Fre" */
    switch ((unsigned char) *p) {
    case 'e': state = S6; break;
    default:  return -1; /* leaf */
    }
    break;

case S6: /* e.g. "Net" */
    switch ((unsigned char) *p) {
    case 'B': state = S7; break;
    default:  return -1; /* leaf */
    }
    break;

case S7: /* e.g. "NetB" */
    switch ((unsigned char) *p) {
    case 'S': state = S8; break;
    default:  return -1; /* leaf */
    }
    break;

case S8: /* e.g. "NetBS" */
    switch ((unsigned char) *p) {
    case 'D': state = S9; break;
    default:  return -1; /* leaf */
    }
    break;

case S9: /* e.g. "NetBSD" */
    return -1; /* leaf */

case S10: /* e.g. "Op" */
    switch ((unsigned char) *p) {
    case 'e': state = S11; break;
    default:  return -1; /* leaf */
    }
    break;

case S11: /* e.g. "Ope" */
    switch ((unsigned char) *p) {
    case 'n': state = S6; break;
    default:  return -1; /* leaf */
    }
    break;

case S12: /* e.g. "Ne" */
    switch ((unsigned char) *p) {
            case 't': state = S6; break;
            default:  return -1; /* leaf */
            }
            break;

        default:
            ; /* unreached */
        }
    }

    /* end states */
    switch (state) {
    case S9: return 0x1; /* "(Net|Open|Free)BSD" */
    default: return -1; /* unexpected EOT */
    }
}
```

### 6.2.3 (s|S)t(even|ephen|eve|evie)

... to be matched with *steven/stephen/steve/stevie*, but also the first letter can be captial.

![Figure](media/sat-smt-by-example-p181-393-120.png)

This is important: there are two *accepting states* (in double circles). How it can be handled in C? (States S6 and S8.)

```c
int
fsm_main(const char *s)
{
    const char *p;

    enum {
        S0, S1, S2, S3, S4, S5, S6, S7, S8, S9,
        S10
    } state;

    state = S0;

    for (p = s; *p != '\0'; p++) {
        switch (state) {
        case S0: /* start */
            switch ((unsigned char) *p) {
    case 'S':
    case 's': state = S1; break;
    default:  return -1; /* leaf */
    }
    break;

case S1: /* e.g. "s" */
    switch ((unsigned char) *p) {
    case 't': state = S2; break;
    default:  return -1; /* leaf */
    }
    break;

case S2: /* e.g. "st" */
    switch ((unsigned char) *p) {
    case 'e': state = S3; break;
    default:  return -1; /* leaf */
    }
    break;

case S3: /* e.g. "ste" */
    switch ((unsigned char) *p) {
    case 'p': state = S4; break;
    case 'v': state = S5; break;
    default:  return -1; /* leaf */
    }
    break;

case S4: /* e.g. "step" */
    switch ((unsigned char) *p) {
    case 'h': state = S9; break;
    default:  return -1; /* leaf */
    }
    break;

case S5: /* e.g. "stev" */
    switch ((unsigned char) *p) {
    case 'e': state = S6; break;
    case 'i': state = S7; break;
    default:  return -1; /* leaf */
    }
    break;

case S6: /* e.g. "steve" */
    switch ((unsigned char) *p) {
    case 'n': state = S8; break;
    default:  return -1; /* leaf */
    }
    break;
    case S7: /* e.g. "stevi" */
        switch ((unsigned char) *p) {
        case 'e': state = S8; break;
        default:  return -1; /* leaf */
        }
        break;

    case S8: /* e.g. "stevie" */
        return -1; /* leaf */

    case S9: /* e.g. "steph" */
        switch ((unsigned char) *p) {
        case 'e': state = S10; break;
        default:  return -1; /* leaf */
        }
        break;

    case S10: /* e.g. "stephe" */
        switch ((unsigned char) *p) {
        case 'n': state = S8; break;
        default:  return -1; /* leaf */
        }
        break;

    default:
        ; /* unreached */
    }
}

/* end states */
switch (state) {
case S6: return 0x1; /* "(s|S)t(even|ephen|eve|evie)
```

 `" */case S8: return 0x1; /* "(s|S)t(even|ephen|eve|evie)`⤦  `" */`

```c
    default: return -1; /* unexpected EOT */
    }
}
```

### 6.2.4 (dark|light)?(red|green|blue)(ish)?

... something more advanced. Here we see a limitation of DFA. (Well, not a limitation.) This DFA is correct. But it will be more (visually) easier to represent it in NFA[^7], but this is another story.

![Figure](media/sat-smt-by-example-p184-121-120.png)

BTW[^8], *libfsm* can produce a JSON[^9] file with all transitions between all the vertices:

```
{
  "statecount": 22,
  "start": 9,
  "end": [ 5, 11 ],
  "edges": [
    { "src": 0, "dst": 2, "symbol": "e" },
    { "src": 1, "dst": 17, "symbol": "u" },
    { "src": 2, "dst": 11, "symbol": "d" },
    { "src": 3, "dst": 4, "symbol": "g" },
    { "src": 4, "dst": 16, "symbol": "h" },
    { "src": 6, "dst": 1, "symbol": "l" },
    { "src": 7, "dst": 6, "symbol": "b" },
    { "src": 7, "dst": 15, "symbol": "g" },
    { "src": 7, "dst": 0, "symbol": "r" },
    { "src": 8, "dst": 3, "symbol": "i" },
    { "src": 9, "dst": 6, "symbol": "b" },
    { "src": 9, "dst": 13, "symbol": "d" },
    { "src": 9, "dst": 15, "symbol": "g" },
    { "src": 9, "dst": 8, "symbol": "l" },
    { "src": 9, "dst": 0, "symbol": "r" },
    { "src": 10, "dst": 21, "symbol": "e" },
    { "src": 11, "dst": 20, "symbol": "i" },
    { "src": 12, "dst": 14, "symbol": "r" },
    { "src": 13, "dst": 12, "symbol": "a" },
    { "src": 14, "dst": 7, "symbol": "k" },
    { "src": 15, "dst": 10, "symbol": "r" },
    { "src": 16, "dst": 7, "symbol": "t" },
    { "src": 17, "dst": 11, "symbol": "e" },
    { "src": 18, "dst": 5, "symbol": "h" },
    { "src": 19, "dst": 11, "symbol": "n" },
    { "src": 20, "dst": 18, "symbol": "s" },
    { "src": 21, "dst": 19, "symbol": "e" }
  ]
}
```

And I wrote a simple utility to enumerate all possible input strings that this DFA will accept, in Racket. It is trivial. It just traverses a DFA recursively down to all accepting states.

```
#lang racket
(require json)

(define cmd (current-command-line-arguments))

(when (= (vector-length cmd) 0)
  (displayln "usage: fname.json")
  (exit))

(define fname (vector-ref cmd 0))

; knobs:
(define traverse-strlen-limit 15)
(define strings-limit 500000)

(define a (read-json (open-input-file fname)))
;a
(define accepted-states (hash-ref a 'end))
(define start-state (hash-ref a 'start))
(define statecount (hash-ref a 'statecount))
(define tbl (make-hash))
(for ([x (hash-ref a 'edges)])
  (let [(src (hash-ref x 'src))
        (dst (hash-ref x 'dst))
        (symbol (hash-ref x 'symbol))]
    (hash-update! tbl src
                  (lambda (x) (cons (list dst symbol) x))
                  '())))

;tbl

(define count 0) ; ah! a global variable

(define (traverse-DAG-recursively tbl start cur-string)
  (when (< (string-length cur-string) traverse-strlen-limit)
    (when (member start accepted-states)
      (displayln (string-append "string matched: [" cur-string
```

```
             "]"))
      (set! count (add1 count))
      (when (> count strings-limit)
        (displayln "strings-limit reached, exiting")
        (exit)))
    (when (hash-has-key? tbl start)
      (for/list ([i (hash-ref tbl start)])
        (traverse-DAG-recursively tbl (first i) (string-appendcur-string (second i)))))))

(void (traverse-DAG-recursively tbl start-state ""))
(displayln (string-append "total: " (number->string count)))
```

What it will say for that DFA?

```
string matched: [red]
string matched: [redish]
string matched: [lightred]
string matched: [lightredish]
string matched: [lightgreen]
string matched: [lightgreenish]
string matched: [lightblue]
string matched: [lightblueish]
string matched: [green]
string matched: [greenish]
string matched: [darkred]
string matched: [darkredish]
string matched: [darkgreen]
string matched: [darkgreenish]
string matched: [darkblue]
string matched: [darkblueish]
string matched: [blue]
string matched: [blueish]
total: 18
```

### 6.2.5 (Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)

In NFA, we would just create 12 paths. Alas, this is DFA, so these paths are overlapped at some vertices:

![Figure](media/sat-smt-by-example-p186-405-206.png)

### 6.2.6 (1|2|3|4|5|6|7|8|9|10|11|12)

’1’ is also *accepting state*, but can also lead to ’10’, ’11’ and ’12’:

![Figure](media/sat-smt-by-example-p187-121-206.png)

### 6.2.7 (01|02|03|04|05|06|07|08|09|1|2|3|4|5|6|7|8|9|10|11|12)

![Figure](media/sat-smt-by-example-p188-154-206.png)

### 6.2.8 (01|02|03|04|05|06|07|08|09|10|11|12):[0-5][0-9]:[0-5][0-9]␣(A|P)M

(Both hours and minutes are always has two digits.)

![Figure](media/sat-smt-by-example-p189-121-172.png)

### 6.2.9 [0123][0-9]-(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)- (19|20)[0-9]{2}

For the sake of simplicity, only years 19xx and 20xx are accepted:

![Figure](media/sat-smt-by-example-p189-304-120.png)

### 6.2.10 [0123][0-9]-?(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)- ?(19|20)[0-9]{2}

But what if the dash is optional?

![Figure](media/sat-smt-by-example-p190-121-120.png)

6.2.11 ([0123][0-9]-(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)- (19|20)[0-9]{2}|(19|20)[0-9]{2}-(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep [0123][0-9])

Can accept dates in DD-MM-YYYY or YYYY-MM-DD format, dash must be present:

![Figure](media/sat-smt-by-example-p191-118-120.png)

6.2.12 ([0123][0-9]-?(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)- ?(19|20)[0-9]{2}|(19|20)[0-9]{2}-?(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|S ?[0123][0-9])

Can accept dates in DD-MM-YYYY or YYYY-MM-DD format, a dash is optional. Now the DFA is too large:

![Figure](media/sat-smt-by-example-p192-119-155.png)

Note: using the *standard* RE, it’s possible to match only DD-MM-YYYY or DDMMYYYY strings without matching DD-MMYYYY or DDMM-YYYY, but the final DFA would be bulky.

### 6.2.13 var1␣+var2

Like I stated before, RE often used for parsing. Here are more practical examples.

What it accepts? I’m going to try my utility again:

```
string matched: [var1 var2]
string matched: [var1  var2]
string matched: [var1   var2]
string matched: [var1    var2]
string matched: [var1     var2]
string matched: [var1      var2]
total: 6
```

Obviously, a set of input strings is infinite. So my utility has some limit and stopped after it is reached.

![Figure](media/sat-smt-by-example-p193-251-120.png)

### 6.2.14 var1[␣\t]+var2

(Extending this RE to whitespaces, i.e., tab symbol.)

![Figure](media/sat-smt-by-example-p193-348-120.png)

### 6.2.15 `␣*var1␣*=␣*var2␣`

Even more practical. A whitespace can surround input string and the equality sign. Kleene star is used here.

![Figure](media/sat-smt-by-example-p193-472-120.png)

### 6.2.16 (0|(1(01*0)*1))

This RE accepts input numbers (in binary form) that are divisible by 3 ([15.3.2](016%20Synthesis.md#section-15.3.2)). [(More about it.)](https://stackoverflow.com/questions/7974655/regex-for-binary-multiple-of-3) See also about DFA accepting a binary substring divisible by prime number: [15.3.2](016%20Synthesis.md#section-15.3.2).

![Figure](media/sat-smt-by-example-p193-604-206.png)

My utility correctly enumerates such string. But only up to some length...

```
...
string matched: [000110]
string matched: [00011011]
string matched: [0001101111]
string matched: [000110111111]
string matched: [00011011111111]
string matched: [0001101111110]
string matched: [00011011111100]
string matched: [00011011111001]
string matched: [00011011110]
string matched: [0001101111011]
string matched: [00011011110110]
string matched: [000110111100]
string matched: [00011011110011]
...
```

Of course, the number of leading zeroes doesn’t affect anything.

### 6.2.17 [␣\t]\*[a-z]+[␣\t]\*=[␣\t]\*[0-9]+[␣\t]

This is the most practically useful example here. It can be used to parse config files in form *option=number*, but whitespaces are also handled – around input string and around the ’equal’ sign.

According to my utility, these are (random) sample input strings that can be accepted by the RE:

```
string matched: [zzzzzzzzzwt=09]
string matched: [zzzzzzzzztkj=3]
string matched: [zzzzzzzzzuj=5  ]
string matched: [zzzzzzzzzy=16 ]
string matched: [zzzzzzzzzzcr=9]
string matched: [zzzzzzzzzzxz=2]
string matched: [zzzzzzzzzuca=2]
string matched: [zzzzzzzzzyd=44]
string matched: [zzzzzzzzzuwj=5]
string matched: [zzzzzzzzzvfj=3]
string matched: [zzzzzzzzzs     =13]
string matched: [zzzzzzzzzt     =       8]
string matched: [zzzzzzzzzuu    =5]
string matched: [zzzzzzzzzwhi=1]
```

The DFA is complicated by first sight, but it’s not: **Devising my own parser** Now the fun begins. Can we implement our own parser of such config files without the aid of RE? It turns out, a very good programming exercise.

![Figure](media/sat-smt-by-example-p195-121-155.png)

The first version. Using CBMC I *compare* my version with the pure C DFA simulator produced by *libfsm*.

(I did that already with other algorithms: [5.3](006%20Verification.md#section-5.3), [5.4](006%20Verification.md#section-5.4).)

```c
#include <stdio.h>
#include "config.c"

// unwind must be >LEN
// cbmc --trace --function check 1.c --unwind 11 --unwinding-assertions -DCBMC -DLEN=4

int naive(char* s)
{
        // skip spaces
        while (*s==' ')
                s++;

        char *tmp=s;
        // read option (a-z)
        for (;;)
        {
                if ((*s>='a') && (*s<='z'))
                {
                         s++;
                        continue;
                }
                 else
                        break;
        };

        // skip spaces
        while (*s==' ')
                s++;

        // match '='
        if (*s!='=')
                 return -1;
        s++;

        // skip spaces
        while (*s==' ')
                s++;

        tmp=s;
        // read option (0-9)
        for (;;)
        {
                if ((*s>='0') && (*s<='9'))
                {
                         s++;
                        continue;
                }
                 else
                        break;
        };

        // skip spaces
        while (*s==' ')
                s++;

        // all done!
        return 1;
};

#ifdef CBMC
void check()
{
        char s[LEN+1];
        s[LEN]=0;
        __CPROVER_assert (naive(s)==fsm_main(s), "assert
```

 `");`

```c
};
#endif

int main()
{
//#define S " = "
#define S "b="
        printf ("%d\n", naive(S));
        printf ("%d\n", fsm_main(S));
};


int
fsm_main(const char *s)
{
    const char *p;

    enum {
        S0, S1, S2, S3, S4, S5
    } state;

    state = S0;

    for (p = s; *p != '\0'; p++) {
        switch (state) {
        case S0: /* start */
            switch ((unsigned char) *p) {
            case '\t':
            case ' ': break;
            case 'a':
            case 'b':
            case 'c':
    case 'd':
    case 'e':
    case 'f':
    case 'g':
    case 'h':
    case 'i':
    case 'j':
    case 'k':
    case 'l':
    case 'm':
    case 'n':
    case 'o':
    case 'p':
    case 'q':
    case 'r':
    case 's':
    case 't':
    case 'u':
    case 'v':
    case 'w':
    case 'x':
    case 'y':
    case 'z': state = S1; break;
    default:  return -1; /* leaf */
    }
    break;

case S1: /* e.g. "a" */
    switch ((unsigned char) *p) {
    case 'a':
    case 'b':
    case 'c':
    case 'd':
    case 'e':
    case 'f':
    case 'g':
    case 'h':
    case 'i':
    case 'j':
    case 'k':
    case 'l':
    case 'm':
    case 'n':
    case 'o':
    case 'p':
    case 'q':
    case 'r':
    case 's':
    case 't':
    case 'u':
    case 'v':
    case 'w':
    case 'x':
    case 'y':
    case 'z': break;
    case '=': state = S2; break;
    case '\t':
    case ' ': state = S3; break;
    default:  return -1; /* leaf */
    }
    break;

case S2: /* e.g. "a=" */
    switch ((unsigned char) *p) {
    case '\t':
    case ' ': break;
    case '0':
    case '1':
    case '2':
    case '3':
    case '4':
    case '5':
    case '6':
    case '7':
    case '8':
    case '9': state = S4; break;
    default:  return -1; /* leaf */
    }
    break;

case S3: /* e.g. "a\\x09" */
    switch ((unsigned char) *p) {
    case '=': state = S2; break;
    case '\t':
    case ' ': break;
    default:  return -1; /* leaf */
    }
    break;

case S4: /* e.g. "a=0" */
    switch ((unsigned char) *p) {
    case '0':
    case '1':
    case '2':
    case '3':
    case '4':
    case '5':
    case '6':
    case '7':
    case '8':
            case '9': break;
            case '\t':
            case ' ': state = S5; break;
            default:  return -1; /* leaf */
            }
            break;

        case S5: /* e.g. "a=0" */
            switch ((unsigned char) *p) {
            case '\t':
            case ' ': break;
            default:  return -1; /* leaf */
            }
            break;

        default:
            ; /* unreached */
        }
    }

    /* end states */
    switch (state) {
    case S4: return 0x1; /* "[ \t]*[a-z]+[ \t]*=[ \t]*[0-9]+[ \t]*" */
    case S5: return 0x1; /* "[ \t]*[a-z]+[ \t]*=[ \t]*[0-9]+[ \t]*" */
    default: return -1; /* unexpected EOT */
    }
}
```

What can go wrong? Running CBMC:

```
Trace for check.assertion.1:

State 17 file 1.c line 63 function check thread 0
----------------------------------------------------
  s={ ' ', ' ', 'y', '=', 0 } ({ 00100000, 00100000, 01111001, 00111101, 00000000 })
```

Ouch, my naive parser can’t parse the string ” y=” correctly. It has no second part (a number) after the ’equality’ sign. Probably I can fix it like that:

```c
                  else
                         break;
         };
+        // option must be non-empty
+        if (tmp==s)
+                 return -1;

         // skip spaces
         while (*s==' ')
@@ -48,6 +51,9 @@
                  else
                         break;
         };
+        // option must be non-empty
+        if (tmp==s)
+                 return -1;

         // skip spaces
         while (*s==' ')
```

But it also has problems:

```
Trace for check.assertion.1:

State 17 file 2.c line 69 function check thread 0
----------------------------------------------------
  s={ '\t', 'p', '=', '0', 0 } ({ 00001001, 01110000, 00111101, 00110000, 00000000 })
```

Ouch, I forgot about tabs! By code doesn’t handle it.

```c
 int naive(char* s)
 {
         // skip spaces
-        while (*s==' ')
+        while ((*s==' ') || (*s=='\t'))
                  s++;

         char *tmp=s;
@@ -27,7 +27,7 @@
                  return -1;

         // skip spaces
-        while (*s==' ')
+        while ((*s==' ') || (*s=='\t'))
                  s++;

         // match '='
@@ -36,7 +36,7 @@
         s++;

         // skip spaces
-        while (*s==' ')
+        while ((*s==' ') || (*s=='\t'))
                  s++;

         tmp=s;
@@ -56,7 +56,7 @@
                  return -1;
         // skip spaces
-        while (*s==' ')
+        while ((*s==' ') || (*s=='\t'))
                  s++;
```

Still problems:

```
Trace for check.assertion.1:

State 17 file 3.c line 69 function check thread 0
----------------------------------------------------
  s={ 'j', '=', '9', -72, 0 } ({ 01101010, 00111101, 00111001, 10111000, 00000000 })
</pre>

<p>
-72 is 0xffffffffffffffb8 or 0xb8, it is non-printable character, anyway.
Fixing it:
</p>

<pre class="normal">
         if (tmp==s)
                 return -1;

-        // skip spaces
-        while ((*s==' ') || (*s=='\t'))
+        // at this point, only spaces and whitespaces are allowed
+        while (*s)
+        {
+                if ((*s!=' ') && (*s!='\t'))
+                {
+                        return -1;
+                };
                 s++;
+        };

         // all done!
         return 1;
```

All cool, up to strings of length 15. It should be noted: ’unwind’ parameter must be bigger by at least 1. But not too big, otherwise it will verify your code too slow.

```
 % cbmc --trace --function check 4.c --unwind 16 --unwinding-assertions -DCBMC -DLEN=15

...

Solving with MiniSAT 2.2.1 with simplifier
55862 variables, 238864 clauses
SAT checker: instance is UNSATISFIABLE
Runtime decision procedure: 4.23306s

** Results:
[check.assertion.1] assert: SUCCESS
[naive.unwind.0] unwinding assertion loop 0: SUCCESS
[naive.unwind.1] unwinding assertion loop 1: SUCCESS
[naive.unwind.2] unwinding assertion loop 2: SUCCESS
[naive.unwind.3] unwinding assertion loop 3: SUCCESS
[naive.unwind.4] unwinding assertion loop 4: SUCCESS
[naive.unwind.5] unwinding assertion loop 5: SUCCESS
[fsm_main.unwind.0] unwinding assertion loop 0: SUCCESS

** 0 of 8 failed (1 iteration)
VERIFICATION SUCCESSFUL
```

The final source code:

```c
#include <stdio.h>

#include "config.c"

// unwind must be >LEN
// cbmc --trace --function check 4.c --unwind 16 --unwinding-assertions -DCBMC -DLEN=15

int naive(char* s)
{
        // skip spaces
        while ((*s==' ') || (*s=='\t'))
                 s++;

        char *tmp=s;
        // read option (a-z)
        for (;;)
        {
                if ((*s>='a') && (*s<='z'))
                {
                         s++;
                        continue;
                }
                else
                        break;
        };
        // option must be non-empty
        if (tmp==s)
                return -1;

        // skip spaces
        while ((*s==' ') || (*s=='\t'))
                 s++;

        // match '='
        if (*s!='=')
                return -1;
        s++;

        // skip spaces
        while ((*s==' ') || (*s=='\t'))
                 s++;
        tmp=s;
        // read option (0-9)
        for (;;)
        {
                if ((*s>='0') && (*s<='9'))
                {
                         s++;
                        continue;
                }
                else
                        break;
        };
        // option must be non-empty
        if (tmp==s)
                return -1;

        // at this point, only spaces and whitespaces areallowed
        while (*s)
        {
                if ((*s!=' ') && (*s!='\t'))
                {
                        return -1;
                };
                 s++;
        };

        // all done!
        return 1;
};

#ifdef CBMC
void check()
{
        char s[LEN+1];
        s[LEN]=0;
        __CPROVER_assert (naive(s)==fsm_main(s), "assert");
};
#endif

int main()
{
//#define S " = "
#define S "b="
        printf ("%d\n", naive(S));
        printf ("%d\n", fsm_main(S));
};
```

Obviously, without tools like CBMC, you have a lots of unchecked vulnerable code.

### 6.2.18 ([az]+␣*,)+[az]+␣

Even harder RE: for CSV[^10] files. For the sake of simplicity, it only accepts strings consisting of ’a’ or ’z’.

![Figure](media/sat-smt-by-example-p205-177-155.png)

It’s like *nested* or *recursive* RE. But probably too complicated – a more advanced parser should be used for CSV instead of RE.

### 6.2.19 Syntactic sugar

All the rest is syntactic sugar: ”X+” is for ”XX*”, ”X3” is for ”XXX”, ”X1-2” is for ”X|XX”.

Syntactic sugar is important in practice, but it’s better to focus on fundamentals when you start learning.

### 6.2.20 Homework

All this code is like ”grep”, it doesn’t return *groups* of parsed line, like MM, DD and YYYY separately. You can try hacking what libfsm produces in pure C to add this feature.

Further reading: [blog posts about RE by Russ Cox](https://research.swtch.com/) is what I found interesting.

A discussion at [HN](https://news.ycombinator.com/item?id=28243937) and <https://www.reddit.com/r/programming/comments/p7ulo0/fun_with_regular_expressions_part_i/>.

[^1]: Read-Only Memory
[^2]: Field-programmable gate array
[^3]: Application-specific integrated circuit
[^4]: Random-access memory
[^5]: Central processing unit
[^6]: Graphics Processing Unit
[^7]: Nondeterministic Finite Automaton
[^8]: By The Way
[^9]: JavaScript Object Notation
[^10]: Comma-Separated Values
