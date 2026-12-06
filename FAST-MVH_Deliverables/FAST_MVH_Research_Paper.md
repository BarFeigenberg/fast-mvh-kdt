<div>

# FAST-MVH: Accelerating Multi-Valued Heuristic Search via Goal-Frontier Spatial Indexing and Dominance Verification

<div class="columns">

### Abstract

In multi-objective shortest-path search, *Multi-Valued Heuristics* (MVHs) provide tighter lower bounds than a single heuristic vector by associating each state $s$ with a Pareto front of heuristic estimates $H(s)$. However, combining MVHs with *Dimensionality Reduction* (DR) in $L\text{-NAMOA}^*_{dr}\text{-mvh}$ introduces two computational bottlenecks that undermine scalability. First, selecting an undominated heuristic vector (`ChooseH`) requires testing multiple candidate bounds $g + h^i$ against the goal frontier $T$ on every node generation and lazy re-evaluation, shifting up to 75% of all dominance comparisons onto the goal frontier. Second, because paths reaching state $s$ bind to different heuristic vectors from $H(s)$, priority-queue extraction order violates $g_1$-monotonicity, forcing a fallback check against the expansion history $G_{\mathrm{cl}}(s)$. Building on recent advances that introduced k-d tree dominance indexing for single-valued search (Shperberg et al. 2025), we investigate geometric indexing under Multi-Valued Heuristics. We demonstrate that the primary bottleneck in MVH search lies at the goal frontier, and introduce **FAST-MVH**, an exact algorithm featuring a dynamic $(M-1)$-dimensional **Goal Frontier K-d Tree** over $T$ that acts as the single largest performance driver. To overcome the monotonicity breakdown, FAST-MVH introduces **Local Full-Witness Verification**, which traverses the local frontier $F(s)$ to seek any full dominator ($p_1 \le g_1$), resolving **96.7%** of all DR breakdowns directly inside $F(s)$ without touching $G_{\mathrm{cl}}(s)$. Combined with **Local-First Operation Reordering** and **Goal-Witness Caching**, FAST-MVH achieves a **21.65× geometric mean speedup** (up to **950.09×**) across 28 canonical high-dimensional benchmark instances ($M=4\dots8$), reduces dominance checks by up to two orders of magnitude, and solves 13 large-scale 8-DOF robotic manipulation queries ($|\Pi^*| \le 422,013$) while cutting node generations by **5.05×** over single-valued search with identical Pareto-optimal solution sets. Finally, our frontier k-d trees generalize directly to single-valued search, accelerating $\text{NAMOA}^*_{dr}$ by up to **60.34×**.

## 1 Introduction

Multi-objective shortest-path (MOSP) problems model decision scenarios where paths are evaluated across multiple conflicting cost metrics, such as transit time, monetary expense, risk, and energy consumption (Loui 1983; Stewart and White 1991; Salzman et al. 2023). Because no single path typically minimizes all objectives simultaneously, the search objective is to compute the complete Pareto-optimal frontier $\Pi^*$ of mutually non-dominated start-to-goal paths. As the number of objectives $M$ increases, the number of non-dominated paths at each state explodes combinatorially, making vector dominance checking the principal computational bottleneck of multi-objective heuristic search (Mandow and Pérez de la Cruz 2010; Skyler et al. 2024, 2026).

To prune sub-optimal paths early, heuristic search algorithms rely on admissible lower bounds. Classical algorithms associate each state $s$ with a single heuristic vector $h_{\min}(s)$, formed by taking the component-wise minimum cost to the goal along each objective independently. However, when objectives conflict sharply, a single vector yields weak lower bounds that fail to capture the trade-off geometry of the Pareto front. *Multi-Valued Heuristics* (MVHs) overcome this weakness by storing a finite set of heuristic vectors $H(s) = \langle h^1, \dots, h^{k(s)} \rangle$ at each state $s$, guaranteeing that every optimal path from $s$ to the goal is underestimated by at least one vector in $H(s)$ (Zhang et al. 2023; Skyler et al. 2024; Wolff, Felner, and Salzman 2026).

In single-valued search, *Dimensionality Reduction* (DR) offers substantial acceleration: when search nodes are extracted from $\text{OPEN}$ in non-decreasing order of their primary cost component $f_1 = g_1 + h_1$, paths expanded at any state $s$ arrive in non-decreasing order of $g_1$. This $g_1$-monotonicity invariant allows the search to project out coordinate 1 from dominance comparisons, reducing $M$-dimensional dominance checks to $(M-1)$ dimensions at zero cost (Pulido, Mandow, and Pérez-de-la-Cruz 2015; Hernandez Ulloa et al. 2020).

Recently, Wolff, Felner, and Salzman (2026) unified MVHs with DR in the algorithm $L\text{-NAMOA}^*_{dr}\text{-mvh}$. To avoid branching the search space by inserting $|H(s)|$ duplicate copies of every path into $\text{OPEN}$, each node $n$ binds to a single active heuristic vector $h^{i(n)} \in H(s(n))$ selected via a routine `ChooseH`. This routine scans $H(s)$ sequentially for the first heuristic estimate $g + h^i$ that is not dominated by the global goal frontier $T$. When a node popped from $\text{OPEN}$ has become goal-dominated since its generation, it lazily advances to the next unrefuted vector in $H(s)$ and is re-inserted into $\text{OPEN}$.

However, combining MVHs with DR creates two fundamental bottlenecks that severely restrict the scalability of $L\text{-NAMOA}^*_{dr}\text{-mvh}$:

1. **The Goal-Frontier Selection Bottleneck:** In single-valued search, a node checks the goal frontier $T$ at most once upon generation and once upon extraction. In MVH search, `ChooseH` repeatedly evaluates candidates $h^i \in H(s)$ against $T$ until it finds an undominated estimate or exhausts $H(s)$. On high-dimensional benchmarks ($M = 4\dots8$), up to **75% of all scalar dominance comparisons** occur inside `ChooseH` against the global goal frontier $T$.
2. **The Breakdown of Dimensionality Reduction:** Because two paths reaching state $s$ may bind to different heuristic vectors $h^i, h^j \in H(s)$, ordering $\text{OPEN}$ by $f_1 = g_1 + h^i_1$ no longer guarantees that expanded paths at $s$ arrive in non-decreasing order of $g_1$. When an arriving path $g$ is dominated in projected $(M-1)$ coordinates by a path $p \in F(s)$ that has a worse first coordinate ($p_1 > g_1$), projected dominance is inconclusive. To maintain soundness, $L\text{-NAMOA}^*_{dr}\text{-mvh}$ falls back to an unindexed linear scan over the entire full-dimensional closed expansion history $G_{\mathrm{cl}}(s)$.

**Extending Geometric Indexing to Multi-Valued Heuristic Search.** Shperberg et al. (2025) recently demonstrated that organizing each state's local frontier $F(s)$ as a k-d tree (Bentley 1975) accelerates dominance checking in single-valued search (`EMOA*`), identifying multi-valued heuristics as an important open challenge. In this paper, we bridge this gap by extending spatial indexing to MVH search under DR. We show that the transition from single-valued to multi-valued heuristics fundamentally alters the search dynamics:

- The dominant bottleneck is no longer the local frontier $F(s)$, but the **Goal Frontier $T$ inside `ChooseH`**, which requires dedicated $(M-1)$-dimensional spatial indexing.
- Overcoming the monotonicity breakdown does not require scanning the full expansion history $G_{\mathrm{cl}}(s)$; instead, our **Local Full-Witness Verification** resolves 96.7% of all DR breakdowns directly inside $F(s)$.
- Reordering operations to check local dominance before goal dominance, combined with caching refuting goal witnesses, eliminates 80–90% of redundant goal queries.

Across 90 evaluated benchmark instances ($M=3\dots8$), **FAST-MVH** reduces cumulative runtime on our 28-instance canonical high-dimensional suite from 41.6 hours to 11.8 minutes (**21.65× geometric mean speedup**, up to **950.09×** peak) and solves massive 8-objective robotics queries ($|\Pi^*| \le 422,013$) while generating identical Pareto-optimal solution sets.

## 2 Background and the Monotonicity Breakdown

Let $G=(S,E,c)$ be a finite directed graph with non-negative cost vectors $c(e)\in\mathbb{R}_{\geq0}^{M}$. For vectors $x, y \in \mathbb{R}^M$, $x$ weakly dominates $y$ ($(x \preceq y)$) if $x_m \le y_m$ for all $m \in \{1,\dots,M\}$, and strictly dominates $y$ ($(x \prec y)$) if $x \preceq y$ and $x \neq y$. The projection onto the last $M-1$ coordinates is denoted $\operatorname{Tr}(x)=(x_2,\ldots,x_M)$, and $\le_{\mathrm{lex}}$ denotes lexicographic order.

