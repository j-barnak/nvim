2025-01-31 • 12 minute read

# Fuzzing Made Easy #1: A beginner’s guide to writing a fuzzing harness

![Photo of Marc Heuse](https://srlabs.de/img/assets/authors/srl_headshot_marc_heuse-320.c5b3b05101.avif)

[Marc Heuse @marcheuse](https://www.linkedin.com/in/marcheuse/)

> [h0mbre](https://h0mbre.github.io/Fuzzing-Like-A-Caveman-6/): “Harnessing targets is some of the most satisfying work related > to fuzzing. It feels great to successfully sandbox a target and have it play nice with your fuzzer.”

### Key takeaways

- **Identify the target function:** Choose your fuzzing candidate wisely. Examples and tutorials of the target library are usually a good guide on how to interface the harness effectively.
- **Resource management:** Implement a cleanup to prevent a memory leak and to maintain consistency across fuzzing iterations (see xmlFreeTextReader(doc)).
- **Validation checks:** Always check (and maybe parse) the returned result of the function you are fuzzing. Look out for pointers to invalid memory addresses and remember that you must trigger the library’s parsing functionality as completely as possible.
- **Keep improving:** Fuzzing is an iterative process, and your harness may evolve as you gain insights into your application's behavior under various inputs.  In this first article of our series, we focus on customizing a fuzzing harness — the key to effective fuzz testing. We assume you know the basics of fuzzing and how to use tools like AFL++ and Honggfuzz.

Fuzzing is a powerful technique, but without a harness, even advanced tools like AFL++ and Honggfuzz are constrained in their ability to test complex targets. A harness allows these tools to interface seamlessly with intricate APIs or non-standard input formats. That way, deeper vulnerabilities can be uncovered more efficiently. To follow along, you need basic C coding skills and experience with Linux.

## Introduction

A fuzzing harness is a program that enables fuzz testing of specific functions. It connects the fuzzer to the software under test (“SUT”). The harness translates test inputs from the fuzzing engine into a format the SUT can understand.

![Fuzzing: automated data mutation to trigger bugs](https://srlabs.de/img/content/blog/post-assets/guide-to-writing-fuzzing-harness/Fig1-1305.989f9bb866.avif)

Figure 1. Fuzzing: automated data mutation to trigger bugs

## Benefits of a good fuzzing harness

A well-designed fuzzing harness uncovers hidden bugs that might otherwise go unnoticed. Here’s how it boosts your fuzzing efforts:

1.  **Input Translation**: First, the harness ensures the fuzzer interacts with the target SUT correctly. Many applications require inputs in specific formats or through specific interfaces, and a well-built harness ensures that the fuzzing tool can meet those requirements.

2.  **Maximized Code Coverage**: Next, a solid harness optimizes code coverage by activating various API configurations. This helps the fuzzer explore more code, increasing the likelihood of finding vulnerabilities.

3.  **Continuous Fuzzing**: When it comes to continuous fuzzing, especially in CI/CD pipelines, a good harness constantly probes your code for vulnerabilities ([Klooster et al 2023](https://pure.rug.nl/ws/portalfiles/portal/915105317/Continuous_Fuzzing_A_Study_of_the_Effectiveness_and_Scalability_of_Fuzzing_in_CI_CD_Pipelines.pdf?t)). A harness providing scalable tests can make all the difference, helping you catch bugs early and adapt to changes in the codebase. (Though, as we’ll explain in a future post, there are better ways to approach this :-))

4.  **Targeted Testing**: Lastly, a harness can be customized to focus on specific parts of an application. This allows for more precise bug hunting, especially when paired with advanced techniques like in-memory fuzzing or detailed coverage metrics ([Haboob](https://blog.haboob.sa/blog/modern-harnessing-meets-in-memory-fuzzing)).

## Prepare for writing a fuzzing harness

In this article, we focus on harness generation for C/C++ targets. The approach is similar in other development languages like Rust, GO, and Python. We’ll feature these in another article.

For C/C++, there is an industry-standard function for writing fuzzing harnesses: `LLVMFuzzerTestOneInput()`:

``` c
#include <stdio.h>
#include <stdint.h>

// If the target needs to be initialized once then put
// these calls in this function:
int LLVMFuzzerInitialize(int *argc, char ***argv) {
  return 0;
}

// This is the harness function, here you apply the mutated
// input in “data” with size “size” to the target function.
int LLVMFuzzerTestOneInput(const uint8_t *data, size_t size) {
  // 1. Check first that “size” is the necessary length we
  // need and return otherwise

  // 2. Transform “data” of “size” to the necessary 
  // parameters of the target functions

  // 3. Call the initial functions necessary to set up the 
  // call you want to fuzz

  // 4. Call the target function with the mutated input

  // 5. Check return code and returned data validity

  // 6. If necessary, perform cleanup and reset the state.
  // Avoid memory leaks by any means!

  return 0;
}
```

In this example, we inspect libxml2, a highly versatile and widely used library for parsing, validating, and manipulating XML and HTML documents. Many higher-level libraries (e.g., lxml in Python) use libxml2 as their underlying engine to provide user-friendly APIs while retaining the power of C-level performance. libxml2 works across various platforms including Linux, Windows, macOS, and embedded systems.

First, we download libxml2 and compile it for fuzzing. For beginners, the hardest part is taming the build system to successfully compile the target for fuzzing. In this example, we fuzz using AFL++, but the approach works just as well with libfuzzer, honggfuzz, or libAFL.

To avoid frustration, follow these easy steps to download and compile libxml2 for fuzzing:

1.  **Download the latest version of libxml2**

``` bash
git clone https://github.com/GNOME/libxml2
cd libxml2
```

2.  **Compile libxml2 for fuzzing**

We will do this in three steps:

**2.1. Run the ls command**

It reveals you can use cmake or autogen. Let us use autogen:

``` bash
./autogen.sh
```

**2.2. Configure the libxml2 library**

Configure it as a static library and use the AFL++ compiler engine for compiling the target for fuzzing. (Additionally, we will turn off Python support because we do not need it. You can and should disable everything you do not need or are not interested in):

``` bash
CC=afl-cc ./configure --disable-shared --without-python
```

**2.3. Compile it**

Run the following command:

``` bash
make -j4
```

``` c
XmlTextReaderPtr xmlReaderForMemory(const char *buffer, int size, const char *URL, const char *encoding, int options);
```

We can assign our input data and size to buffer and size of the function. Looking at the documentation, examples, or the source code reveals that we can set URL and encoding to NULL and options to 0.

## Create a fuzzing harness

------------------------------------------------------------------------

### What We’ve Covered and What’s Ahead

Missed an article? Here’s the list:

✅ #0: [Fuzzing Made Easy: Outline](https://srlabs.de/blog/fuzzing-made-easy-outline)

✅ #1: [How to write a harness](https://srlabs.de/blog/guide-to-writing-fuzzing-harness)

✅ #2: [Unlocking the secrets of effective fuzzing harnesses](https://srlabs.de/blog/unlocking-secrets-effective-fuzzing-harness)
