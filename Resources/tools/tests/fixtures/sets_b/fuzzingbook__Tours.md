# Tours through the Book

This book is *massive*. With more than 20,000 lines of code and 150,000 words of text, a printed version would cover more than 1,200 pages of text. Obviously, we do not assume that everybody wants to read everything.

While the chapters of this book can be read one after the other, there are many possible paths through the book. In this graph, an arrow $A \rightarrow B$ means that chapter $A$ is a prerequisite for chapter $B$. You can pick arbitrary paths in this graph to get to the topics that interest you most:

*[diagram: Fuzzer]*

But since even this map can be overwhelming, here are a few *tours* to get you started. Each of these tours allows you to focus on a particular view, depending on whether you are a programmer, student, or researcher.

## The Pragmatic Programmer Tour

You have a program to test. You want to generate tests as quickly as possible and as thoroughly as possible. You don't care so much *how* something is implemented, but it should get the job done. You want to learn how to *use* things.

1.  **Start with [Introduction to Testing](https://www.fuzzingbook.org/html/Intro_Testing.html) to get the basic concepts.** (You would know most of these anyway, but it can't hurt to get quick reminders).

2.  **Use the simple fuzzers from [the chapter on Fuzzers](https://www.fuzzingbook.org/html/Fuzzer.html)** to test your program against the first random inputs.

3.  **Get [coverage](https://www.fuzzingbook.org/html/Coverage.html) from your program** and use coverage information to [guide test generation towards code coverage](https://www.fuzzingbook.org/html/GreyboxFuzzer.html).

4.  **Define an [input grammar](https://www.fuzzingbook.org/html/Grammars.html) for your program** and use this grammar to thoroughly fuzz your program with syntactically correct inputs. As fuzzer, we would recommend a [grammar coverage fuzzer](https://www.fuzzingbook.org/html/GrammarCoverageFuzzer), as this ensures coverage of input elements.

5.  If you want **more control over the generated inputs,** consider [probabilistic fuzzing](https://www.fuzzingbook.org/html/ProbabilisticGrammarFuzzer.html) and [fuzzing with generator functions](https://www.fuzzingbook.org/html/GeneratorGrammarFuzzer.html).

6.  If you want to **deploy a large set of fuzzers**, learn how to [manage a large set of fuzzers](https://www.fuzzingbook.org/html/FuzzingInTheLarge.html).

In each of these chapters, start with the "Synopsis" parts; these will give you quick introductions on how to use things, as well as point you to relevant usage examples. With this, enough said. Get back to work and enjoy!

## The Page-by-Page Tours

These tours are how the book is organized. Having gone through the [Introduction to Testing](https://www.fuzzingbook.org/html/Intro_Testing.html) for the basic concepts, you can read your way through these parts:

1.  **The [lexical tour](https://www.fuzzingbook.org/html/02_Lexical_Fuzzing.html)** focuses on *lexical* test generation techniques, i.e. techniques that compose an input character by character and byte by byte. Very fast and robust techniques with a minimum of bias.

2.  **The [syntactical tour](https://www.fuzzingbook.org/html/03_Syntactical_Fuzzing.html)** focuses on *grammars* as a means to specify the syntax of inputs. The resulting test generators produce syntactically correct inputs, making tests much faster, and provide lots of control mechanisms for the tester.

3.  **The [semantic tour](https://www.fuzzingbook.org/html/04_Semantical_Fuzzing.html)** makes use of *code semantics* to shape and guide test generation. Advanced techniques include extracting input grammars, mining function specifications, and symbolic constraint solving to cover as many code paths as possible.

4.  **The [application tour](https://www.fuzzingbook.org/html/05_Domain-Specific_Fuzzing.ipynb)** applies the techniques defined in the earlier parts on domains such as Web servers, user interfaces, APIs, or configurations.

5.  **The [management tour](https://www.fuzzingbook.org/html/06_Managing_Fuzzing.html)** finally focuses on how to handle and organize large sets of test generators, and when to stop fuzzing.

Most of these chapters start with a "Synopsis" section that explains how to use the most important concepts. You can choose whether you want a "usage" perspective (then just read the synopsis) or an "understanding" perspective (then read on).

## The Undergraduate Tour

You are a student of computer science and/or software engineering. You want to know basics of testing and related fields. Beyond just *using* techniques, you want to dig deeper into algorithms and implementations. We have the following recommendation for you:

1.  Start with [Introduction to Testing](https://www.fuzzingbook.org/html/Intro_Testing.html) and [Coverage](https://www.fuzzingbook.org/html/Coverage.html) to get the **basic concepts.** (You may know some of these already, but hey, you're a student, right?)

2.  **Learn how simple fuzzers work** from [the chapter on Fuzzers](https://www.fuzzingbook.org/html/Fuzzer.html). This already gives you tools that took down 30% of UNIX utilities in the 90s. What happens if you test some tool that has never been fuzzed before?

3.  **[Mutation-based fuzzing](https://www.fuzzingbook.org/html/MutationFuzzer.html)** is pretty much the standard in fuzzing today: Take a set of seeds, and mutate them until we find a bug.

4.  **Learn how [grammars](https://www.fuzzingbook.org/html/Grammars.html) can be used to generate syntactically correct inputs.** This makes test generation much more efficient, but you have to write (or [mine](https://www.fuzzingbook.org/html/GrammarMiner.html)) a grammar in the first place.

5.  **Learn how to [fuzz APIs](https://www.fuzzingbook.org/html/APIFuzzer.html) and [graphical user interfaces](https://www.fuzzingbook.org/html/GUIFuzzer.html)**. Both of these are important domains for software test generation.

6.  **Learn how to [reduce failure-inducing inputs](https://www.fuzzingbook.org/html/Reducer.html) to a minimum automatically**. This is a great time saver for debugging, especially in conjunction with automated testing.

For all these chapters, experiment with the implementations to understand their concepts. Feel free to experiment as you wish.

If you are a teacher, the above chapters can be useful in programming and/or software engineering courses. Make use of slides and/or live programming, and have students work on exercises.

## The Graduate Tour

On top of the "Undergraduate" tour, you want to get deeper into test generation techniques, including techniques that are more demanding.

1.  **[Search-based testing](https://www.fuzzingbook.org/html/SearchBasedFuzzer.html)** allows you to guide test generation towards specific goals, such as code coverage. Robust and efficient.

2.  Get an introduction to **[configuration testing](https://www.fuzzingbook.org/html/ConfigurationFuzzer.html)**. How does one test and cover a system that comes with multiple configuration options?

3.  **[Mutation analysis](https://www.fuzzingbook.org/html/MutationAnalysis.html)** seeds synthetic defects (mutations) into program code to check whether the tests find them. If the tests do not find mutations, they likely won't find real bugs either.

4.  **Learn how to [parse](https://www.fuzzingbook.org/html/Parser.html) inputs** using grammars. If you want to analyze, decompose, mutate existing inputs, you need a parser for that.

5.  **[Concolic](https://www.fuzzingbook.org/html/ConcolicFuzzer.html) and [symbolic](https://www.fuzzingbook.org/html/SymbolicFuzzer.html) fuzzing** solve constraints along program paths to reach code that is hard to test. Used wherever reliability is paramount; also a hot research topic.

6.  **Learn how to [estimate when to stop fuzzing](https://www.fuzzingbook.org/html/WhenToStopFuzzing.html)**. There has to be a stop at some point, right?

For all these chapters, experiment with the code; feel free to create your own variations and extensions. This is how we get to research!

If you are a teacher, the above chapters can be useful in advanced courses on software engineering and testing. Again, you can make use of slides and/or live programming, and have students work on exercises.

## The Black-Box Tour

This tour focuses on *black-box fuzzing* – that is, techniques that work without feedback from the program under test. Have a look at

1.  **[Basic fuzzing](https://www.fuzzingbook.org/html/Fuzzer.html)**. This already gives you tools that took down 30% of UNIX utilities in the 90s. What happens if you test some tool that has never been fuzzed before?

2.  **[Syntactical fuzzing](https://www.fuzzingbook.org/html/03_Syntactical_Fuzzing.html)** focuses on *grammars* as a means to specify the syntax of inputs. The resulting test generators produce syntactically correct inputs, making tests much faster, and provide lots of control mechanisms for the tester.

3.  **[Semantic fuzzing](https://www.fuzzingbook.org/html/FuzzingWithconstraints.html)** attaches *constraints* to grammars, making inputs not only syntactically valid, but also *semantically* valid - and empowering you to shape test inputs just like you want them,

4.  **[Domain-specific fuzzing](https://www.fuzzingbook.org/html/05_Domain-Specific_Fuzzing.ipynb)** showing a number of applications of these techniques, from configurations to graphical user interfaces.

5.  If you want to **deploy a large set of fuzzers**, learn how to [manage a large set of fuzzers](https://www.fuzzingbook.org/html/FuzzingInTheLarge.html).

## The White-Box Tour

This tour focuses on *white-box fuzzing* – that is, techniques that leverage feedback from the program under test. Have a look at

1.  **[Coverage](https://www.fuzzingbook.org/html/Coverage.html)** to get the basic concepts of coverage and how to measure it for Python.

2.  **[Mutation-based fuzzing](https://www.fuzzingbook.org/html/MutationFuzzer.html)** is pretty much the standard in fuzzing today: Take a set of seeds, and mutate them until we find a bug.

3.  **[Greybox fuzzing](https://www.fuzzingbook.org/html/GreyboxFuzzer.html)** with algorithms from the popular American Fuzzy Lop (AFL) fuzzer.

4.  **[Information Flow](https://www.fuzzingbook.org/html/InformationFlow.html)** and **[Concolic Fuzzing](https://www.fuzzingbook.org/html/ConcolicFuzzer.html)** showing how to capture information flow in Python programs and how to leverage it to produce more intelligent test cases.

5.  **[Symbolic Fuzzing](https://www.fuzzingbook.org/html/SymbolicFuzzer.html)**, reasoning about the behavior of a program without executing it.

## The Researcher Tour

On top of the "Graduate" tour, you are looking for techniques that are somewhere between lab stage and widespread usage – in particular, techniques where there is still room for lots of improvement. If you look for research ideas, go for these topics.

1.  **[Mining function specifications](https://www.fuzzingbook.org/html/DynamicInvariants.html)** is a hot topic in research: Given a function, how can we infer an abstract model that describes its behavior? The conjunction with test generation offers several opportunities here, in particular for dynamic specification mining.

2.  **[Mining input grammars](https://www.fuzzingbook.org/html/GrammarMiner.html)** promises to join the robustness and ease of use of lexical fuzzing with the efficiency and speed of syntactical fuzzing. The idea is to mine an input grammar from a program automatically, which then serves as base for syntactical fuzzing. Still in an early stage, but lots of potential.

3.  **[Probabilistic grammar fuzzing](https://www.fuzzingbook.org/html/ProbabilisticGrammarFuzzer.html)** gives programmers lots of control over which elements should be generated. Plenty of research possibilities at the intersection of probabilistic fuzzing and mining data from given tests, as sketched in this chapter.

4.  **[Fuzzing with generators](https://www.fuzzingbook.org/html/GeneratorGrammarFuzzer.html)** and **[Fuzzing with constraints](https://www.fuzzingbook.org/html/FuzzingWithConstraints.html)** gives programmers the ultimate control over input generation, namely by allowing them to define their own generator functions or to define their own input constraints. The big challenge is: How can one best exploit the power of syntactic descriptions with a minimum of contextual constraints?

5.  **[Carving unit tests](https://www.fuzzingbook.org/html/Carver.html)** brings the promise of speeding up test execution (and generation) dramatically, by extracting unit tests from program executions that replay only individual function calls (possibly with new, generated arguments). In Python, carving is simple to realize; here's plenty of potential to toy with.

6.  **Testing [web servers](https://www.fuzzingbook.org/html/WebFuzzer.html) and [GUIs](https://www.fuzzingbook.org/html/GUIFuzzer.html)** is a hot research field, fueled by the need of practitioners to test and secure their interfaces (and the need of other practitioners to break through these interfaces). Again, there's still lots of unexplored potential here.

7.  **[Greybox fuzzing](https://www.fuzzingbook.org/html/GreyboxFuzzer.html) and [greybox fuzzing with grammars](https://www.fuzzingbook.org/html/GreyboxGrammarFuzzer.html)** bring in *statistical estimators* to guide test generation towards inputs and input properties that are most likely to discover new bugs. The intersection of testing, program analysis, and statistics offers lots of possibilities for future research.

For all these topics, having Python source available that implements and demonstrates the concepts is a major asset. You can easily extend the implementations with your own ideas and run evaluations right in a notebook. Once your approach is stable, consider porting it to a language with a wider range of available subjects (such as C, for example).

## The Author Tour

This is the ultimate tour – you have learned everything there is and want to contribute to the book. Then, you should read two more chapters:

1.  The **[guide for authors](https://www.fuzzingbook.org/html/Guide_for_Authors.html)** gives an introduction on how to contribute to this book (coding styles, writing styles, conventions, and more).

2.  The **[template chapter](https://www.fuzzingbook.org/html/Template.html)** serves as a blueprint for your chapter.

If you want to contribute, feel free to contact us – preferably before writing, but after writing is fine just as well. We will be happy to incorporate your material.

## Lessons Learned

- You can go through the book from beginning to end...
- ...but it may be preferable to follow a specific tour, based on your needs and resources.
- Now [go and explore generating software tests](https://www.fuzzingbook.org/html/index.html)!