**Multi-Valued Heuristics.** An admissible MVH assigns to each state $s$ a finite set $H(s)$ such that for every path $\pi$ from $s$ to $s_{\mathrm{goal}}$, some $h\in H(s)$ satisfies $h\preceq c(\pi)$. Following Wolff, Felner, and Salzman (2026), $H(s)$ is lexicographically sorted: $H(s)=\langle h^1,\ldots,h^{k(s)}\rangle$ with $h^1\leq_{\mathrm{lex}}\cdots\leq_{\mathrm{lex}}h^{k(s)}$. Each search node $n = (s, g, i)$ stores its state $s(n)$, accumulated cost $g(n)$, and active heuristic index $i(n) \in \{1, \dots, k(s)\}$, prioritized in $\text{OPEN}$ by $f(n) = g(n) + h^{i(n)}(s(n))$.

**Why DR Holds in Single-Valued Search.** With a single consistent heuristic $h(s)$, every path reaching state $s$ adds the exact same lower-bound vector $h(s)$. Because $\text{OPEN}$ extracts nodes in non-decreasing order of $f_1 = g_1 + h_1(s)$, paths expanded at state $s$ arrive in non-decreasing order of $g_1$: $g_1(n_{\mathrm{early}}) \le g_1(n_{\mathrm{late}})$. Consequently, if a previously expanded path $p \in F(s)$ satisfies $\operatorname{Tr}(p) \preceq \operatorname{Tr}(g)$, the relation $p_1 \le g_1$ holds automatically, guaranteeing that $p \preceq g$ in all $M$ coordinates.

**Search Data Structures.** Following Wolff, Felner, and Salzman (2026), each state $s$ keeps two sets of expanded path costs: the full $M$-dimensional closed list $G_{\mathrm{cl}}(s)$ of every path expanded at $s$, and the *projected frontier* $F(s)$ of truncated costs $\operatorname{Tr}(g)$, from which an entry is removed as soon as a later expanded path weakly dominates it in projection. The goal frontier $T$ stores the truncated costs of the solutions found so far. A newly generated path is discarded if it is dominated at its state (*local check*, against $F(s)$ and, if necessary, $G_{\mathrm{cl}}(s)$) or if its estimate $g+h^{i}$ is dominated by $T$ (*goal check*).

**The Monotonicity Breakdown under MVHs.** Under an MVH, different paths reaching the same state $s$ may bind to different vectors of $H(s)$. If a path with a small $g_1$ is bound to a vector with a large first component, its priority $f_1$ is inflated and it may be extracted *after* a path with a larger $g_1$.

Figure 1 illustrates this with $M=2$, where $\operatorname{Tr}(g)=g_2$ is a scalar. State $s$ has $H(s)=\langle h^1=(2,8), h^2=(6,2)\rangle$. Path A reaches $s$ via parent $u_1$ with $g(A)=(10,3)$; paths B and C reach $s$ via parent $u_2$ with $g(B)=(8,6)$ and $g(C)=(9,6)$, after an early goal solution $t=(10,12)$ is already in $T$.

- *Why B and C use a different heuristic than A:* `ChooseH` binds each path to the first $h^i$ whose estimate $g+h^i$ is not dominated by $T$. Because A arrives via $u_1$ with $g_2=3$, its first estimate $g(A)+h^1=(12,11)$ is undominated by $t=(10,12)$ ($11 < 12$), so A keeps $h^1$ with $f_1(A)=12$. Because B and C arrive via $u_2$ with $g_2=6$, their $h^1$ estimates $g(B)+h^1=(10,14)$ and $g(C)+h^1=(11,14)$ are dominated by $t=(10,12)$. `ChooseH` therefore rejects $h^1$ and binds B and C to $h^2=(6,2)$, yielding $f_1(B)=14$ and $f_1(C)=15$.
- *Why $g_1$-monotonicity and naive DR break:* $\text{OPEN}$ extracts A ($f_1=12$) before B ($f_1=14$) and C ($f_1=15$), even though $g_1(B)=8 < 10=g_1(A)$. When A is expanded, $F(s)=G_{\mathrm{cl}}(s)=\{(10,3)\}$. When B subsequently arrives at $s$, $\operatorname{Tr}(g(A))=3 \le 6=\operatorname{Tr}(g(B))$, so naive DR would falsely prune B despite $10 > 8$. $L\text{-NAMOA}^*_{dr}\text{-mvh}$ detects $p_1 > g_1$ and falls back to scanning $G_{\mathrm{cl}}(s)$ in full $M$ dimensions, confirming B is undominated and updating $F(s)=\{(10,3),(8,6)\}$.

<div class="wide" style="column-span: all; width: 100%; margin: 6px 0 8px 0; text-align: center;">
  <img src="scratchpad/figure1_dr_breakdown.svg" style="max-width: 100%; height: auto;" alt="Figure 1">
  <p style="font-size: 8pt; text-align: justify; margin-top: 3px;"><strong>Figure 1:</strong> Breakdown of $g_1$-monotonicity under an MVH ($M=2$). <strong>(a)</strong> Early goal solution $t=(10,12) \in T$ refutes $h^1=(2,8)$ for paths B and C ($g_2=6$) while leaving $h^1$ valid for A ($g_2=3$), inflating $f_1(B)=14 > 12=f_1(A)$ so B arrives at $s$ after A despite $g_1(B)=8 < 10=g_1(A)$. <strong>(b)</strong> At state $s$, B and C fall inside A's naive-DR region ($g_2 \ge 3$) but outside A's true dominance cone ($g_1 \ge 10$); B acts as a local full witness for C ($B \preceq C$).</p>
</div>

## 3 The FAST-MVH Search Framework

To resolve both bottlenecks while preserving exact solution soundness, FAST-MVH couples a top-level search loop (Algorithm 1) with accelerated dominance verification (Algorithm 2) and witness-cached heuristic selection (Algorithm 3). FAST-MVH retains the canonical data structures $F(s)$, $G_{\mathrm{cl}}(s)$, and $T$ from $L\text{-NAMOA}^*_{dr}\text{-mvh}$, but redesigns their spatial indexing and operation coordination.

### 3.1 Main Search Architecture (Algorithm 1)

<div class="algorithm">

**Algorithm 1: FAST-MVH Main Search Loop**

**Input:** Graph $G$, start state $s_{\mathrm{start}}$, goal state $s_{\mathrm{goal}}$, and lexicographically ordered admissible MVH $H$.  
**Output:** Pareto-optimal solution set $\mathrm{Sols}$.

| | |
|--:|:--|
| 1 | $\mathrm{Sols}\leftarrow\emptyset;\quad T\leftarrow\emptyset$ |
| 2 | **for each** state $s$ in $G$ **do** $F(s)\leftarrow\emptyset;\quad G_{\mathrm{cl}}(s)\leftarrow\emptyset$ |
| 3 | $n\leftarrow(s_{\mathrm{start}},\mathbf{0},1);\quad \mathrm{parent}(n)\leftarrow\perp;\quad \mathrm{OPEN}\leftarrow\{n\}$ |
| 4 | **while** $\mathrm{OPEN} \neq \emptyset$ **do** |
| 5 | &emsp; $n\leftarrow\mathrm{OPEN.PopMin}()$ |
| 6 | &emsp; **if** $s(n)\neq s_{\mathrm{goal}}$ **and** $\mathrm{LocalDom}(s(n),g(n))$ **then continue** &emsp;▷ Local-First Pruning |
| 7 | &emsp; $(dominated, t^*) \leftarrow \mathrm{GoalDomWitness}(g(n)+h^{i(n)}(s(n)))$ |
| 8 | &emsp; **if** $dominated$ **then** |
| 9 | &emsp;&emsp; $i\leftarrow\mathrm{ChooseH}(s(n),g(n),i(n)+1,\mathrm{true},t^*)$ &ensp;▷ Seed witness $t^*$ |
| 10 | &emsp;&emsp; **if** $i \neq \perp$ **then** $i(n)\leftarrow i$; insert $n$ in $\mathrm{OPEN}$ |
| 11 | &emsp;&emsp; **continue** |
| 12 | &emsp; $\mathrm{Update}(s(n),g(n))$ &emsp;▷ Updates $T$ if $s(n)=s_{\mathrm{goal}}$, else $F(s(n)), G_{\mathrm{cl}}(s(n))$ |
| 13 | &emsp; **if** $s(n)=s_{\mathrm{goal}}$ **then** add $n$ to $\mathrm{Sols}$; **continue** |
| 14 | &emsp; **for each** $s'\in\mathrm{Succ}(s(n))$ **do** |
| 15 | &emsp;&emsp; $g'\leftarrow g(n)+c(s(n),s')$ |
| 16 | &emsp;&emsp; **if** $s'\neq s_{\mathrm{goal}}$ **and** $\mathrm{LocalDom}(s',g')$ **then continue** &ensp;▷ Local-First Pruning |
| 17 | &emsp;&emsp; $i'\leftarrow\mathrm{ChooseH}(s',g',1,\mathrm{false},\perp)$ |
| 18 | &emsp;&emsp; **if** $i'\neq\perp$ **then** insert $(s',g',i')$ with parent $n$ in $\mathrm{OPEN}$ |
| 19 | **return** $\mathrm{Sols}$ |

