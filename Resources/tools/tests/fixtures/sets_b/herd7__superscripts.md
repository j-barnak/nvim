# Part III Simulating memory models with herd7

In fact, we want to compute the set of all possible `co` relations, *i.e.* all the unions of all the possible coherence orders for all locations *x*. To that end we use another `cat` primitive: `partition(`*S*`)`, which takes a set of events as argument and returns a set of set of events *T* = {*S*₁,…,*S*_(*n*)}, where each *S*_(*i*) is the set of all events in *S* that act on location *L*_(*i*), and, of course *S* is the union ∪_(*i*=1)ⁱ⁼ⁿ *S*_(*i*). Hence we shall compute the set of all `Wx` sets as `partition(W)`, where `W` is the pre-defined set of all writes (including initial writes).

**`-graph (cluster|free|columns)`**  
Select main mode for graphs. See Sec. [15.1](#mode%3Aexample). The default is `cluster`.

**`-dotmode (plain|fig)`**  
The setting `-dotmode fig` produces output that includes the proper escape sequence for translating `.dot` files to `.fig` files (*e.g.* with `dot -Tfig…`). Default is `plain`.

**`-dotcom (dot|neato|circo)`**  
Select the command that formats graphs displayed by the [`-gv`](#opt%3Agv) option. The default is `dot` for the `cluster` and `free` graph modes, and `neato` for the `columns` graph mode.

**`-showevents (all|mem|noregs)`**  
Control which events are pictured:

- `all` Picture all events.
- `mem` Picture memory events.
- `noregs` Picture all events except register events, *i.e.* memory, fences and branch events.

Default is `noregs`.

**`-showinitwrites <bool>`**  
Show initial write events (when existing, see option [-initwrites](#opt%3Ainitwrites)) in pictures. Default is `true`.

**`-mono <bool>`**  
The setting `-mono true` commands monochrome pictures. This option acts upon default color selection. Thus, it has no effect on colors given explicitly with the [`-edgeattr`](#opt%3Aedgeattr) option.

**`-scale <float>`**  
Global scale factor for graphs in `columns` mode. Default is `1.0`.

**`-xscale <float>`**  
Global scale factor for graphs in `columns` mode, x direction. Default is `1.0`.

**`-yscale <float>`**  
Global scale factor for graphs in `columns` mode, y direction. Default is `1.0`.

**`-showthread <bool>`**  
Show thread numbers in figures. In `cluster` mode where the events of a thread are clustered, thread cluster have a label. In `free` mode po edges are suffixed by a thread number. In `columns` mode, columhs have a header node that shows the thread number. Default is `true`.

**`-texmacros <bool>`**  
Use latex commands in some text of pictures. If activated (`-showthread true`), thread numbers are shown as `\myth{`*n*`}`. Assembler instructions are locations in nodes are argument to an `\asm` command. It user responsability to define those commands in their LaTeX documents that include the pictures. Possible definitions are `\newcommand{\myth}[1]{Thread~#1}` and `\newcommand{\asm}[1]{\texttt{#1}}`. Default is `false`.
