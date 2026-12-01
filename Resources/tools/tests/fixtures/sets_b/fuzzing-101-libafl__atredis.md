# Intro

## Why LibAFL

Fuzzing is great! Throwing randomized inputs at a target really fast can have unreasonable effectiveness with the right setup. When starting with a new target a fuzzing harness can iterate along with your reversing/auditing efforts and you can sleep well at night knowing your cores are taking the night watch. When looking for bugs our time is often limited; any effort spent on tooling needs to be time well spent. LibAFL is a great library that can let us quickly adapt a fuzzer to our specific target. Not every target fits nicely into the “Command-line program that parses a file” category, so LibAFL lets us craft fuzzers for our specific situations. This adaptability opens up the power of fuzzing for a wider range of targets.

## Why a workshop

The following material comes from an internal workshop used as an introduction to LibAFL. This post is a summary of the workshop, and includes [a repository of exercises and examples](https://github.com/atredis-jordan/libafl-workshop-blog) for following along at home. It expects some existing understanding of rust and fuzzing concepts. (If you need a refresher on rust: [google’s comprehensive rust](https://google.github.io/comprehensive-rust/) is great.)

There are already a few good resources for learning about LibAFL.

- The “LibAFL Book” was created by a few of the LibAFL maintainers, and is a wonderful resource. <https://aflplus.plus/libafl-book/>
- epi has a great series of posts that delve into the creation of a few example fuzzers using LibAFL. <https://epi052.gitlab.io/notes-to-self/blog/2021-11-01-fuzzing-101-with-libafl/>
- The LibAFL repository itself contains a number of useful examples that can be a reference for your own fuzzers. <https://github.com/AFLplusplus/LibAFL/tree/main/fuzzers>

This workshop seeks to add to the existing corpus of example fuzzers built with LibAFL, with a focus on customizing fuzzers to our targets. You will also find a few starter problems for getting hands on experience with LibAFL. Throughout the workshop we try to highlight the versatility and power of the library, letting you see where you can fit a fuzzer in your flow.

## Course Teaser

As an aside, if you are interested in this kind of thing (security tooling, bugs, fuzzing), you may be interested in our Symbolic Execution course. [We have a virtual session planned for Febuary 2024 with ringzer0](https://ringzer0.training/trainings/practical-symbolic-execution.html). There is more information at the end of this post.

# The Fuzzers

## The target

Throughout the workshop we beat up on a simple target that runs on Linux. This target is not very interesting, but acts as a good example target for our fuzzers. It takes in some text, line by line, and replaces certain identifiers (like `{{XXd3sMRBIGGGz5b2}}`) with names. To do so, it contains a function with a very large lookup tree. In this function many lookup cases can result in a segmentation fault.

``` plaintext
//...
    const char* uid_to_name(const char* uid) {
        /*...*/ // big nested mess of switch statements
                        switch (nbuf[14]) {
                        case 'b':
                            // regular case, no segfault
                            addr = &names[0x4b9];
                            LOG("UID matches known name at %p", addr);
                            return *addr;
                        /*...*/
                        case '7':
                            // a bad case
                            addr = ((const char**)0x68c2);
                            // SEGFAULT here
                            LOG("UID matches known name at %p", addr);
                            return *addr;
                        /*...*/
```

This gives us a target that has many diverting code paths, and many reachable “bugs” to find. As we progress we will adapt our fuzzers to this target, showing off some common ways we can mold a fuzzer to a target with LibAFL.

You can find our target here, and the repository includes a couple variations that will be useful for later examples. [./fuzz_target/target.c](https://github.com/atredis-jordan/libafl-workshop-blog/blob/main/fuzz_target/target.c)

## Pieces of a Fuzzer

Before we dive into the examples, let’s establish an quick understanding of modern fuzzer internals. LibAFL breaks a fuzzer down into pieces that can be swapped out or changed. LibAFL makes great use of [rust’s trait system](https://google.github.io/comprehensive-rust/methods-and-traits/traits.html) to do this. Below we have a diagram of a very simple fuzzer.

![](https://atredis.com/blog/2023/12/4/a-libafl-introductory-workshop/images/basic-fuzzer.webp)

A block diagram of a minimal fuzzer

The script for this fuzzer could be as simple as the following.

``` plaintext
while ! [ -f ./core.* ]
do
    head -c 900 /dev/urandom > ./testfile
    cat ./testfile | ./target
done
```

The simple fuzzer above follows three core steps.

1.  Makes a randomized input

2.  Runs the target with the new input

3.  Keeps the created input if it causes a “win” (in this case a win is crash that produces a core file)

# Example Problem

At this point, we have a separate target you may want to experiment with! It is a program that contains a small maze, and gives you a chance to create a fuzzer with some custom feedback or mutations to better traverse the maze and discover a crash. Play around with some of the concepts we have introduced here, and see how fast your fuzzer can solve the maze.

[./maze_target/](https://github.com/atredis-jordan/libafl-workshop-blog/tree/main/maze_target/)

``` plaintext
[jordan maze_target]$ ./maze -p

██████████████
█.██......█ ██
█....██ █.☺  █
██████  █ ██ █
██   ██████  █
█  █  █     ██
█ ███   ██████
█  ███ ██   ██
██   ███  █  █
████ ██  ███ █
█    █  ██ █ █
█ ████ ███ █ █
█          █
████████████

Found:

  ############
  #          #
# # ### #### #
# # ##  #...@#
# ###  ##.####
#  #  ###...##
##   ## ###..#
######...###.#
##.....#..#..#
#..######...##
#.##.#  ######
#....# ##....#
## #......##.#
[Testcase #0] run time: 0h-0m-2s, clients: 1, corpus: 49, objectives: 0, executions: 5745, exec/sec: 2.585k
Found:

  ############
  #          #
# # ### ####@#
# # ##  #....#
# ###  ##.####
#  #  ###...##
##   ## ###..#
######...###.#
##.....#..#..#
#..######...##
#.##.#  ######
#....# ##....#
## #......##.#
[Testcase #0] run time: 0h-0m-3s, clients: 1, corpus: 50, objectives: 0, executions: 8892, exec/sec: 2.587k
```

------------------------------------------------------------------------

# Going Faster

## Persistent Fuzzer

In previous examples, we have made use of the `ForkserverExecutor` which works with the forkserver that `afl-clang-fast` inserted into our target. While the fork server does give us a great speed boost by reducing the start-up time for each target process, we still require a new process for each test case. If we can instead run multiple test cases in one process, we can speed up our fuzzing greatly. Running multiple testcases per target process is often called “persistent mode” fuzzing.

As they say in the [AFL++ documentation](https://github.com/AFLplusplus/AFLplusplus/blob/61e27c6b54f7641a168b6acc6ecffb1754c10918/docs/fuzzing_in_depth.md?plain=1#L371):

> Basically, if you do not fuzz a target in persistent mode, then you are just doing it for a hobby and not professionally :-).

``` plaintext
-- Ping from    16937944: D�DAAAATt'AAAAPt'%222�%%%%%%9999'pRR9&&&%%%%%2Tt�{�''pRt�'%99999999'pRR9&&&&&&999AATt'%&'pRt�'%TTTTTTTTTTTTTT9999999'a%''AAA��TTt�'% --
-- Error sending message: Bad file descriptor --
[Stats #0] run time: 0h-0m-5s, clients: 1, corpus: 531, objectives: 13, executions: 26752, exec/sec: 0.000
[Testcase #0] run time: 0h-0m-5s, clients: 1, corpus: 532, objectives: 13, executions: 26760, exec/sec: 0.000
-- Ping from    16937944: D�DAAAATT'%'aRt�'%9999'pRR����������T'%'LLLLLLLLLLLa%'nnnnnmnnnT'AA''��'A�'%'p%''A9999'pRR����������'pRR��R�� --
[2023-11-25T21:29:19Z ERROR libafl::executors::inprocess::unix_signal_handler] Crashed with SIGSEGV
[2023-11-25T21:29:19Z ERROR libafl::executors::inprocess::unix_signal_handler] Child crashed!
```

------------------------------------------------------------------------

# Conclusion

The goal of this workshop is to show the versatility of LibAFL and encourage its use. Hopefully these examples have sparked some ideas of how you can encorporate custom fuzzers against some of your targets. Let us know if you have any questions or spot any issues with our examples. Alternately, if you have an interesting target and want us to find bugs in it for you, please contact us.

## Course Plug

Thanks again for reading! If you like this kind of stuff, you may be interested in our course “Practical Symbolic Execution for VR and RE” where you will learn to create your own symbolic execution harnesses for: reverse engineering, deobfuscation, vulnerability detection, exploit development, and more. The next public offering is in Febuary 2024 as part of ringzer0’s BOOTSTRAP24. We are also available for private offerings on request.

More info here. <https://ringzer0.training/trainings/practical-symbolic-execution.html>