</div>

Algorithm 1 coordinates the best-first search cycle:
- **Search Node Representation & Initialization (lines 1–3):** Each search node $n = (s, g, i)$ stores its state $s(n)$, accumulated cost vector $g(n)$, and active heuristic index $i(n) \in \{1,\dots,k(s)\}$. Line 3 initializes $\mathrm{OPEN}$ with root node $n=(s_{\mathrm{start}}, \mathbf{0}, 1)$ starting at the lexicographically first heuristic $h^1 \in H(s_{\mathrm{start}})$ with zero accumulated cost $\mathbf{0} \in \mathbb{R}^M$ and null parent $\perp$.
- **Extraction & Local-First Pruning (lines 4–6):** Nodes are extracted in increasing order of primary priority $f_1 = g_1 + h^i_1$. Before invoking expensive goal queries, line 6 applies **Local-First Pruning** against $F(s)$, immediately discarding nodes that became locally dominated while queued in $\mathrm{OPEN}$.
- **Goal Dominance & Witness Capture (lines 7–11):** If local pruning passes, $\mathrm{GoalDomWitness}$ evaluates $g+h^i$ against the goal tree $T$. Crucially, it returns the specific refuting goal witness vector $t^* \in T$ that weakly dominates $g+h^i$. This witness $t^*$ is passed directly to $\mathrm{ChooseH}$ (line 9) to seed $O(M)$ cache-line refutations for subsequent candidate heuristics, eliminating redundant k-d tree traversals.
- **Frontier Updates & Successor Expansion (lines 12–19):** Surviving nodes update the relevant frontier via $\mathrm{Update}$ (line 12), archive solutions if $s=s_{\mathrm{goal}}$ (line 13), or generate successors filtered locally first (line 16) and pushed to $\mathrm{OPEN}$ with their first valid heuristic (lines 17–18).

### 3.2 Accelerated Dominance Checking & Frontier Management (Algorithm 2)

<div class="algorithm">

**Algorithm 2: Accelerated Dominance Checking & Frontier Management**

| | |
|--:|:--|
| 1 | **function** $\mathrm{GoalDomWitness}(f)$ |
| 2 | &emsp; **for each** $p \in T$ with $\operatorname{Tr}(p) \preceq \operatorname{Tr}(f)$ **do** &ensp;▷ Dynamic $(M-1)$-D Goal Tree |
| 3 | &emsp;&emsp; **return** $(\mathrm{true}, p)$ &emsp;&emsp;&emsp;&emsp;&emsp;&emsp;&emsp;&emsp;&emsp;&emsp;▷ Refuting witness $p \in T$ |
| 4 | &emsp; **return** $(\mathrm{false}, \perp)$ |
| 5 | **function** $\mathrm{LocalDom}(s,g)$ |
| 6 | &emsp; $has\_projected \leftarrow \mathrm{false}$ |
| 7 | &emsp; **for each** $p \in F(s)$ with $\operatorname{Tr}(p) \preceq \operatorname{Tr}(g)$ **do** &ensp;▷ Adaptive $(M-1)$-D Tree $F(s)$ |
| 8 | &emsp;&emsp; **if** $p_1 \le g_1$ **then return true** &emsp;&emsp;&emsp;&emsp;&emsp;▷ Local full witness; bypass $G_{\mathrm{cl}}(s)$ |
| 9 | &emsp;&emsp; $has\_projected \leftarrow \mathrm{true}$ &emsp;&emsp;&emsp;&emsp;&emsp;&emsp;&emsp;▷ Projected dominator with $p_1 > g_1$ |
| 10 | &emsp; **if not** $has\_projected$ **then return false** &ensp;▷ Undominated in projection |
| 11 | &emsp; **for each** $p \in G_{\mathrm{cl}}(s)$ **do** &emsp;&emsp;&emsp;&emsp;&emsp;&emsp;&emsp;&emsp;&emsp;▷ Fallback: full $M$-D history scan |
| 12 | &emsp;&emsp; **if** $p \preceq g$ **then return true** |
| 13 | &emsp; **return false** |
| 14 | **procedure** $\mathrm{Update}(s,g)$ |
| 15 | &emsp; **if** $s = s_{\mathrm{goal}}$ **then** &emsp;&emsp;&emsp;&emsp;&emsp;&emsp;&emsp;&emsp;&emsp;&emsp;&emsp;&ensp;▷ Update goal frontier $T$ |
| 16 | &emsp;&emsp; **for each** $p \in T$ with $\operatorname{Tr}(g) \preceq \operatorname{Tr}(p)$ **do** remove $p$ from $T$ |
| 17 | &emsp;&emsp; insert $g$ into $T$ |
| 18 | &emsp; **else** &emsp;&emsp;&emsp;&emsp;&emsp;&emsp;&emsp;&emsp;&emsp;&emsp;&emsp;&emsp;&emsp;&emsp;&emsp;&emsp;&emsp;▷ Update local state frontiers |
| 19 | &emsp;&emsp; **for each** $p \in F(s)$ with $\operatorname{Tr}(g) \preceq \operatorname{Tr}(p)$ **do** remove $p$ from $F(s)$ |
| 20 | &emsp;&emsp; insert $g$ into $F(s)$; append $g$ to $G_{\mathrm{cl}}(s)$ |

</div>

Algorithm 2 coordinates all dominance testing and frontier update operations:
- **Goal Dominance with Witness Capture (`GoalDomWitness`, lines 1–4):** Queries the dynamic Goal K-d Tree $T$ in $(M-1)$ dimensions. If any solution $p \in T$ satisfies $\operatorname{Tr}(p) \preceq \operatorname{Tr}(f)$, it immediately returns $(\mathrm{true}, p)$, providing the explicit witness $p$ used to accelerate subsequent candidate evaluations in $\mathrm{ChooseH}$.
- **Local Dominance with Full-Witness Verification (`LocalDom`, lines 5–13):** Rather than falling back to an unindexed scan of $G_{\mathrm{cl}}(s)$ whenever an arriving path encounters a projected dominator with $p_1 > g_1$, `LocalDom` inspects candidates in $F(s)$ to seek an explicit **Local Full Witness** ($p_1 \le g_1$, line 8). If found, $p \preceq g$ in all $M$ dimensions and `LocalDom` returns `true` immediately, **bypassing the fallback scan entirely**. Only if every projected dominator in $F(s)$ has $p_1 > g_1$ does line 11 fall back to checking $G_{\mathrm{cl}}(s)$ in full $M$ dimensions.
- **Frontier Management (`Update`, lines 14–20):** Updates $T$ upon goal arrivals or $F(s)$ and $G_{\mathrm{cl}}(s)$ upon regular expansions, removing weakly dominated points from the trees.
- **Walkthrough on Figure 1(b):** In Figure 1(b), after A $(10,3)$ and B $(8,6)$ are expanded, $F(s)=\{(10,3),(8,6)\}$. When path C $(9,6)$ arrives, $F(s)$ contains projected dominator A ($3 \le 6$, but $10 > 9$) and projected dominator B ($6 \le 6$ and $8 \le 9$). Whereas the reference algorithm compares $g_1$ only against the maximum first coordinate in $F(s)$ ($10 > 9$) and triggers an expensive scan of $G_{\mathrm{cl}}(s)$, FAST-MVH identifies B at line 8 as an explicit **local full witness** ($B \preceq C$), pruning C immediately without touching $G_{\mathrm{cl}}(s)$.

**Lemma 1 (Local Exactness).** *$\mathrm{LocalDom}(s,g)$ returns true if and only if some previously expanded path $a\in G_{\mathrm{cl}}(s)$ satisfies $a\preceq g$.*

*Proof.* Every expanded path $a \in G_{\mathrm{cl}}(s)$ either remains in $F(s)$ or was evicted by some path $b$ with $\operatorname{Tr}(b) \preceq \operatorname{Tr}(a)$; by transitivity, some $p \in F(s)$ satisfies $\operatorname{Tr}(p) \preceq \operatorname{Tr}(a)$. If line 7 finds no projected dominator in $F(s)$, no $a \in G_{\mathrm{cl}}(s)$ satisfies $\operatorname{Tr}(a) \preceq \operatorname{Tr}(g)$, so $g$ cannot be dominated by any path in $G_{\mathrm{cl}}(s)$ and line 10 returns `false`. If line 8 returns `true`, it identifies an explicit witness $p \in F(s) \subseteq G_{\mathrm{cl}}(s)$ with $p \preceq g$. Otherwise, line 11 checks $G_{\mathrm{cl}}(s)$ in all $M$ dimensions.

