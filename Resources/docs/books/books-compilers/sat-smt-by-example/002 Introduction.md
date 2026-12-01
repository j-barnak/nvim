# Introduction

The SAT problem is evidently a killer app, because it is key to the solution of so many other problems.

Donald Knuth, 1974 ACM Turing Award Recipient, from The Art of Computer Programming, section 7.2.2.2

The practical solving of SAT is a key technology for computer science in the 21st century

Edmund Clarke, 2007 ACM Turing Award Recipient

The SAT problem is at the core of arguably the most fundamental question in computer science: What makes a problem hard?

Stephen Cook, 1982 ACM Turing Award Recipient

Major progresses in logic may come from SAT

Moshe Vardi

## 1.1 What is this all about?

SAT/SMT solvers can be viewed as solvers of huge systems of equations. The difference is that SMT solvers takes systems in arbitrary format, while SAT solvers are limited to Boolean equations in CNF[^1] form.

A lot of real world problems can be represented as problems of solving system of equations.

## 1.2 Praise

See here: <https://smt.st>.

## 1.3 As recommended reading at several universities

For a list, see: <https://smt.st>.

## 1.4 Thanks

Armin Biere has patiently answered to my endless and boring questions.

Leonardo Mendonça de Moura[^2], Nikolaj Bjørner[^3], Johannes Altmanninger[^4] and Mate Soos[^5] have also helped.

Masahiro Sakai[^6] has helped with numberlink puzzle: [8.8](009%20Recreational%20mathematics%20and%20puzzles.md#section-8.8).

Helped with KLEE: Cristian Cadar[^7], Frank Busse[^8].

Chad Brewbaker, Evan Wallace, Ben Gardiner, and Wojciech Niedbala have fixed some bugs and made improvements.

Antonina Fantalina, Xing Shi Cai, Arseny Nerinovsky, Raphael Wimmer, Andrea Jemmett, Jason Bucata, and Tom Chase have found many bugs. English grammar fixes: Priyanshu Jain, John Winston Garth.

Denis Fokin found a typo.

Martin Nyx Brain has helped with CBMC, etc.

## 1.5 Disclaimer

This collection is a non-academic reading for *end-users*, i.e., programmers, etc.

The author of these lines is no expert in SAT/SMT, by any means. This is not a book, rather a student’s notes. Take it with a grain of salt...

Despite the fact there are many examples for Z3 SMT-solver, the author of these lines is not affiliated with the Z3 team in any way... Nor with any other SAT/SMT teams.

## 1.6 Python

Majority of code in the book is written in Python 3. Basic understanding is recommended.

## 1.7 Latest versions

Latest version is always available at <https://smt.st/SAT_SMT_by_example.pdf>.

Russian version has been dropped – it’s too hard for me to maintain two versions. Sorry.

New parts are appearing here from time to time, see: <https://smt.st/current_tree/ChangeLog>.

## 1.8 Proofreaders wanted!

You see how horrible my English is? Please do not hesitate to drop me an email about my mistakes: dennis(@)yurichev.com.

## 1.9 The source code

Some people find it inconvenient to copy&paste source code from this PDF. You can get the source code here: <https://smt.st/src>.

## 1.10 Subscribe to my news

For news and updates, subscribe to my <https://yurichev.com/blog/> ([RSS](https://yurichev.com/blog/rss.xml)).

Also, subscribe to my [mailing list](https://groups.google.com/forum/#!forum/yurichev) by sending an empty email to **yurichev+subscribe@googlegroups.com**

## 1.11 Is it hype? Yet another fad?

Some people say this is just hype. No, SAT is old and fundamental to CS[^9]. The reason for increased interest in it is that computers got faster over the last couple of decades, so there are attempts to solve old problems using SAT/SMT, which were inaccessible in past.

One significant step is GRASP SAT solver (1996)[^10], known as CDCL[^11], the next is Chaff (2001)[^12].

In 1999, a new paper proposed using SAT instead of BDD for symbolic model checking: Armin Biere, Alessandro Cimatti, Edmund Clarke, Yunshan Zhu – Symbolic Model Checking without BDDs[^13]. See also: <http://fmv.jku.at/biere/talks/Biere-CAV18Award-talk.pdf>.

SMT-LIB mailing list was created in 2002[^14].

Also, SAT/SMT are not special or unique. There are adjacent area like ASP: Answer Set Programming. CSP: Constraint Satisfaction Problems. Also, Prolog programming language.

## 1.12 Backward computation

A nice definition from [The Elements of Artificial Intelligence Using Common LISP by Steven L. Tanimoto](https://www.goodreads.com/book/show/388007.The_Elements_of_Artificial_Intelligence_Using_Common_LISP).

Of course, this is also true for SAT/SMT, CSP, etc...

«Unlike other programming languages, Prolog makes it easy to compute functions “backward.”»

## 1.13 Is this another programming language?

There are folks who come from Haskell, Coq, other theorem provers. There are folks who come from type theory, etc. And sometimes they have a misconception that this is a PL[^15] too.

No, it’s not. It’s just a library/framework/API.

## 1.14 Hacking/tinkering plan

Where can you start hacking?

From easiest to hardest:

- CBMC examples. CBMC[^16] is easy to install. Examples are in pure C, so anybody can hack them without additional training. CBMC exists for Windows.
- KLEE examples. Also in pure C, but KLEE is trickier to install, via docker[^17]... No Windows supports, AFAIR.
- Z3Py examples. These are for Z3 Python API. Only Python knowledge is required. Grep for ”from z3 import *” in *.py files, these are for Z3Py.
- SMT-LIB 2.x examples. Lispy language, way less handy than Python, C++, C#, etc... But this language is *distilled*, and not *contaminated* by Python’s (or C++’s) specific features, operator overloading, etc, so there you can see a clear border between SMT API and API’s implementation in specific PL.
- SAT examples. Low-level. Like assembly language – hard to understand, hard to use, but the most efficient way of using SAT solvers.

So grab [the source code](https://smt.st/src/) for my book and start tinkering...

[^1]: Conjunctive normal form
[^2]: <https://www.microsoft.com/en-us/research/people/leonardo/>
[^3]: <https://www.microsoft.com/en-us/research/people/nbjorner/>
[^4]: <https://github.com/krobelus>
[^5]: <https://www.msoos.org/>
[^6]: <https://twitter.com/masahiro_sakai>
[^7]: <https://github.com/ccadar>
[^8]: <https://github.com/251>
[^9]: Computer science
[^10]: <https://www.cs.cmu.edu/~emc/15-820A/reading/grasp_iccad96.pdf>
[^11]: Conflict-driven clause learning
[^12]: <http://www.princeton.edu/~chaff/publication/DAC2001v56.pdf>
[^13]: <http://fmv.jku.at/papers/BiereCimattiClarkeZhu-TACAS99.pdf>
[^14]: <https://cs.nyu.edu/pipermail/smt-lib/2002/>
[^15]: Programming Language
[^16]: <http://www.cprover.org/cbmc/>
[^17]: <https://klee.github.io/docker/>
