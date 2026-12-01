# Some applications

- All sorts of theorem provers, including (but not limited to) Isabelle[^1], HOL...
- Dafny (Microsoft Research)[^2], uses Z3.
- KLEE[^3] (uses STP).
- CBMC – Bounded Model Checker for C and C++ programs: <http://www.cprover.org/cbmc/>. Short intro to its innards: <http://www.cprover.org/cbmc/doc/cbmc-slides.pdf>.
- Firewall checker, can check equivalence of two firewalls. <https://github.com/Z3Prover/FirewallChecker>. Nikolaj Bjørner and Karthick Jayaraman – Checking Cloud Contracts in Microsoft Azure[^4], Karthick Jayaraman, Nikolaj Bjørner, Geoff Outhred, Charlie Kaufman – Automated Analysis and Debugging of Network Connectivity Policies[^5].
- Frama-C – a static analyzer, inspects programs without executing them[^6].
- VCC: A Verifier for Concurrent C[^7] – a competitor to Frama-C from Microsoft Research. Seems to be stalled.
- Boogie: An Intermediate Verification Language[^8] (Microsoft Research). Used as a bridge between VCC and Z3.
- Spec# (Microsoft Research)
- Why3 – a platform for deductive program verification, used in Frama-C[^9].
- RISC-V Formal Verification Framework[^10]
- Yosys – a framework for Verilog RTL synthesis[^11].
- IVy – a tool for specifying, modeling, implementing and verifying protocols[^12]. Uses Z3.
- Cryptol[^13]: a language for cryptoalgorithms specification and proving it’s correctness. Uses Z3.
- SPARK – a formally defined computer programming language based on the Ada. It can use Alt-Ergo, Z3, CVC4, etc.
- LiquidHaskell[^14].
- Google’s Operations Research tools has SAT/MaxSAT solver as an engine

15.

- Musketeer – A static analysis approach to automatic [memory] fence insertion[^16].
- Averest is a framework for the specification, verification, and implementation of reactive systems[^17].
- OpenJML – a program verification tool for Java programs that allows you to check the specifications of programs annotated in the Java Modeling Language[^18]. See also: ESC/Java.
- Souper: A Synthesizing Superoptimizer[^19]
- See the list of ”Use cases”[^20] where the STP solver is used. Also, for CVC4[^21].
- Linux Kernel folks got interested in SAT: <https://www.kernel.org/doc/html/latest/kbuild/kconfig-language.html#full-sat-solver-for-kconfig>, <https://kernelnewbies.org/KernelProjects/kconfig-sat>.

## 27.1 Compiler’s optimization verification

Your compiler optimized something out, but you’re unsure if your optimization rules are correct, because there are lots of them. You can prove the original expression and the optimized are equal to each other.

This is what I did for my toy decompiler: [16.6.2](017%20Toy%20decompiler.md#section-16.6.2).

“Alive” project:

Nuno P. Lopes, David Menendez, Santosh Nagarakatte, John Regehr – Practical Verification of Peephole Optimizations with Alive[^22].

Another paper: Provably Correct Peephole Optimizations with Alive[^23]. At github: <https://github.com/nunoplopes/alive>.

Nuno Lopes – Verifying Optimizations using SMT Solvers[^24].

## 27.2 All sorts of papers and articles I’ve found interesting

- Martin Hořeňovský about master-key system[^25].

[^1]: <http://isabelle.in.tum.de/>
[^2]: <https://en.wikipedia.org/wiki/Dafny>
[^3]: <https://klee.github.io/>
[^4]: <https://www.microsoft.com/en-us/research/wp-content/uploads/2016/02/nbjorner-icdcit2015.pdf>
[^5]: <https://www.microsoft.com/en-us/research/wp-content/uploads/2016/02/secguru.pdf>
[^6]: <http://frama-c.com/>
[^7]: <https://www.microsoft.com/en-us/research/project/vcc-a-verifier-for-concurrent-c/>
[^8]: <https://www.microsoft.com/en-us/research/project/boogie-an-intermediate-verification-language/>
[^9]: <http://why3.lri.fr/>
[^10]: <https://github.com/SymbioticEDA/riscv-formal>
[^11]: <http://www.clifford.at/yosys/>
[^12]: <http://microsoft.github.io/ivy/>
[^13]: <http://cryptol.net>, <https://github.com/GaloisInc/cryptol>
[^14]: <https://ucsd-progsys.github.io/liquidhaskell-blog/>
[^16]: <https://arxiv.org/pdf/1312.1411.pdf>, <http://www.cprover.org/wmm/musketeer/>
[^17]: <http://www.averest.org/>
[^18]: <http://www.openjml.org/>
[^19]: <https://arxiv.org/abs/1711.04422>, <https://github.com/google/souper>, <https://news.ycombinator.com/item?id=10463312>, <https://blog.regehr.org/archives/1252>.
[^20]: <https://github.com/stp/stp/blob/master/docs/index.rst#use-cases>
[^21]: <https://cvc4.github.io/third-party-applications.html>
[^22]: <http://web.ist.utl.pt/nuno.lopes/pubs/alive-cacm18.pdf>
[^23]: <http://www.cs.utah.edu/~regehr/papers/pldi15.pdf>
[^24]: <https://llvm.org/devmtg/2013-11/slides/Lopes-SMT.pdf>
[^25]: <https://codingnest.com/modern-sat-solvers-fast-neat-and-underused-part-2-of-n/>, <https://codingnest.com/files/thesis.pdf>