## 4 Local-First Ordering and Accelerated Heuristic Selection

### 4.1 Local-First Operation Reordering

In reference $L\text{-NAMOA}^*_{dr}\text{-mvh}$, both node extraction and successor generation evaluate goal dominance and `ChooseH` *before* checking local dominance at the state. Because 80–90% of generated paths on cyclic graphs are locally dominated—and many queued nodes become locally dominated before extraction—evaluating `ChooseH` first wastes expensive goal-frontier queries and re-inserts dead nodes into $\text{OPEN}$ with higher heuristic indices. FAST-MVH reverses this order, checking $\mathrm{LocalDom}$ *before* $\mathrm{GoalDomWitness}$ and $\mathrm{ChooseH}$ at both extraction (Algorithm 1, line 6) and generation (line 16). Since both checks are side-effect-free predicates on $F(s)$ and $T$, this reordering preserves exact pruning equivalence while eliminating 80–90% of `ChooseH` calls and cutting lazy $\text{OPEN}$ re-insertions by **4.4×**.

### 4.2 Accelerated Heuristic Selection (Algorithm 3: $\mathrm{ChooseH}$)

<div class="algorithm">

**Algorithm 3: $\mathrm{ChooseH}(s,g,j,b,t^*)$ with Witness Caching & Redundancy Pointers**

**Input:** State $s$, path cost $g$, start index $j$, boolean $b$ indicating whether $h^{j-1}$ was just refuted, and initial goal witness $t^* \in T \cup \{\perp\}$.  
**Output:** First valid heuristic index $i$, or $\perp$ if all candidates are refuted.

| | |
|--:|:--|
| 1 | **if** $j > k(s)$ **then return** $\perp$ |
| 2 | **if** $T=\emptyset$ **then return** $j$ |
| 3 | $r \leftarrow j-1 \text{ if } b \text{ else } j$ |
| 4 | **for** $i=j,\ldots,k(s)$ **do** |
| 5 | &emsp; **if** $\rho_s(i)\geq r$ **then continue** &emsp;▷ $O(1)$ skip via redundancy pointer |
| 6 | &emsp; **if** $t^*\neq\perp$ **and** $\operatorname{Tr}(t^*)\preceq\operatorname{Tr}(g+h^i)$ **then continue** &ensp;▷ L1 witness cache |
| 7 | &emsp; $(dominated, w) \leftarrow \mathrm{GoalDomWitness}(g+h^i)$ |
| 8 | &emsp; **if** $dominated$ **then** $t^* \leftarrow w$; **continue** |
| 9 | &emsp; **return** $i$ &emsp;&emsp;&emsp;&emsp;&emsp;&emsp;&emsp;&emsp;&ensp;▷ $g+h^i$ is undominated by $T$ |
| 10 | **return** $\perp$ |

</div>

When $\mathrm{ChooseH}$ (Algorithm 3) scans $H(s) = \langle h^1, \dots, h^{k(s)} \rangle$ for the first candidate $h^i$ such that $g + h^i$ is not dominated by $T$, consecutive candidates often share similar coordinate bounds. FAST-MVH accelerates this scan via two complementary mechanisms:

1. **Redundancy Pointers ($
ho_s(i)$, line 5):** During offline preprocessing of $H(s)$, we precompute for each index $i$ the largest preceding index $j < i$ that dominates $h^i$ in projected coordinates: $
ho_s(i) = \max \{j < i \mid \operatorname{Tr}(h^j) \preceq \operatorname{Tr}(h^i)\}$ (or $\perp$ if none exists). If $g + h^j$ was already refuted by $T$ during the current scan, then $\operatorname{Tr}(g + h^j) \preceq \operatorname{Tr}(g + h^i)$ guarantees that $g + h^i$ is refuted by the same goal vector, allowing line 5 to skip $h^i$ in $O(1)$ time.
2. **Goal-Witness Caching ($t^*$, line 6):** Whenever $\mathrm{GoalDomWitness}(g + h^i)$ returns $(\mathrm{true}, w)$, we cache the refuting goal vector $t^* \leftarrow w \in T$ (seeded from line 7 of Algorithm 1 during lazy re-evaluation, or $\perp$ at initial generation). On the next candidate $h^{i+1}$, before querying the Goal K-d Tree $T$, line 6 checks in $O(M)$ scalar operations whether $\operatorname{Tr}(t^*) \preceq \operatorname{Tr}(g + h^{i+1})$, refuting $h^{i+1}$ immediately in L1 cache without traversing the tree.

**Lemma 2 (Safe Candidate Skipping) & Proposition 1 (Exactness).** *Lines 5 and 6 of Algorithm 3 skip only candidates $h^i$ whose estimate $g + h^i$ is dominated in projected coordinates by $T$. Consequently, under identical tie-breaking, FAST-MVH expands the exact same node sequence and returns the identical Pareto-optimal solution set $\Pi^*$ as $L\text{-NAMOA}^*_{dr}\text{-mvh}$.*

*Proof.* Every candidate in $[r, i)$ was refuted by $T$. If $
ho_s(i) \ge r$, the goal vector $t \in T$ that refuted $h^{\rho_s(i)}$ satisfies $\operatorname{Tr}(t) \preceq \operatorname{Tr}(g + h^{\rho_s(i)}) \preceq \operatorname{Tr}(g + h^i)$, refuting $h^i$; line 6 directly verifies $\operatorname{Tr}(t^*) \preceq \operatorname{Tr}(g + h^i)$ against an active solution $t^* \in T$. Thus, `ChooseH` selects the identical canonical heuristic index, Lemma 1 ensures `LocalDom` is exact, and commuting side-effect-free predicates preserves exact pruning equivalence at every step.

<div class="tablebox">

**Table 1a. Leaf Capacity ($L$) Sensitivity (12 Instances, $M=4\dots8$).** Relative runtime and dominance comparison overhead vs. $L=1$, and speedup of FAST-MVH over Pure K-d Tree.

| Leaf Size $L$ | **Pure K-d Tree** Cmp. Overhead | **FAST-MVH** Cmp. Overhead | **FAST-MVH** Time Overhead | **Witness & Order Speedup** |
| :---: | :---: | :---: | :---: | :---: |
| **$L = 1$** | **1.00×** *(baseline)* | **1.00×** *(baseline)* | **1.00×** *(baseline)* | **1.95×** *(2.42× cmp)* |
| **$L = 4$** | +1.5% | +1.5% | +1.2% | **1.98×** *(2.43× cmp)* |
| **$L = 8$** | +4.9% | +4.6% | +3.5% | **2.03×** *(2.43× cmp)* |
| **$L = 16$** | +14.0% | +13.5% | +5.9% | **1.94×** *(2.44× cmp)* |
| **$L = 32$** | +31.0% | +29.4% | +4.7% | **2.26×** *(2.45× cmp)* |
| **$L = 64$** | +62.9% | +56.6% | +24.7% | **2.02×** *(2.52× cmp)* |

</div>


## 5 Architectural Engineering & Spatial Indexing

### 5.1 Three K-d Tree Roles and Adaptive Hybrid Frontiers

Whereas prior work applied k-d trees solely to local state frontiers in single-valued search (Shperberg et al. 2025), FAST-MVH coordinates three specialized spatial structures:

- **Global Goal Frontier K-d Tree ($T$):** A dynamic $(M-1)$-dimensional k-d tree over $\operatorname{Tr}(T)$ that answers high-frequency `GoalDomWitness` queries inside `ChooseH` and prunes dominated goal vectors on arrival.
- **Adaptive Local State K-d Trees ($F(s)$):** Most states in a search graph are visited only a few times, where a flat contiguous array outperforms a tree due to hardware prefetching. Each local frontier $F(s)$ starts as a flat array and promotes to a dynamic $(M-1)$-dimensional k-d tree only once $|F(s)| \ge 8$ and its query work exceeds 64 scalar operations. Internal nodes maintain bounding boxes $[\ell(v), u(v)]$: queries prune subtrees with $\ell(v) \npreceq q$, while updates prune subtrees with $q \npreceq u(v)$ and bulk-evict subtrees with $q \preceq \ell(v)$.
- **Fallback History Index ($G_{\mathrm{cl}}(s)$):** For states with large expansion histories, $G_{\mathrm{cl}}(s)$ is organized as a static logarithmic k-d tree forest (Bentley and Saxe 1980), serving as a worst-case safety net for genuine fallback queries.

