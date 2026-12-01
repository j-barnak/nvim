Example control-flow graph with entry node 1

|  |  |  |  |  |  |  |  |
|----|----|----|----|----|----|----|----|
| 1 | dom | 1 | 2 | 3 | 4 | 5 | 6 |
| 2 | dom |  | 2 | 3 | 4 | 5 | 6 |
| 3 | dom |  |  | 3 |  |  |  |
| 4 | dom |  |  |  | 4 |  |  |
| 5 | dom |  |  |  |  | 5 |  |
| 6 | dom |  |  |  |  |  | 6 |
| Corresponding domination relation: Grey nodes are not strictly dominated Red nodes are immediately dominated |  |  |  |  |  |  |  |

Corresponding *dominator tree* of the control flow graph

In [computer science](https://en.wikipedia.org/wiki/Computer_science), a [node](https://en.wikipedia.org/wiki/Basic_block) d of a [control-flow graph](https://en.wikipedia.org/wiki/Control-flow_graph) **dominates** a node n if every path from the *entry node* to n must go through d. Notationally, this is written as *d* dom *n* (or sometimes *d* ≫ *n*). By definition, every node dominates itself.

There are a number of related concepts:

- A node d *strictly dominates* a node n if d dominates n and d does not equal n.
- The *immediate dominator* or **idom** of a node n is the unique node that strictly dominates n but does not strictly dominate any other node that strictly dominates n. Every node reachable from the entry node has an immediate dominator (except the entry node).[^1]
- The *dominance frontier* of a node d is the set of all nodes n_(i) such that d dominates an immediate predecessor of n_(i), but d does not strictly dominate n_(i). It is the set of nodes where d's dominance stops.
- A *dominator tree* is a [tree](https://en.wikipedia.org/wiki/Tree_(graph_theory)) where each node's children are those nodes it immediately dominates. The start node is the root of the tree.

## Algorithms

Let $n_{0}$ be the source node on the [Control-flow graph](https://en.wikipedia.org/wiki/Control-flow_graph). The dominators of a node $n$ are given by the maximal solution to the following data-flow equations:

$$
{Dom}(n) = \left\{ \begin{matrix}
\left\{ n \right\} & {\text{~if~}n = n_{0}} \\
{\left\{ n \right\} \cup \left( \bigcap_{p \in \text{preds}(n)}^{}{Dom}(p) \right)} & {\text{~if~}n \neq n_{0}}
\end{matrix} \right.
$$

The dominator of the start node is the start node itself. The set of dominators for any other node $n$ is the intersection of the set of dominators for all predecessors $p$ of $n$. The node $n$ is also in the set of dominators for $n$.

An algorithm for the direct solution is:

```
 // dominator of the start node is the start itself
 Dom(n0) = {n0}
 // for all other nodes, set all nodes as the dominators
 for each n in N - {n0}
     Dom(n) = N;
 // iteratively eliminate nodes that are not dominators
 while changes in any Dom(n)
     for each n in N - {n0}:
         Dom(n) = {n} union with intersection over Dom(p) for all p in pred(n)
```

The direct solution is [quadratic](https://en.wikipedia.org/wiki/Quadratic_growth) in the number of nodes, or O(*n*²). [Lengauer](https://en.wikipedia.org/wiki/Thomas_Lengauer) and [Tarjan](https://en.wikipedia.org/wiki/Robert_Endre_Tarjan) developed an algorithm which is almost linear,[^1] and in practice, except for a few artificial graphs, the algorithm and a simplified version of it are as fast or faster than any other known algorithm for graphs of all sizes and its advantage increases with graph size.[^9]

[Keith D. Cooper](https://en.wikipedia.org/wiki/Keith_D._Cooper), Timothy J. Harvey, and [Ken Kennedy](https://en.wikipedia.org/wiki/Ken_Kennedy_(computer_scientist)) of [Rice University](https://en.wikipedia.org/wiki/Rice_University) describe an algorithm that essentially solves the above data flow equations but uses well engineered data structures to improve performance.[^10]

## References

[^1]: [Lengauer, Thomas](https://en.wikipedia.org/wiki/Thomas_Lengauer); [Tarjan, Robert Endre](https://en.wikipedia.org/wiki/Robert_Tarjan) (July 1979). "A fast algorithm for finding dominators in a flowgraph". *ACM Transactions on Programming Languages and Systems*. **1** (1): 121–141. [doi](https://en.wikipedia.org/wiki/Doi_(identifier)):[10.1145/357062.357071](https://doi.org/10.1145%2F357062.357071). [S2CID](https://en.wikipedia.org/wiki/S2CID_(identifier)) [976012](https://api.semanticscholar.org/CorpusID:976012).

[^2]: [Prosser, Reese T.](https://en.wikipedia.org/wiki/Reese_Prosser) (1959). ["Applications of Boolean matrices to the analysis of flow diagrams"](http://portal.acm.org/ft_gateway.cfm?id=1460314&type=pdf&coll=GUIDE&dl=GUIDE&CFID=79528182&CFTOKEN=33765747). *Papers presented at the December 1-3, 1959, eastern joint IRE-AIEE-ACM computer conference on - IRE-AIEE-ACM '59 (Eastern)*. pp. 133–138. [doi](https://en.wikipedia.org/wiki/Doi_(identifier)):[10.1145/1460299.1460314](https://doi.org/10.1145%2F1460299.1460314). [S2CID](https://en.wikipedia.org/wiki/S2CID_(identifier)) [15546681](https://api.semanticscholar.org/CorpusID:15546681).

[^3]: Lowry, Edward S.; Medlock, Cleburne W. (January 1969). ["Object code optimization"](https://doi.org/10.1145%2F362835.362838). *Communications of the ACM*. **12** (1): 13–22. [doi](https://en.wikipedia.org/wiki/Doi_(identifier)):[10.1145/362835.362838](https://doi.org/10.1145%2F362835.362838). [S2CID](https://en.wikipedia.org/wiki/S2CID_(identifier)) [16768560](https://api.semanticscholar.org/CorpusID:16768560).

[^4]: Cytron, Ron; Ferrante, Jeanne; Rosen, Barry K.; Wegman, Mark N.; Zadeck, F. Kenneth (1989). ["An efficient method of computing static single assignment form"](http://portal.acm.org/citation.cfm?doid=75277.75280). *Proceedings of the 16th ACM SIGPLAN-SIGACT symposium on Principles of programming languages - POPL '89*. pp. 25–35. [doi](https://en.wikipedia.org/wiki/Doi_(identifier)):[10.1145/75277.75280](https://doi.org/10.1145%2F75277.75280). [ISBN](https://en.wikipedia.org/wiki/ISBN_(identifier)) [0-89791-294-2](https://en.wikipedia.org/wiki/Special:BookSources/0-89791-294-2). [S2CID](https://en.wikipedia.org/wiki/S2CID_(identifier)) [8301431](https://api.semanticscholar.org/CorpusID:8301431).

[^5]: Tamrawi, Ahmed; Kothari, Suresh (2018-10-01). ["Projected control graph for computing relevant program behaviors"](https://www.sciencedirect.com/science/article/pii/S0167642318301497). *Science of Computer Programming*. **163**: 93–114. [doi](https://en.wikipedia.org/wiki/Doi_(identifier)):[10.1016/j.scico.2018.04.003](https://doi.org/10.1016%2Fj.scico.2018.04.003). [ISSN](https://en.wikipedia.org/wiki/ISSN_(identifier)) [0167-6423](https://search.worldcat.org/issn/0167-6423).

[^6]: ["Dominator Tree"](https://help.eclipse.org/juno/index.jsp?topic=%2Forg.eclipse.mat.ui.help%2Fconcepts%2Fdominatortree.html). *eclipse.org*. SAP AG and IBM Corporation. 2012 [2008]. Retrieved 21 June 2013.

[^7]: Teslenko, Maxim; Dubrova, Elena (2005). "An Efficient Algorithm for Finding Double-Vertex Dominators in Circuit Graphs". [*Design, Automation and Test in Europe*](http://dl.acm.org/citation.cfm?id=1049138). pp. 406–411. [doi](https://en.wikipedia.org/wiki/Doi_(identifier)):[10.1109/DATE.2005.53](https://doi.org/10.1109%2FDATE.2005.53). [ISBN](https://en.wikipedia.org/wiki/ISBN_(identifier)) [978-0-7695-2288-3](https://en.wikipedia.org/wiki/Special:BookSources/978-0-7695-2288-3). [S2CID](https://en.wikipedia.org/wiki/S2CID_(identifier)) [10305833](https://api.semanticscholar.org/CorpusID:10305833).

[^8]: Dubrova, Elena (2005). ["Structural Testing Based on Minimum Kernels"](http://dl.acm.org/citation.cfm?id=1049294). *Design, Automation and Test in Europe*. pp. 1168–1173. [doi](https://en.wikipedia.org/wiki/Doi_(identifier)):[10.1109/DATE.2005.284](https://doi.org/10.1109%2FDATE.2005.284). [ISBN](https://en.wikipedia.org/wiki/ISBN_(identifier)) [978-0-7695-2288-3](https://en.wikipedia.org/wiki/Special:BookSources/978-0-7695-2288-3). [S2CID](https://en.wikipedia.org/wiki/S2CID_(identifier)) [11439732](https://api.semanticscholar.org/CorpusID:11439732).

[^9]: Georgiadis, Loukas; [Tarjan, Robert E.](https://en.wikipedia.org/wiki/Robert_Tarjan); Werneck, Renato F. (2006). ["Finding Dominators in Practice"](https://web.archive.org/web/20240415132509/https://www.cs.uoi.gr/~loukas/index.files/dominators_esa04.pdf) (PDF). Archived from [the original](https://www.cs.uoi.gr/~loukas/index.files/dominators_esa04.pdf) (PDF) on 15 Apr 2024.

[^10]: [Cooper, Keith D.](https://en.wikipedia.org/wiki/Keith_D._Cooper); Harvey, Timothy J; [Kennedy, Ken](https://en.wikipedia.org/wiki/Ken_Kennedy_(computer_scientist)) (2001). ["A Simple, Fast Dominance Algorithm"](http://www.hipersoft.rice.edu/grads/publications/dom14.pdf) (PDF).
