# Gray code

## 7.1 Balanced Gray code and Z3 SMT solver

Suppose, you are making a rotary encoder. This is a device that can signal its angle in some form, like:

![Figure 7.1: Rotary encoder](media/sat-smt-by-example-p206-362-206.jpg)

*Figure 7.1: Rotary encoder*

( The image has been taken from Wikipedia: <https://en.wikipedia.org/wiki/Gray_code> ) Click on [bigger image](https://smt.st/current_tree/gray_code/SMT/Gray_code_rotary_encoder_13-track_opened.jpg).

This is a rotary (shaft) encoder: <https://en.wikipedia.org/wiki/Rotary_encoder>.

![Figure 7.2: Cropped and photoshopped version](media/sat-smt-by-example-p207-192-120.png)

*Figure 7.2: Cropped and photoshopped version*

( Source: <http://homepages.dordt.edu/~ddeboer//S10/304/c_at_d/304S10_RC_TRK.HTM> ) Click on [bigger one](https://smt.st/current_tree/gray_code/SMT/Rotary_Encoder_track_detail.jpg).

There are pins and tracks on rotating wheel. How would you do this? Easiest way is to use binary code. But it has a problem: when a wheel is rotating, in a moment of transition from one state to another, several bits may be changed, hence, undesirable state may be present for a short period of time. This is bad. To deal with it, Gray code was invented: only 1 bit is changed during rotation. Like:

```
Decimal Binary  Gray
0       0000    0000
1       0001    0001
2       0010    0011
3       0011    0010
4       0100    0110
5       0101    0111
6       0110    0101
7       0111    0100
8       1000    1100
9       1001    1101
10      1010    1111
11      1011    1110
12      1100    1010
13      1101    1011
14      1110    1001
15      1111    1000
```

Now the second problem. Look at the picture again. It has a lot of bit changes on the outer circles. And this is electromechanical device. Surely, you may want to make tracks as long as possible, to reduce wearing of both tracks and pins. This is a first problem. The second: wearing should be even across all tracks (this is balanced Gray code).

This is also called: ”They are listed in Gray code or minimum change order, where each subset differs in exactly one element from its neighbors.” ( Sriram V. Pemmaraju and Steven Skiena – Computational Discrete Mathematics: Combinatorics and Graph Theory in Mathematica )

How we can find a table for all states using Z3: <https://smt.st/current_tree/gray_code/SMT/gray.py>

For 4 bits, 4 changes is enough:

```
code table:
0 1 0 1
0 0 0 1
0 0 1 1
0 0 1 0
1 0 1 0
1 0 1 1
1 1 1 1
1 1 0 1
1 0 0 1
1 0 0 0
0 0 0 0
0 1 0 0
1 1 0 0
1 1 1 0
0 1 1 0
0 1 1 1
ch table:
0 1 0 0
0 0 1 0
0 0 0 1
1 0 0 0
0 0 0 1
0 1 0 0
0 0 1 0
0 1 0 0
0 0 0 1
1 0 0 0
0 1 0 0
1 0 0 0
0 0 1 0
1 0 0 0
0 0 0 1
0 0 1 0
stat (bit number: count of changes):  {0: 4, 1: 4, 2: 4,
```

 `3: 4}`

8 changes for 5 bits: <https://smt.st/current_tree/gray_code/SMT/5.txt>. 12 for 6 bits (or maybe even less): <https://smt.st/current_tree/gray_code/SMT/6.txt>.

### 7.1.1 Duke Nukem 3D from 1990s

![Figure 7.3: Duke Nukem 3D](media/sat-smt-by-example-p209-380-120.jpg)

*Figure 7.3: Duke Nukem 3D*

Another application of Gray code:

```
with.inspiring@flair.and.erudition (Mike Naylor) wrote:
>In Duke Nukem, you often come upon panels that have four buttons in a row,
>all in their "off" position. Each time you "push" a button, it toggles from
>one state to the other. The object is to find the unique combination that
>unlocks something in the game.

>My question is: What is the most efficient order in which to push the
>buttons so that every combination is tested with no wasted effort?

A Gray Code. :-)

(Oh, you wanted to know what one would be?  How about:
0000
0001
0011
0010
0110
0111
0101
0100
1100
1101
1111
1110
1010
1000
1001
1011

Or, if you prefer, with buttons A,B,C,D: D,C,D,B,D,C,D,A,D,C,D,B,C,D,C
It isn't the "canonical" Gray code (or if it is, it is by Divine
Providence), but it works.

Douglas Limmer -- lim...@math.orst.edu
"No wonder these mathematical wizards were nuts - went off the beam -
he'd be pure squirrel-food if he had half that stuff in _his_ skull!"
E. E. "Doc" Smith, _Second Stage Lensmen_
```

( <https://groups.google.com/forum/#!topic/rec.puzzles/Dh2H-pGJcbI> )

Obviously, using our solution, you can minimize all movements in this ancient videogame, for 4 switches, that would be 4*4=16 switches. With our solution (balanced Gray code), wearing would be even across all 4 switches.

### 7.1.2 Towers of Hanoi

”The standard n-bit Gray code gives a solution to the Towers of Hanoi problem with n levels. The position of the bit that changes tells us which level of the tower we must move.” ( <http://www.maths.liv.ac.uk/~mathsclub/talks/20160130/talk1/joel_summary.pdf> ).

## 7.2 Gray code in MaxSAT

This is remake of gray code generator for Z3 (7.1).

Here is also ch[] table, but we add soft clauses for it here. The goal is to make as many False’s in ch[] table, as possible.

<https://smt.st/current_tree/gray_code/MaxSAT/gray_MaxSAT.py> So it does, for 5-bit Gray code:

```
code table:
 ****
*****
* ***
  ***
  **
 ***
 **
 *
**
**  *
*** *
***
****
* **
*  *
*
*    *
* * *
* *
  *
  * *
     *

   *
   **
*  **
** **
** *
 * *
 * **
 *  *
 ** *
stat (bit number: number of changes):
{0: 6, 1: 4, 2: 6, 3: 6, 4: 10}
```

... for 6-bit Gray code:

```
code table:
*    **
*    *
*  **
*  *
   *
  **
  ** *
* ** *
* **
* *
***
****
** *
 * *
 ***
 ****
  ***
* ***
* * *
*** *
*****
******
 *****
 ** **
*** **
* * **
* *  *
***  *
**** *
 *** *
 **  *
  *  *
  * **
  * *
 ** *
 **
  *

      *
   * *
 * * *
 *    *
 *
 *  *
     *
   **
 * **
 * ***
   ***
  ****
* ****
*  ***
** ***
** **
**  *
**
*
*     *
*  * *
** * *
**    *
**  **
 *  **
     **
stat (bit number: number of changes):
{5: 10, 3: 14, 4: 8, 0: 10, 2: 6, 1: 16}
```

## 7.3 Further reading

- Martin Gardner – Knotted Doughnuts and Other Mathematical Entertainments, page 22.
- Donald Knuth – TAOCP, pre-fascile 2a[^1].
- Jörg Arndt – Matters Computational[^2], 1.16, Gray code and parity.

[^1]: <https://yurichev.com/mirrors/Donald%20Knuth/TAOCP%202a%207.2.1.1/fasc2a.pdf>
[^2]: <https://www.jjj.de/fxt/fxtbook.pdf>