### 5.2 Leaf Capacity ($L$), $H(s)$ Structure, and Memory Layout

A key hyperparameter of spatial k-d trees is the **maximum leaf capacity $L$**—the number of vectors stored contiguously in a leaf before splitting. Small leaves ($L \in \{1, 4, 8\}$) provide tight bounding boxes $\ell(v)$ that maximize branch pruning, whereas large leaves ($L \in \{32, 64\}$) reduce tree depth at the cost of scanning more vectors per leaf. Across our systematic sweep of $L \in \{1, \dots, 64\}$ on 12 representative instances ($M=4\dots8$, Table 1a), tight leaves ($L \in \{1, 4, 8\}$) consistently minimize dominance comparisons and achieve the fastest execution, whereas enlarging $L$ to $64$ inflates dominance checks by **56% to 63%** and degrades geometric mean runtime by **25% to 29%**. Across all leaf sizes, combining our MVH-specific witness and ordering mechanisms with the trees cuts runtime by an additional **~50% (2.0× speedup)** over using Pure K-d Trees alone. We therefore set $L=8$ for dynamic frontiers ($T, F(s)$) and $L=16$ for static blocks of $G_{\mathrm{cl}}(s)$.

**Why $H(s)$ Is Not Indexed as a K-d Tree.** We also evaluated indexing each state's heuristic set $H(s)$ in a static k-d tree. Because `ChooseH` must return the *lexicographically first* valid heuristic $h^i \in H(s)$ to preserve canonical tie-breaking, tree traversal is constrained to priority order, and testing a subtree bounding box against $T$ requires a full spatial query on $T$. While spatial indexing of $H(s)$ is advantageous when heuristic sets are massive (e.g., thousands of vectors per state), across our evaluated domains increasing $|H(s)|$ beyond moderate sizes (15–50 vectors) yielded no additional search-pruning benefit; for practical set sizes, scanning a flat array with $O(1)$ Redundancy Pointers $\rho_s(i)$ and cached goal witnesses $t^*$ is consistently faster.

**Memory Layout vs. Algorithmic Gains.** Both the reference baseline and FAST-MVH allocate search nodes from a contiguous memory pool, while FAST-MVH also packs frontier coordinate vectors into flat contiguous arrays rather than nested `std::vector` objects. Isolating this implementation-level flat memory layout on the unmodified baseline yields a modest **1.7×–2.8×** cache speedup, confirming that the primary **10× to 340×** acceleration stems strictly from our algorithmic spatial indexing and witness mechanisms.

## 6 Empirical Evaluation

We evaluate **FAST-MVH** against the reference implementation of $L\text{-NAMOA}^*_{dr}\text{-mvh}$ (Wolff, Felner, and Salzman 2026) across **90 benchmark instances** spanning four domains and $M \in \{3, \dots, 8\}$ objectives: (1) **Synthetic Networks** ($M=3$, 50 graphs of 10,000 states, mean $|\Pi^*|=1,260$); (2) **Multi-Objective Grids** ($M=4\dots8$, 20 instances up to $|\Pi^*|=369,351$); (3) **Road Networks** ($M=5$, San Francisco Bay Area roadmaps up to $|\Pi^*|=28,200$); and (4) **8-Objective Robotic Manipulation** ($M=8$, 18 queries on an 8-DOF Franka Emika Panda roadmap up to $|\Pi^*|=422,013$). Admissible, consistent MVHs were constructed exactly as in Wolff et al. (2026) using $A^*_{\text{pex}}$ (Zhang et al. 2022) and differential landmarks (15–50 vectors per state). All solvers were compiled in C++20 (`-O3 -DNDEBUG`) on a single core and verified to produce identical Pareto fronts and node expansions.

### 6.1 Overall Performance & The Effect of Dimensionality

Table 1 summarizes performance across the 78 core instances run to completion by both solvers, revealing a clear structural transition as the number of objectives $M$ grows:

- **Why Gains Are Modest in Three Objectives ($M=3$):** When $M=3$, Dimensionality Reduction projects dominance checks onto $M-1=2$ coordinates, where Pareto frontiers remain small (mean $|\Pi^*|=1,260$) and fit inside L1/L2 cache. Because scanning compact 2D frontiers linearly is already cache-friendly, spatial tree indexing yields a moderate **3.73× geometric mean speedup** (**1.35×** over flat contiguous memory, and up to **9.85×** on the largest frontier).
- **Order-of-Magnitude Acceleration in High Dimensions ($M=4\dots8$):** Beyond $M=3$, the curse of dimensionality causes both the goal frontier $T$ and local frontiers $F(s)$ to grow to hundreds of thousands of vectors, turning linear scans into a severe bottleneck. Across our 28 canonical high-dimensional instances ($M=4\dots8$), FAST-MVH reduces cumulative runtime from **41.6 hours to 11.8 minutes**—a **21.65× geometric mean speedup** (up to **950×** on 8-objective grids) and a **142.6× reduction in dominance comparisons**.
- **Synergy Between Spatial Trees and MVH Coordination:** While enabling only the three k-d trees already achieves substantial speedups over the baseline, adding Local-First Reordering and Goal-Witness Caching cuts runtime by an additional **~2.1× on average** (Table 1a) by eliminating redundant queries before they reach the trees.

<div class="tablebox wide">

**Table 1. FAST-MVH vs. Reference Baseline Across the 78 Core Benchmark Instances ($M = 3\dots8$).** Wall-clock runtime and dominance comparison reduction between reference $L\text{-NAMOA}^*_{dr}\text{-mvh}$ and FAST-MVH. All node expansions and Pareto fronts $|\Pi^*|$ are identical.

| Domain / Suite | $M$ | Instances | Mean Pareto Size $|\Pi^*|$ (Max) | Mean Baseline Time (s) | Mean FAST-MVH Time (s) | **GMean Speedup** | **Peak Speedup** | Dominance Cmp. Reduction |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **Synthetic Networks** | 3 | 50 | 1,260 (3,491) | 1.19s *(0.41s Flat Mem.)* | **0.23s** | **3.73×** *(1.35× vs Flat)* | **26.62×** *(9.85× vs Flat)* | 4.8× |
| **Grids** | 4 | 5 | 13,410 (34,459) | 267.04s | **4.63s** | **8.74×** | **96.11×** | 25.4× |
| **Grids** | 5 | 4 | 57,067 (98,070) | 2,257.99s | **44.94s** | **47.00×** | **224.21×** | 43.2× |
| **Roadmaps (`bay`)** | 5 | 2 | 16,864 (28,200) | 95.83s | **1.05s** | **47.60×** | **109.10×** | 158.4× |
| **Grids** | 6 | 2 | 37,337 (71,405) | 1,818.17s | **11.33s** | **34.90×** | **165.20×** | 91.5× |
| **Grids** | 7 | 4 | 65,500 (192,162) | 7,655.36s | **54.82s** | **25.19×** | **148.70×** | 124.8× |
| **Grids** | 8 | 5 | 100,281 (369,351) | 19,103.26s | **31.06s** | **76.48×** | **950.09×** | 228.9× |
| **Panda Robotics** | 8 | 6 | 1,500 (6,581) | 1,562.77s | **17.39s** | **5.69×** | **288.87×** | 59.3× |
| **CANONICAL HIGH-$M$ SUITE** | **4–8** | **28** | **42,005 (369,351)** | **5,346.77s** *(41.6h tot)* | **25.24s** *(11.8m tot)* | **21.65×** | **950.09×** | **142.6×** |
| **ALL 78 INSTANCES** | **3–8** | **78** | **15,886 (369,351)** | **1,920.12s** *(41.6h tot)* | **9.21s** *(12.0m tot)* | **7.01×** | **950.09×** | **141.9×** |

</div>

<div class="tablebox wide">

**Table 2. Leave-One-Out Component Ablation (4 Core Pillars Across the 28 Canonical Instances).** Each column disables exactly one pillar of FAST-MVH and reports the resulting **Geometric Mean / Peak Slowdown** ($T_{\text{w/o } X} / T_{\text{Full}}$). Runs with $T_{\text{Full}} < 0.10\text{s}$ are excluded from ratios to prevent timer noise.

