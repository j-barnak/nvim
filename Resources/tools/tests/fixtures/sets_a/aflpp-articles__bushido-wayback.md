## 1. Introduction

### What is fuzzing ?

![](https://web.archive.org/web/20260305102426im_/https://bushido-sec.com/wp-content/uploads/2023/06/image-2-1024x815.png)

Author: 2ourc3

Wikipedia[[1]](https://web.archive.org/web/20260305102426/https://en.wikipedia.org/wiki/Fuzzing) describes fuzzing as is *“In programming and software development, fuzzing or fuzz testing is an automated software testing technique that involves providing invalid, unexpected, or random data as inputs to a computer program. The program is then monitored for exceptions such as crashes, failing built-in code assertions, or potential memory leaks.”*

In reality fuzzing is simply feeding random inputs to a program in order to detect potential bugs. One of my favorite theorem used to illustrate fuzzing is the Infinite Monkey Theorem[[2]](https://web.archive.org/web/20260305102426/https://en.wikipedia.org/wiki/Infinite_monkey_theorem), which states that “*a monkey hitting keys at random on a typewriter keyboard for an infinite amount of time will almost surely type any given text, including the complete works of William Shakespeare.*”

In my opinion modern fuzzing really started with AFL, more specifically with the post “*Pulling JPEGs out of thin air*“[[3]](https://web.archive.org/web/20260305102426/https://lcamtuf.blogspot.com/2014/11/pulling-jpegs-out-of-thin-air.html) from **lcamtuf**, November 2014. In this post, the author explained that they managed to create valid jpeg file “out of thin air” more precisely, out of a file containing only “Hello”

As they described: *after about six hours on an 8-core system, looks very unassuming: it’s a blank grayscale image, 3 pixels wide and 784 pixels tall. But the moment it is discovered, the fuzzer starts using the image as a seed – rapidly producing a wide array of more interesting pics for every new execution path*

![](https://web.archive.org/web/20260305102426im_/https://bushido-sec.com/wp-content/uploads/2023/06/image-3.png)

The goal of this article, is to give the reader the ability to fuzz target of their choice by their own. Using AFL++ or being enough comfortable to write its own script/software to fuzz programs. This course will not dive too deep into the shadow realm of binary exploitation and vulnerability hunting, since it’s not the actual goal. However, it might be the subject of a future article.

### Why fuzzing ?

Humans make mistakes, specially when the complexity of a software is growing it becomes almost impossible for a person or even a team to understand all side effects a large and complex code-base can contains. This is why we invented automated testing in order to provide a certain level of quality in software products: Static Analysis tools and Dynamic Analysis tools.

- **Static Analysis** techniques example: Static Code Analysis, Code-Review, Data Flow Analysis, Control Flow Analysis, Dependency Analysis, Code Metrics, Formal Verification

- **Dynamic analysis** techniques example: Unit Testing, Integration Testing, Regression Testing, Fuzzing, Performance Testing, Memory Leak Detection, Profiling, Code-Coverage, Dynamic Slicing

#### **Some fuzzer:**

- **AFL++** – [https://github.com/AFLplusplus/AFLplusplus](https://web.archive.org/web/20260305102426/https://github.com/AFLplusplus/AFLplusplus)
- **Hongfuzz** – [https://github.com/google/honggfuzz](https://web.archive.org/web/20260305102426/https://github.com/google/honggfuzz)
- **Libafl** – [https://github.com/AFLplusplus/LibAFL](https://web.archive.org/web/20260305102426/https://github.com/AFLplusplus/LibAFL)
- **libfuzzer** – [https://llvm.org/docs/LibFuzzer.html](https://web.archive.org/web/20260305102426/https://llvm.org/docs/LibFuzzer.html)

#### Code-Coverage and Guided fuzzing

A fuzzer can only work if it knows how far it reaches in the code tested in order to adjust its mutation algorithm, or any type of inputs randomization, and ensure that all the program has been tested. In order to achieve that it uses methods called Code-Coverage (or Guided Fuzzing). When a program is compiled it becomes a long series of assembly instruction, those instructions are very often grouped to perform a particular task and can be seen as a so-called “block”.

Wikipedia[[4]](https://web.archive.org/web/20260305102426/https://en.wikipedia.org/wiki/Basic_block) state that “*In compiler construction, a basic block is a straight-line code sequence with no branches in except to the entry and no branches out except at the exit*.”

To illustrates this let’s compile a very simple C program on Linux:

```
#include <stdio.h>

char saying_hello()
{
printf("Hello Fuzzed!\n");
}

int main(int argc, char *argv[])
{
printf("Hello Fuzzer!\n");

for(int i =0; i <9; i++)
{
saying_hello();
}

return 0;
}
```

After compiling the program and opening it in Ghidra[[5]](https://web.archive.org/web/20260305102426/https://ghidra-sre.org/) we can see the following:

![](https://web.archive.org/web/20260305102426im_/https://bushido-sec.com/wp-content/uploads/2023/06/image-8.png)

Here the disassembled code is grouped in “blocks” which represent the “flow” the program will execute. Since we asked the program to do a loop and print a message at each iteration we can see our main block, the condition check for the loop block, the call to the function saying hello and finally the last block is exiting the software. While this example is very trivial, you can imagine that in real world application there is thousands of blocks which represent a complex flow.

1.  **Bit Flipping**: This strategy involves randomly flipping bits within an input file, altering its contents at the binary level. By modifying individual bits, bit flipping can uncover vulnerabilities caused by unexpected interactions between program components.
2.  **Byte Flipping**: Similar to bit flipping, byte flipping focuses on altering the content of input files at the byte level. By changing the values of individual bytes, this strategy can target specific areas of interest within the input data structure.
3.  **Arithmetic Mutation**: This strategy aims to modify numerical values within the input data. It includes operations such as incrementing, decrementing, adding, subtracting, or multiplying numeric values to explore boundary conditions and exceptional scenarios.
4.  **Interesting value:** The fuzzer has a list of known “interesting” 8-, 16-, and 32-bit values to try. The stepover is 8 bits.
5.  **Dictionary entries:** Deterministic injection of dictionary terms. This can be shown as “user” or “auto”, depending on whether the fuzzer is using a user-supplied dictionary (-x) or an auto-created one. You will also see “over” or “insert”, depending on whether the dictionary words overwrite existing data or are inserted by offsetting the remaining data to accommodate their length.
6.  **Splicing:** A last-resort strategy that kicks in after the first full queue cycle with no new paths. It is equivalent to ‘havoc’, except that it first splices together two random inputs from the queue at some arbitrarily selected midpoint.

#### Sanitizer | Checks

- **ASAN** = Address SANitizer, finds memory corruption vulnerabilities like use-after-free, NULL pointer dereference, buffer overruns, etc. Enabled with `export AFL_USE_ASAN=1` before compiling.
- **MSAN** = Memory SANitizer, finds read accesses to uninitialized memory, e.g., a local variable that is defined and read before it is even set. Enabled with `export AFL_USE_MSAN=1` before compiling.
- **UBSAN** = Undefined Behavior SANitizer, finds instances where – by the C and C++ standards – undefined behavior happens, e.g., adding two signed integers where the result is larger than what a signed integer can hold. Enabled with `export AFL_USE_UBSAN=1` before compiling.
- **CFISAN** = Control Flow Integrity SANitizer, finds instances where the control flow is found to be illegal. Originally this was rather to prevent return oriented programming (ROP) exploit chains from functioning. In fuzzing, this is mostly reduced to detecting type confusion vulnerabilities – which is, however, one of the most important and dangerous C++ memory corruption classes! Enabled with `export AFL_USE_CFISAN=1` before compiling.
- **TSAN** = Thread SANitizer, finds thread race conditions. Enabled with `export AFL_USE_TSAN=1` before compiling.
- **LSAN** = Leak SANitizer, finds memory leaks in a program. This is not really a security issue, but for developers this can be very valuable. Note that unlike the other sanitizers above this needs `__AFL_LEAK_CHECK();` added to all areas of the target source code where you find a leak check necessary! Enabled with `export AFL_USE_LSAN=1` before compiling. To ignore the memory-leaking check for certain allocations, `__AFL_LSAN_OFF();` can be used before memory is allocated, and `__AFL_LSAN_ON();` afterwards. Memory allocated between these two macros will not be checked for memory leaks.

AFL++ sanitizer can be useful for identifying and preventing memory errors and vulnerabilities in software through dynamic analysis, improving overall code security. However, the use of sanitizers tends to slow down fuzzing and increase memory consumption because they add additional runtime checks and instrumentation, leading to increased overhead and resource usage.

#### White-box | Grey-box | Black-box

For now, we only talked about a certain way of fuzzing a program: compiling & instrumenting a source code based program and fuzzing it. While it’s one way of doing it, called white-box, there is different possibilities for one to run a fuzzing campaign against a target. Let’s briefly summarized those options:

- **White-box:** It consists in compiling and instrumenting source code that we have access too, using a tool such as AFL++ or libfuzzer to instrument the binary and then run a campaign.
- **Grey-box:** It’s a mix between white and black box fuzzing, basically let say that you access to the source code of an API from a program, but not the program itself. You would then use the API (instrumented, or not) in order to run your fuzzing campaign.
- **Black-box:** Probably one of the most difficult one (or is it?) but very interesting since it requires more setup, more research, and thus gives an edge to the researcher that is willing to put the efforts in order to actually fuzz the target.

------------------------------------------------------------------------

### Compiling and Setting AFL++

- Download and extract the last release: [https://github.com/AFLplusplus/AFLplusplus/releases](https://web.archive.org/web/20260305102426/https://github.com/AFLplusplus/AFLplusplus/releases)

**Install the following dependencies**

```
sudo apt-get update
sudo apt-get install -y build-essential python3-dev automake cmake git flex bison libglib2.0-dev libpixman-1-dev python3-setuptools python3-pip
sudo apt-get install -y gcc-$(gcc --version|head -n1|sed 's/\..*//'|sed 's/.* //')-plugin-dev libstdc++-$(gcc --version|head -n1|sed 's/\..*//'|sed 's/.* //')-dev
sudo apt-get install -y ninja-build # for QEMU mode
pip install unicorn

# Install a specific version of LLVM:
wget https://apt.llvm.org/llvm.sh
chmod +x llvm.sh
sudo ./llvm.sh 16 # <version number>

# cd AFLplusplus folder and run the following commands
export LLVM_CONFIG=llvm-config-16
# Adding var in sudo
sudo visudo
# Append the following line to the file: 
Defaults env_keep += "LLVM_CONFIG=llvm-config-16"

# Download AFL
git clone https://github.com/AFLplusplus/AFLplusplus
cd AFLplusplus
make
sudo make install
```
