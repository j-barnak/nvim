# Social Golfer Problem

Twenty golfers wish to play in foursomes for 5 days. Is it possible for each golfer to play no more than once with any other golfer?

...

Event organizers for bowling, golf, bridge, or tennis frequently tackle problems of this sort, unaware of the problem complexity. In general, it is an unsolved problem. A table of known results is maintained by Harvey.

( <http://mathworld.wolfram.com/SocialGolferProblem.html> ) It’s also problem 010 in CSPLIB[^1].

This is the solution that was ported from Markus Triska’s solution written in Prolog[^2].

This is an example solution for 7 golfers, 3 players in group, 9 weeks/days (7-3-9):

<https://smt.st/current_tree/SGP/result.txt>.

I also wanted to check timings when symmertry breaking constraints present and when not. These are my results. All checked on Intel(R) Xeon(R) CPU E3-1270 v3 @ 3.50GHz. Kissat 2.0.1 (2021) SAT solver was used. Time in seconds.

|  |  |  |
|---|---|---|
| G-P-W | with symmetry breaking | without symmetry breaking |
| 2-2-3 | <1 | <1 |
| 3-2-5 | <1 | <1 |
| 3-3-4 | <1 | <1 |
| 4-2-7 | <1 | <1 |
| 4-3-4 | <1 | <1 |
| 4-4-4 | <1 | <1 |
| 4-4-5 | <1 | - |
| 5-2-9 | <1 | <1 |
| 6-2-11 | <1 | - |
| 7-2-13 | <1 | 1 |
| 5-3-7 | 1 | 29 |
| 5-4-5 | 1 | <1 |
| 5-5-6 | 1 | - |
| 6-6-3 | 1 | 1 |
| 8-2-15 | 1 | <1 |
| 9-2-17 | 1 | 1 |
| 6-4-5 | 2 | <1 |
| 10-2-19 | 5 | 7 |
| 7-5-5 | 7 | - |
| 7-6-4 | 11 | - |
| 9-4-8 | 14 | 2649 |
| 9-5-6 | 14 | 75 |
| 9-8-3 | 15 | 4 |
| 8-7-4 | 16 | 1832 |
| 8-3-10 | 18 | 18089 |
| 9-9-3 | 19 | 4 |
| 9-7-4 | 26 | 23 |
| 9-3-11 | 33 | 5867 |
| 10-9-3 | 35 | 6 |
| 9-6-5 | 37 | 49 |
| 10-8-4 | 37 | - |
| 10-5-7 | 40 | 829 |
| 7-3-9 | 55 | 19147 |
| 10-4-9 | 81 | 21702 |
| 10-10-3 | 140 | - |
| 10-7-5 | 171 | - |
| 6-3-8 | 236 | 86172 |
| 10-6-6 | 393 | 4421 |
| 8-5-6 | 1423 | 881 |
| 10-3-13 | 2065 | ? |
| 8-6-5 | 7105 | 689 |
| 7-4-7 | 11021 | ? |
| 6-5-6 | 70026 | 66669 |
| 6-4-7 | ? | - |
| 6-6-4 | ? | - |
| 6-6-7 | ? | ? |
| 7-3-10 | ? | ? |
| 7-4-9 | ? | ? |
| 7-7-7 | ? | ? |
| 7-7-8 | ? | ? |
| 8-3-11 | ? | ? |
| 8-4-10 | ? | ? |
| 8-4-9 | ? | - |
| 8-8-9 | ? | ? |
| 9-4-11 | ? | - |
| 9-9-10 | ? | ? |

’?’ — not solved withing 24 hours. ’-’ — not executed.

Clearly, almost always, symmetry breaking constraints are of help. But there are few cases, when they slows down everything.

Python source code: <https://smt.st/current_tree/SGP/gen.py>. All resulting files: <https://smt.st/current_tree/SGP/results.tar>. Further reading:

- Ian P. Gent and Inês Lynce – [A SAT Encoding for the Social Golfer Problem](https://web.archive.org/web/20061008121707/https://www.inesc-id.pt/ficheiros/publicacoes/2516.pdf).
- Markus Triska: [Webpage](https://www.metalevel.at/sgp/), [Solution Methods for the Social Golfer Problem](https://www.metalevel.at/mst.pdf).
- Warwick Harvey: [Warwick’s Results Page for the Social Golfer Problem](https://web.archive.org/web/20050308115423/http://www.icparc.ic.ac.uk/~wh/golf/), [Solutions to various Social Golfer configurations](https://web.archive.org/web/20050407074608/http://www.icparc.ic.ac.uk/~wh/golf/solutions.html).
- Ed Pegg Jr: [Social Golfer Problem](https://web.archive.org/web/20130516045754/http://www.maa.org/editorial/mathgames/mathgames_08_14_07.html).
- <https://demonstrations.wolfram.com/SocialGolferProblem/>.
- Ke Liu, Sven Löffler and Petra Hofstedt: [Solving the Social Golfers Problems by Constraint Programming in Sequential and Parallel](https://pdfs.semanticscholar.org/30ff/5ca06d1714e7837cfb0889b77024a8e64f4f.pdf).

[^1]: <https://csplib.github.io/csplib-builds/ghmeta/Problems/prob010/results/>
[^2]: <https://www.metalevel.at/sgpsat.pdf>, <https://www.metalevel.at/sgp/satgolf.pl>