| Domain | $M$ | Inst. (Eval) | FAST-MVH Full (GMean) | **1. w/o Goal KDT** (GMean / Peak Slowdown) | **2. w/o Local KDT** (GMean / Peak Slowdown) | **3. w/o Local-First** (GMean / Peak Slowdown) | **4. w/o Fallback Index** (GMean / Peak Slowdown) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **Grids** | 4 | 5 (5) | **2.65s** | **1.43×** / 1.60× | **1.29×** / 1.65× | **1.43×** / 1.60× | **1.16×** / 1.47× |
| **Grids** | 5 | 4 (4) | **23.33s** | **2.35×** / 3.80× | **1.97×** / 2.87× | **1.55×** / 1.74× | **1.39×** / 2.27× |
| **Grids** | 6 | 2 (2) | **3.89s** | **4.84×** / 11.69× | **2.50×** / 5.03× | **2.49×** / 2.84× | **1.24×** / 1.53× |
| **Grids** | 7 | 4 (4) | **7.84s** | **4.59×** / 16.78× | **2.30×** / 7.20× | **1.62×** / 1.93× | **0.94×** / 1.17× |
| **Grids** | 8 | 5 (5) | **11.13s** | **8.15×** / 24.08× | **2.92×** / 7.69× | **1.58×** / 1.66× | **1.01×** / 1.08× |
| **Roadmaps** | 5 | 2 (2) | **0.83s** | **14.43×** / 23.52× | **1.56×** / 2.00× | **1.60×** / 1.79× | **0.99×** / 1.00× |
| **Robotics** | 8 | 6 (4) | **5.69s** | **1.26×** / 3.13× | **1.14×** / 1.52× | **1.11×** / 1.31× | **0.91×** / 1.04× |
| **OVERALL SUMMARY** | **4–8** | **28 (26)** | **6.11s** *(706.6s sum)* | **3.32× / 24.08×** *(7,199.7s)* | **1.85× / 7.69×** *(3,115.6s)* | **1.52× / 2.84×** *(1,053.5s)* | **1.08× / 2.27×** *(891.2s)* |

</div>

### 6.2 Leave-One-Out Component Ablation

To isolate the individual contribution of each algorithmic mechanism without order-of-addition bias, we conducted a **Leave-One-Out (LOO) Ablation Study** across the 28 high-dimensional instances ($M=4\dots8$). Starting from full FAST-MVH, we disable one component at a time and measure the resulting runtime slowdown (Table 2; full per-instance breakdown in Appendix Table A1):

- **Goal Frontier K-d Tree ($T$):** Indexing the goal frontier is the single most influential spatial component. Disabling it inflates cumulative runtime by an order of magnitude (over **10× total runtime inflation**, reaching **24.1×** on 8D grids) due to repeated, unindexed scans of $T$ during heuristic selection.
- **Local State K-d Trees ($F(s)$):** Spatial indexing of local frontiers is vital in domains with dense state spaces where states accumulate deep Pareto frontiers. Reverting local trees to flat arrays slows search by up to **7.7×** on high-dimensional grids, inflating local comparisons by **51×**.
- **Local-First Ordering & Witness Caching:** Testing local dominance before goal dominance filters out sub-optimal paths immediately, eliminating 80–90% of redundant goal queries and cutting lazy $\text{OPEN}$ re-insertions by **4.4×**.
- **Fallback History Index ($G_{\mathrm{cl}}(s)$):** Across most instances, disabling the history index incurs negligible slowdown because **Local Full-Witness Verification** resolves 96.7% of potential breakdowns directly in $F(s)$. However, for problems with massive search histories, indexing $G_{\mathrm{cl}}(s)$ reduces fallback comparisons by up to **61×**, serving as an essential worst-case safeguard.

### 6.3 Anatomy of the Monotonicity Breakdown

A central theoretical question in combining Multi-Valued Heuristics with Dimensionality Reduction is how frequently $g_1$-monotonicity breaks, and how costly those breakdowns are in practice. Table 3 presents a systematic anatomical breakdown across all 78 benchmark instances:

- **Witness Bypass Resolves 96.7% of Breakdowns:** In naive dimensionality reduction, any projected dominator with a worse primary cost ($p_1 > g_1$) immediately triggers an unindexed scan of the expansion history $G_{\mathrm{cl}}(s)$—totaling over 50 million fallbacks across our benchmark suite. By continuing the local tree traversal to locate an explicit full witness ($p_1 \le g_1$), FAST-MVH resolves **96.7%** of these conflicts directly within $F(s)$, avoiding history queries entirely.
- **Genuine Fallbacks Vanish in Higher Dimensions:** As dimensionality increases from $M=3$ to $M=8$, the rate of genuine fallbacks drops sharply from **51.8% down to 2.9%** (Table 3). For a true fallback to occur, an existing path must dominate the candidate across all $M-1$ projected objectives while possessing a strictly worse primary cost. In high dimensions, simultaneous dominance across $M-1$ independent criteria becomes geometrically improbable unless the path also dominates on the primary coordinate—in which case it is captured as a local full witness.



### 6.4 Scalability on Large-Scale 8-DOF Robotic Manipulation

To evaluate scalability on high-dimensional real-world tasks, we tested FAST-MVH on an 8-DOF Franka Emika Panda robotic manipulator benchmark (Zhang et al. 2022). This domain presents extreme combinatorial challenges, with Pareto frontiers reaching up to **422,013 optimal trajectories** (Appendix Table A2).

FAST-MVH solved all 13 solvable benchmark queries to exact Pareto optimality, demonstrating two key advantages:

- **Heuristic Quality and Search Space Pruning:** Compared to single-valued heuristics, multi-valued heuristics provide significantly tighter lower bounds. When paired with FAST-MVH, this tighter guidance reduces total node generations by **5.05× on average** (up to **8.30×**), substantially pruning the search space.
- **Computational Tractability:** Without spatial indexing, multi-valued search on this domain is computationally prohibitive—the unindexed baseline requires over **2.5 hours** on a moderate query (`Q0002`, $|\Pi^*|=6,581$), which FAST-MVH solves in **35 seconds** (**288× speedup**), and fails to complete within reasonable time limits on larger queries. Spatial indexing thus transforms high-dimensional multi-valued search from an intractable theoretical construct into a practical planning tool.

### 6.5 Generalization to Single-Valued Search

Because our adaptive frontier k-d trees ($T$ and $F(s)$) do not rely on multi-valued heuristics, they generalize directly to classical single-valued multi-objective search algorithms ($|H(s)|=1$), where $g_1$-monotonicity holds strictly and $G_{\mathrm{cl}}(s)$ is never invoked:

- **Single-Valued $\text{NAMOA}^*_{dr}$ (Pulido et al. 2015):** Indexing $T$ and $F(s)$ accelerates $\text{NAMOA}^*_{dr}$ by **14× to 60×** across $M=4\dots7$ grids, cutting dominance comparisons by up to **214×**.
- **Full-Dimensional $\text{NAMOA}^*$ (Mandow and Pérez de la Cruz 2010):** When dimensionality reduction is omitted entirely and all frontiers operate in full $M$ dimensions, our k-d trees accelerate $\text{NAMOA}^*$ by **11.5×** on $M=5$.
- **Bi-Objective $\text{BOA}^*$ ($M=2$, Ulloa et al. 2020):** When $M=2$, the $(M-1)$-dimensional projected frontier collapses to a single scalar minimum, where our tree check simplifies directly to an $O(1)$ scalar bound identical to $\text{BOA}^*$.

<div class="tablebox wide">

**Table 3. Anatomy of the DR Breakdown Across the 78 Core Benchmark Instances.** Local Full-Witness Verification ($p_1 \le g_1$ inside $F(s)$) resolves **96.7%** of high-dimensional DR breakdowns without touching $G_{\mathrm{cl}}(s)$, while spatial indexing of $G_{\mathrm{cl}}(s)$ slashes comparisons on genuine fallback queries by **34.0×** overall (and up to **61.1×** on grids).

| Domain | $M$ | Instances | **Witness Bypass (%)** | **Genuine Fallback Rate (% Exp.)** | **Fallback Cmp. Reduction** |
| :--- | :---: | :---: | :---: | :---: | :---: |
| **Synthetic Networks (`netM-10`)** | 3 | 50 | **57.1%** | 51.8% *(Max 124.7%)* | **5.6×** |
| **Grids** | 4 | 5 | **94.3%** | 31.1% *(Max 52.7%)* | **24.3×** |
| **Grids** | 5 | 4 | **94.8%** | 23.4% *(Max 33.5%)* | **61.1×** |
| **Roadmaps (`bay_8d_2000`)** | 5 | 2 | **99.98%** | 0.1% *(Max 0.2%)* | **28.1×** *(145.9× peak)* |
| **Grids** | 6 | 2 | **98.4%** | 12.9% *(Max 19.8%)* | **23.4×** |
| **Grids** | 7 | 4 | **98.5%** | 7.6% *(Max 11.5%)* | **40.2×** |
| **Grids** | 8 | 5 | **99.3%** | 2.9% *(Max 3.7%)* | **31.7×** |
| **Panda Robotics** | 8 | 6 | **98.3%** | 7.5% *(Max 26.0%)* | **6.7×** |
| **CANONICAL HIGH-$M$ SUITE** | **4–8** | **28** | **96.7%** | **19.0%** | **34.0×** |

