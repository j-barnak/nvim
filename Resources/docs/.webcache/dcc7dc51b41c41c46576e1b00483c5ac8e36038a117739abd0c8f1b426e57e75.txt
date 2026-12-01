# 4.6.7. Cubes

You can ask Z3 to suggest a case split or a sequence of case splits through the cubing method. It can be used for partitioning the search space into sub-problems that can be solved in parallel, or alternatively simplify the problem for CDCL engines.

``` python
s = SolverFor("QF_FD")
s.add($F$)
s.set("sat.restart.max", 100)
def cube_and_conquer(s):
    for cube in s.cube():
       if len(cube) == 0:
          return unknown
       if is_true(cube[0]):
          return sat     
       is_sat = s.check(cube):
       if is_sat == unknown:
          s1 = s.translate(s.ctx)
          s1.add(cube)
          is_sat = cube_and_conquer(s1)
       if is_sat != unsat:
          return is_sat
    return unsat
```

**Figure 4.** Basic cube and conquer

When the underlying solver is based on the SAT Core, see Section [6.2](https://theory.stanford.edu/~nikolaj/programmingz3.html#sec-sat-core), it uses a lookahead solver to select cubes [[31](#heulekwb11)]. By default, the cuber produces two branches, corresponding to a case split on a single literal. The SAT Core based cuber can be configured to produce cubes that represent several branches. An empty cube indicates a failure, such as the solver does not support cubing (only the SMT and SAT cores support cubing, and generic solvers based on tactics do not), or a timeout or resource bound was encountered during cubing. A cube comprising of the Boolean constant `true` indicates that the state of the solver is satisfiable. Finally, it is possible for the `s.cube()` method to return an empty set of cubes. This happens when the state of `s` is unsatisfiable. Each branch is represented as a conjunction of literals. The cut-off for branches is configured using

- `sat.lookahead.cube.cutoff`

We summarize some of the configuration parameters that depend on the value of `cutoff` in Table [3](#tab-lookahead).

| `sat.lookahead` |  | used when `cube.cutoff` is | Description |
|----|----|----|----|
| `cube.depth` | 1 | `depth` | A fixed maximal size |
|  |  |  | of cubes is returned |
| `cube.freevars` | 0.8 | `freevars` | the depth of cubes is governed |
|  |  |  | by the ratio of non-unit literals |
|  |  |  | in a branch compared to |
|  |  |  | non-unit variables in the root |
| `cube.fraction` | 0.4 | `adaptive_freevars` | adaptive fraction to create |
|  |  | `adaptive_psat` | lookahead cubes |
| `cube.psat.` | 2 | `psat` | Base of exponent used |
| `clause_base` |  |  | for clause weight |

**Table 3.** Lookahead parameters

Heuristics used to control which literal is selected in cubes can be configured using the parameter:

- `sat.lookahead.reward`

**References**

[31] Marijn Heule, Oliver Kullmann, Siert Wieringa, and Armin Biere. Cube and conquer: Guiding CDCL SAT solvers by lookaheads.
