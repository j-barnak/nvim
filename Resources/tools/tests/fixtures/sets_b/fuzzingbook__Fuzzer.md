# Fuzzing: Breaking Things with Random Inputs

In this chapter, we'll start with one of the simplest test generation techniques. The key idea of random text generation, also known as *fuzzing*, is to feed a *string of random characters* into a program in the hope to uncover failures.

``` python
from bookutils import YouTubeVideo
YouTubeVideo('YjO1pIx7wS4')
```

*Video:* [YjO1pIx7wS4](https://www.youtube-nocookie.com/embed/YjO1pIx7wS4)

**Prerequisites**

- You should know fundamentals of software testing; for instance, from the chapter ["Introduction to Software Testing"](https://www.fuzzingbook.org/html/Intro_Testing.html).
- You should have a decent understanding of Python; for instance, from the [Python tutorial](https://docs.python.org/3/tutorial/).

We can make these prerequisites explicit. First, we'll import a standard package required for working in notebooks.

``` python
import bookutils.setup
```

``` python
from typing import Dict, Tuple, Union, List, Any
```

Now, we explicitly import (and thus require) the earlier chapter.

``` python
import Intro_Testing
```

## Synopsis

To [use the code provided in this chapter](https://www.fuzzingbook.org/html/Importing.html), write

```
>>> from fuzzingbook.Fuzzer import <identifier>
```

and then make use of the following features.

This chapter provides two important classes, introduced in [A Fuzzing Architecture](#A-Fuzzing-Architecture):

- `Fuzzer` as a base class for fuzzers; and
- `Runner` as a base class for programs under test.

### Fuzzers

`Fuzzer` is a base class for fuzzers, with `RandomFuzzer` as a simple instantiation. The `fuzz()` method of `Fuzzer` objects returns a string with a generated input.

```
>>> random_fuzzer = RandomFuzzer()
>>> random_fuzzer.fuzz()
'%$<1&<%+=!"83?+)9:++9138 42/ "7;0-,)06 "1(2;6>?99$%7!!*#96=>2&-/(5*)=$;0$$+;<12"?30&'
```

The `RandomFuzzer()` constructor allows a number of keyword arguments:

```
>>> print(RandomFuzzer.__init__.__doc__)
Produce strings of `min_length` to `max_length` characters
           in the range [`char_start`, `char_start` + `char_range`)

>>> random_fuzzer = RandomFuzzer(min_length=10, max_length=20, char_start=65, char_range=26)
>>> random_fuzzer.fuzz()
'XGZVDDPZOOW'
```

*[diagram: RandomFuzzer]*

### Runners

A `Fuzzer` can be paired with a `Runner`, which takes the fuzzed strings as input. Its result is a class-specific *status* and an *outcome* (`PASS`, `FAIL`, or `UNRESOLVED`). A `PrintRunner` will simply print out the given input and return a `PASS` outcome:

```
>>> print_runner = PrintRunner()
>>> random_fuzzer.run(print_runner)
EQYGAXPTVPJGTYHXFJ

('EQYGAXPTVPJGTYHXFJ', 'UNRESOLVED')
```

A `ProgramRunner` will feed the generated input into an external program. Its result is a pair of the program status (a `CompletedProcess` instance) and an *outcome* (`PASS`, `FAIL`, or `UNRESOLVED`):

```
>>> cat = ProgramRunner('cat')
>>> random_fuzzer.run(cat)
(CompletedProcess(args='cat', returncode=0, stdout='BZOQTXFBTEOVYX', stderr=''),
 'PASS')
```

*[diagram: ProgramRunner]*

## A Testing Assignment

Fuzzing was born in a "dark and stormy night in the Fall of 1988" [[Takanen *et al*, 2008](http://us.artechhouse.com/Fuzzing-for-Software-Security-Testing-and-Quality-Assurance-Second-Edition-P1930.aspx)]. Sitting in his apartment in Wisconsin, Madison, professor Barton Miller was connected to his university computer via a 1200 baud telephone line. The thunderstorm caused noise on the line, and this noise in turn caused the UNIX commands on either end to get bad inputs – and crash. The frequent crashes surprised him – surely, programs should be more robust than that? As a scientist, he wanted to investigate the extent of the problem and its causes. So he crafted a *programming exercise* for his students at the University of Wisconsin-Madison – an exercise that would have his students create the first fuzzers.

This is how the [assignment](http://pages.cs.wisc.edu/~bart/fuzz/CS736-Projects-f1988.pdf) read:

> The goal of this project is to evaluate the robustness of various UNIX utility programs, given an unpredictable input stream. [...] First, you will build a *fuzz generator*. This is a program that will output a random character stream. Second, you will take the fuzz generator and use it to attack as many UNIX utilities as possible, with the goal of trying to break them.

This assignment captures the essence of fuzzing: *Create random inputs, and see if they break things.* Just let it run long enough, and you'll see.

## A Simple Fuzzer

Let us try to fulfill this assignment and build a fuzz generator. The idea is to produce random characters, adding them to a buffer string variable (`out`), and finally returning the string.

This implementation uses the following Python features and functions:

- `random.randrange(start, end)` – return a random number $[$ `start`, `end` $)$
- `range(start, end)` – create an iterator (which can be used as a list) with integers in the range $[$ `start`, `end` $)$.
- `for elem in list: body` – execute `body` in a loop with `elem` taking each value from `list`.
- `for i in range(start, end): body` – execute `body` in a loop with `i` from `start` to `end` $-$ 1.
- `chr(n)` – return a character with ASCII code `n`

``` python
import random
```

Here comes the actual `fuzzer()` function.

``` python
def fuzzer(max_length: int = 100, char_start: int = 32, char_range: int = 32) -> str:
    """A string of up to `max_length` characters
       in the range [`char_start`, `char_start` + `char_range`)"""
    string_length = random.randrange(0, max_length + 1)
    out = ""
    for i in range(0, string_length):
        out += chr(random.randrange(char_start, char_start + char_range))
    return out
```

With its default arguments, the `fuzzer()` function returns a string of random characters:

``` python
fuzzer()
```

```
'!7#%"*#0=)$;%6*;>638:*>80"=</>(/*:-(2<4 !:5*6856&?""11<7+%<%7,4.8,*+&,,$,."'
```

``` python
from bookutils import quiz
```

### Quiz

Which of these produces strings with arbitrary long decimal numbers?

`fuzzer(100, 1, 100)`  
`fuzzer(100, 100, 0)`  
`fuzzer(100, 10, ord('0'))`  
`fuzzer(100, ord('0'), 10)`

Indeed! It is the last one that does the trick:

``` python
import os
import tempfile
```

``` python
basename = "input.txt"
tempdir = tempfile.mkdtemp()
FILE = os.path.join(tempdir, basename)
print(FILE)
```

```
/var/folders/n2/xd9445p97rb3xh7m1dfx8_4h0006ts/T/tmp33gvbu2n/input.txt
```

We can now open this file for writing. The Python `open()` function opens a file into which we can then write arbitrary contents. It is commonly used in conjunction with the `with` statement, which ensures that the file is closed as soon as it is no longer needed.

``` python
data = fuzzer()
with open(FILE, "w") as f:
    f.write(data)
```

We can verify that the file was actually created by reading its contents:

``` python
contents = open(FILE).read()
print(contents)
assert(contents == data)
```

```
<?6&" !3'7-5>18%55*,5
```

## Next Steps

From here, you can explore how to

- [use *mutations* on existing inputs to get more valid inputs](https://www.fuzzingbook.org/html/MutationFuzzer.html)
- [use *grammars* to specify the input format and thus get many more valid inputs](https://www.fuzzingbook.org/html/Grammars.html)
- [reduce *failing inputs* for efficient debugging](https://www.fuzzingbook.org/html/Reducer.html)

Enjoy the read!