</div>

## 7 Conclusion

Combining Multi-Valued Heuristics with Dimensionality Reduction shifts the primary dominance bottleneck onto the **Goal Frontier $T$ inside `ChooseH`** while breaking $g_1$-monotonicity. **FAST-MVH** resolves both bottlenecks via a **Goal Frontier K-d Tree**, **Local Full-Witness Verification** (resolving 96.7% of DR conflicts directly in $F(s)$), **Local-First Operation Reordering**, and **Goal-Witness Caching**. Across 90 evaluated instances ($M=3\dots8$), FAST-MVH delivers a **21.65× geometric mean speedup** (up to **950×**) on high-dimensional benchmarks, scales to 8-objective robotic manipulation frontiers of **422,013 solutions**, and accelerates single-valued $\text{NAMOA}^*_{dr}$ by up to **60.3×**.

## References

<div class="references">

Bentley, J. L. 1975. Multidimensional binary search trees used for associative searching. *Communications of the ACM*, 18(9): 509–517.

Bentley, J. L.; and Saxe, J. B. 1980. Decomposable searching problems I: Static-to-dynamic transformation. *Journal of Algorithms*, 1(4): 301–358.

Felner, A.; Goldenberg, M.; Sharon, G.; Stern, R.; Beja, T.; Sturtevant, N.; Schaeffer, J.; and Holte, R. 2012. Partial-expansion $A^*$ with selective node generation. In *Proceedings of the AAAI Conference on Artificial Intelligence (AAAI)*, 471–477.

Hernandez Ulloa, C.; Yeoh, W.; Baier, J. A.; Zhang, H.; Suazo, L.; and Koenig, S. 2020. A simple and fast bi-objective search algorithm. In *Proceedings of the International Conference on Automated Planning and Scheduling (ICAPS)*, 143–151.

Korf, R. E. 2004. Best-first frontier search with delayed duplicate detection. In *Proceedings of the AAAI Conference on Artificial Intelligence (AAAI)*, 650–657.

Loui, R. P. 1983. Optimal paths in graphs with stochastic or multidimensional weights. *Communications of the ACM*, 26(9): 670–676.

Mandow, L.; and Pérez de la Cruz, J. L. 2010. Multiobjective $A^*$ search with consistent heuristics. *Journal of the ACM*, 57(5): 1–25.

Pulido, F.-J.; Mandow, L.; and Pérez-de-la-Cruz, J.-L. 2015. Dimensionality reduction in multiobjective shortest path search. *Computers & Operations Research*, 64: 60–70.

Ren, Z.; Zhan, R.; Rathinam, S.; Likhachev, M.; and Choset, H. 2022. Enhanced multi-objective $A^*$ using balanced binary search trees. In *Proceedings of the International Symposium on Combinatorial Search (SoCS)*, 162–170.

Salzman, O.; Felner, A.; Zhang, H.; Chan, S.-H.; and Koenig, S. 2023. Heuristic-search approaches for the multi-objective shortest-path problem. In *Proceedings of the International Joint Conference on Artificial Intelligence (IJCAI)*, 6759–6768.

Shperberg, S. S.; Skyler, A.; Felner, A.; and Salzman, O. 2025. Multi-Objective Heuristic Search with k-d Tree Dominance Indexing. In *Proceedings of the International Symposium on Combinatorial Search (SoCS)*.

Skyler, S.; Shperberg, S. S.; Felner, A.; and Salzman, O. 2024. Who's afraid of multi-objective $A^*$? Unifying and generalizing multi-objective search. In *Proceedings of the International Joint Conference on Artificial Intelligence (IJCAI)*, 2034–2042.

Skyler, S.; Shperberg, S. S.; Felner, A.; and Salzman, O. 2026. A unified framework and taxonomy for dominance checking in multi-objective heuristic search. *Journal of Artificial Intelligence Research (JAIR)*, 82: 101–145.

Stewart, B. S.; and White, C. C. 1991. Multiobjective $A^*$. *Journal of the ACM*, 38(4): 775–814.

Wolff, M.; Felner, A.; and Salzman, O. 2026. Bridging dimensionality reduction and multi-valued heuristics in multi-objective search. In *Proceedings of the International Symposium on Combinatorial Search (SoCS)*.

Zhang, H.; Salzman, O.; Kumar, T. K. S.; Felner, A.; Ulloa, C. H.; and Koenig, S. 2022. $A^*_{\text{pex}}$: Efficient approximate multi-objective search on graphs. In *Proceedings of the International Conference on Automated Planning and Scheduling (ICAPS)*, 394–403.

Zhang, H.; Salzman, O.; Felner, A.; Kumar, T. K. S.; Skyler, S.; Ulloa, C. H.; and Koenig, S. 2023. Bounded-suboptimal and optimal multi-objective search using multi-valued heuristics. In *Proceedings of the International Symposium on Combinatorial Search (SoCS)*.

</div>
</div>
</div>

<div class="paper-page appendix">

## Appendix A: Complete 28-Instance High-Dimensional Evaluation & Leave-One-Out Matrix

Table A1 reports the verified wall-clock runtime (s), speedup ($T_{\text{Base}} / T_{\text{FAST}}$), and Leave-One-Out slowdown multipliers ($T_{\text{w/o } X} / T_{\text{FAST}}$) for every instance in our 28-instance canonical high-dimensional benchmark suite ($M \in \{4, \dots, 8\}$). All runs produced identical Pareto-optimal solution sets.

<div class="tablebox">

| Benchmark Instance | $M$ | $\|\Pi^*\|$ | Expansions | Baseline (s) | **FAST-MVH (s)** | **Speedup** | `w/o Goal KDT` (s / Ratio) | `w/o Local KDT` (s / Ratio) | `w/o Local-First` (s / Ratio) | `w/o Fallback` (s / Ratio) |
| :--- | :-: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `grid10_M4_rho0.0` | 4 | 1,889 | 47,756 | 1.56 | **0.55** | **2.84×** | 0.66 (1.21×) | 0.61 (1.10×) | 0.88 (1.60×) | 0.54 (0.99×) |
| `grid10_M4_rho-0.2` | 4 | 5,080 | 93,274 | 5.85 | **1.31** | **4.47×** | 1.88 (1.44×) | 1.62 (1.24×) | 1.90 (1.45×) | 1.37 (1.05×) |
| `grid10_M4_rho-0.4` | 4 | 9,474 | 147,304 | 12.32 | **2.45** | **5.04×** | 3.44 (1.41×) | 2.93 (1.20×) | 3.43 (1.40×) | 2.56 (1.05×) |
| `grid12_M4_rho0.0` | 4 | 16,147 | 283,658 | 47.06 | **5.66** | **8.31×** | 8.61 (1.52×) | 7.45 (1.32×) | 8.30 (1.47×) | 8.34 (1.47×) |
| `grid15_M4_rho0.0` | 4 | 34,459 | 1,117,374 | 1,268.39 | **13.20** | **96.11×** | 21.15 (1.60×) | 21.80 (1.65×) | 16.61 (1.26×) | 17.30 (1.31×) |
| `grid10_M5_rho0.0` | 5 | 23,150 | 269,107 | 144.53 | **7.39** | **19.55×** | 23.46 (3.17×) | 12.85 (1.74×) | 10.52 (1.42×) | 8.27 (1.12×) |
| `grid10_M5_rho-0.2` | 5 | 48,303 | 475,255 | 818.97 | **34.56** | **23.70×** | 48.07 (1.39×) | 69.66 (2.02×) | 53.61 (1.55×) | 40.51 (1.17×) |
| `grid10_M5_rho-0.4` | 5 | 58,746 | 546,830 | 2,019.56 | **9.01** | **224.21×** | 16.30 (1.81×) | 13.47 (1.50×) | 15.67 (1.74×) | 11.45 (1.27×) |
| `grid12_M5_rho0.0` | 5 | 98,070 | 1,425,808 | 6,048.91 | **128.79** | **46.97×** | 489.32 (3.80×) | 369.57 (2.87×) | 192.42 (1.49×) | 291.95 (2.27×) |
| `bay_8d_2000 (s500)` | 5 | 5,529 | 36,915 | 8.59 | **0.41** | **20.77×** | 9.72 (23.52×) | 0.50 (1.22×) | 0.74 (1.79×) | 0.41 (1.00×) |
| `bay_8d_2000 (s2000)` | 5 | 28,200 | 192,161 | 183.08 | **1.68** | **109.10×** | 14.85 (8.85×) | 3.36 (2.00×) | 2.41 (1.43×) | 1.66 (0.99×) |
| `grid_6x6_M6_rho0.0` | 6 | 3,269 | 16,487 | 5.07 | **0.69** | **7.37×** | 1.38 (2.01×) | 0.85 (1.24×) | 1.95 (2.84×) | 0.69 (1.00×) |
| `grid_8x8_M6_rho0.0` | 6 | 71,405 | 295,885 | 3,631.27 | **21.98** | **165.20×** | 256.91 (11.69×) | 110.46 (5.03×) | 47.86 (2.18×) | 33.69 (1.53×) |
| `grid_5x5_M7_rho0.0` | 7 | 1,694 | 5,370 | 0.94 | **0.17** | **5.44×** | 0.25 (1.47×) | 0.17 (0.99×) | 0.33 (1.93×) | 0.16 (0.94×) |
| `grid_6x6_M7_rho0.0` | 7 | 8,987 | 38,515 | 19.96 | **4.06** | **4.92×** | 11.28 (2.78×) | 5.51 (1.36×) | 6.48 (1.60×) | 2.58 (0.64×) |
| `grid_7x7_M7_rho0.0` | 7 | 59,157 | 221,389 | 2,934.48 | **29.01** | **101.15×** | 187.87 (6.48×) | 83.81 (2.89×) | 43.27 (1.49×) | 32.36 (1.12×) |
| `grid_8x8_M7_rho0.0` | 7 | 192,162 | 823,682 | 27,666.05 | **186.05** | **148.70×** | 3,122.31 (16.78×) | 1,340.46 (7.20×) | 277.22 (1.49×) | 217.17 (1.17×) |
| `grid_5x5_M8_rho0.0` | 8 | 5,877 | 13,819 | 12.77 | **0.77** | **16.50×** | 2.97 (3.84×) | 1.10 (1.42×) | 1.28 (1.66×) | 0.76 (0.98×) |
| `grid_6x6_M8_rho0.0` | 8 | 22,726 | 65,839 | 221.11 | **6.27** | **35.28×** | 41.98 (6.70×) | 13.86 (2.21×) | 10.30 (1.64×) | 5.69 (0.91×) |
| `grid_6x6_M8_rho-0.2` | 8 | 28,284 | 83,866 | 321.82 | **8.13** | **39.58×** | 43.37 (5.33×) | 16.47 (2.03×) | 11.83 (1.46×) | 8.56 (1.05×) |
| `grid_7x7_M8_rho0.0` | 8 | 75,169 | 287,802 | 5,491.50 | **45.96** | **119.48×** | 500.33 (10.89×) | 200.54 (4.36×) | 68.88 (1.50×) | 49.73 (1.08×) |
| `grid_8x8_M8_rho0.0` | 8 | 369,351 | 1,521,453 | 89,469.10 | **94.17** | **950.09×** | 2,267.75 (24.08×) | 724.04 (7.69×) | 155.44 (1.65×) | 95.53 (1.01×) |
| `Panda_S242_G93` | 8 | 13 | 130 | 0.01 | **0.008** | **0.86×** | 0.00 (0.42×) | 0.00 (0.42×) | 0.00 (0.55×) | 0.00 (0.44×) |
| `Panda_S29_G93` | 8 | 50 | 280 | 0.03 | **0.009** | **4.00×** | 0.01 (1.02×) | 0.01 (1.73×) | 0.01 (1.15×) | 0.02 (2.14×) |
| `Panda_S29_G405` | 8 | 46 | 6,711 | 0.60 | **0.19** | **3.14×** | 0.16 (0.85×) | 0.21 (1.08×) | 0.18 (0.93×) | 0.15 (0.76×) |
| `Panda_Q0024` | 8 | 109 | 40,057 | 7.91 | **2.50** | **3.16×** | 2.34 (0.94×) | 2.31 (0.92×) | 2.71 (1.08×) | 2.27 (0.91×) |
| `Panda_Q0010` | 8 | 2,203 | 93,945 | 244.03 | **70.06** | **3.48×** | 69.86 (1.00×) | 77.86 (1.11×) | 80.35 (1.15×) | 67.81 (0.97×) |
| `Panda_Q0002_Roi` | 8 | 6,581 | 738,325 | 9,124.07 | **31.59** | **288.87×** | 98.90 (3.13×) | 47.96 (1.52×) | 41.34 (1.31×) | 32.80 (1.04×) |
| **Suite Summary** | **4–8** | **42,005** | **317,464** | **149,709.6s** | **706.6s** | **21.65× GMean** | **3.32× GMean** *(24.08× Max)* | **1.85× GMean** *(7.69× Max)* | **1.52× GMean** *(2.84× Max)* | **1.08× GMean** *(2.27× Max)* |

</div>

<div style="page-break-before: always;"></div>

## Appendix B: Extended 8-Objective Franka Emika Panda Sweep (`Panda-8D`)

**Table A2. Extended 8-Objective Franka Emika Panda Sweep (`Panda-8D`, Queries `0001`–`0014`).** Comparison of **FAST-MVH** ($\epsilon=1.5$ $A^*_{\text{pex}}$ MVHs) against the Technion CRL single-valued reference solver (`queries_solver_stats.csv`). Query `0003` is unsolvable (0 solutions, timeout in ground truth). Across all 13 solved queries, FAST-MVH matches 100% of ground-truth Pareto solutions $|\Pi^*|$ while slashing node generations by **3.76× to 8.30×** (**5.05× GMean**).

<div class="tablebox">

| Query (`src`$\to$`dst`) | $\|\Pi^*\|$ (Exact Match) | Single-Valued Expansions | **FAST-MVH Expansions** | **Exp. Pruning** | Single-Valued Generations | **FAST-MVH Generations** | **Gen. Pruning** | FAST-MVH Time (s) | Witness Bypass (%) |
| :--- | ---: | ---: | ---: | ---: | :---: | ---: | ---: | :---: | ---: | :---: |
| `Q0001` (`377`$\to$`407`) | **422,013** | 16,882,329 | **15,554,760** | 1.09× | 234,560,935 | **58,020,589** | **4.04×** | 6,824.5s | 70.0% |
| `Q0002` (`702`$\to$`15`) | **6,581** | 1,202,521 | **738,325** | 1.63× | 10,215,043 | **2,240,227** | **4.56×** | 35.6s | 53.4% |
| `Q0004` (`235`$\to$`894`) | **344,021** | 18,981,015 | **15,384,928** | 1.23× | 175,951,617 | **37,190,413** | **4.73×** | 13,823.0s | 71.6% |
| `Q0005` (`555`$\to$`275`) | **189,946** | 11,143,797 | **10,210,216** | 1.09× | 165,673,180 | **28,950,451** | **5.72×** | 15,412.4s | 62.3% |
| `Q0006` (`531`$\to$`647`) | **343,525** | 22,586,901 | **16,521,730** | 1.37× | 203,374,504 | **44,849,039** | **4.53×** | 25,304.6s | 63.0% |
| `Q0007` (`530`$\to$`478`) | **370,975** | 15,005,417 | **9,825,356** | 1.53× | 170,675,489 | **25,419,611** | **6.71×** | 12,094.1s | 68.6% |
| `Q0008` (`831`$\to$`389`) | **162,030** | 5,013,898 | **4,017,613** | 1.25× | 91,235,116 | **10,989,079** | **8.30×** | 715.2s | 80.8% |
| `Q0009` (`367`$\to$`728`) | **188,604** | 30,779,141 | **27,945,268** | 1.10× | 275,773,437 | **66,078,699** | **4.17×** | 20,099.3s | 77.5% |
| `Q0010` (`620`$\to$`93`) | **2,203** | 112,119 | **93,945** | 1.19× | 2,237,770 | **278,729** | **8.03×** | 55.7s | 77.6% |
| `Q0011` (`600`$\to$`421`) | **30,800** | 1,542,646 | **1,447,175** | 1.07× | 16,796,885 | **3,454,153** | **4.86×** | 598.4s | 81.2% |
| `Q0012` (`210`$\to$`735`) | **32,829** | 25,185,261 | **24,816,284** | 1.01× | 209,386,869 | **55,660,697** | **3.76×** | 10,790.4s | 86.6% |
| `Q0013` (`689`$\to$`167`) | **331,407** | 23,234,386 | **18,169,341** | 1.28× | 297,191,165 | **62,539,945** | **4.75×** | 32,479.9s | 61.7% |
| `Q0014` (`650`$\to$`851`) | **242,182** | 12,306,320 | **7,932,917** | 1.55× | 114,271,350 | **24,740,421** | **4.62×** | 3,065.8s | 66.8% |
| **13-Query Summary** | **205,163** *(422K Max)* | **14,151,981** | **12,050,628** | **1.25× GMean** | **151,334,105** | **32,339,389** | **5.05× GMean** | **10,869.1s** | **70.9%** |

</div>
</div>
