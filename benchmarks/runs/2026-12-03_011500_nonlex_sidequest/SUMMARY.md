# Side-Quest Findings: Non-Lex `CHOOSEH`, Non-Lex `OPEN`, and Ideal-Guarded Deferred `CHOOSEH`

All experiments were executed in `scratchpad/` (`experiment_nonlex_sidequest.cpp`, `experiment_nonlex_v2.cpp`, `experiment_nonlex_v3.cpp`) without modifying `src/` or `baselines/`. Exactness was verified via canonical sorted Pareto-front SHA-256 against `FAST_LEX_LINEAR` (`L_NAMOA_DR_MVH_FAST3`).

---

## 1. Key Theoretical & Empirical Findings

### Finding A: Non-Lex `CHOOSEH` (breaking $h_0$-order) breaks Goal DR
- **Observation (Round 1)**: Relaxing $h_0$-order in `CHOOSEH` while keeping $T$ in $(D-1)$ dims caused Goal DR to falsely prune **30–47% of $P^*$** whenever `OPEN` popped a goal $t$ with $g_0 + h_{1,0} < t_0 \le g_0 + h_{2,0}$.
- **Observation (Round 2)**: Moving $T$ to full-$D$ (`FallbackIndex<D>`) restored exactness (`38,204 OK`), but losing $(D-1)$-dim Goal DR made `T` queries **5–30× slower** (`46.3s` vs `5.4s` on `grid_10x10_d4`).
- **Conclusion**: $h_0$-order in `CHOOSEH` is **necessary** for $(D-1)$-dim Goal DR.

### Finding B: Non-Lex `OPEN` (Normalized Sum / Raw Sum / Max) at $M = 3..6$
- **Exactness**: Verified **100% bit-identical (`OK`)** on all admissible MVHs (`grid_10x10_d4`, `grid_16x16_M4`, `grid_25x25_M3`, `grid_8x8_M5`, `grid_10x10_M5`, `grid_10x10_M6`). *(Note: `US_ChicagoSketch` APEX MVH with `eps=0.02` mismatched because slight inadmissibility interacts with early knee pruning in $T$.)*
- **Reinsertions**: Slashed reinsertions dramatically (**34.6×** on `grid_10x10_d4`: `14,545` vs `503,823`; **12.9×** on `grid_16x16_M4`: `3,106` vs `40,106`; **3.7×** on `grid_10x10_M6`: `38` vs `140`) and `CMP_CHOOSEH` (**47.6×** on `grid_10x10_M6`: `6,362` vs `302,696`).
- **Why it still lost in wall-clock time**:
  - Expansions (`EXP`) were **virtually identical** (`167,380` vs `167,411` on `d4`; `85,051` vs `85,051` on `M4`; `13,305` vs `13,305` on `M5`; `40,449` vs `40,449` on `M6`) — early knee discovery in $T$ did **not** prune significantly more states.
  - Meanwhile, losing DR forced both $T$ and $G_{cl}(s)$ into **$D$-dimensional** `HybridFrontier<D+1>` instead of $(D-1)$-dimensional DR, increasing `CMP_TOTAL` and making total runtime **1.5–2.5× slower** than `FAST_LEX` even at $M=5, 6$.

### Finding C: The Real Winner — Ideal-Guarded Deferred `CHOOSEH` (Preserves 100% DR!)
Instead of breaking lex order, we keep **Lex `OPEN` + Goal DR + Local DR 100% intact** and defer `CHOOSEH` to pop time, using the single ideal vector $h_{\text{ideal}}(s) = \min_{h \in H(s)} h$ as an $O(1)$ guard:
- **`FAST_DEFERRED_IDEAL`** (push `g + h_ideal[s]`, run `CHOOSEH` at pop after `local_check` + `T(g + h_ideal)`):
  - Beat `FAST_LEX_LINEAR` on **4/4** large-$K$ instances in Round 3 (`results_v2.txt`):
    - `grid_10x10_d4` ($M=4, K=38\text{k}$): **12,070 ms** vs **13,780 ms** (**1.14×**)
    - `grid_16x16_M4` ($M=4, K=10.6\text{k}$): **2,711 ms** vs **2,918 ms** (**1.08×**)
    - `grid_25x25_M3` ($M=3, K=5.3\text{k}$): **1,571 ms** vs **1,608 ms** (**1.02×**)
    - `US_ChicagoSketch` ($M=5, K=4.1\text{k}$): **6,817 ms** vs **32,330 ms** (**4.74×**, and faster than `FAST_LEX_HKDT` **7,502 ms**)
- **`IDEAL_DEF_H0_LIN` / `IDEAL_DEF_H0_LAZY_HK`** (push `H[s][0]` to avoid extra reinsertions, guard gen & pop with `h_ideal`):
  - `grid_10x10_M5` ($M=5, K=197$): **13.7 ms** vs **81.2 ms** (**5.93× faster**)
  - `grid_10x10_M6` ($M=6, K=538$): **241.2 ms** vs **1,157.5 ms** (**4.80× faster**, **12.4×** fewer `CMP_CHOOSEH`)
  - `grid_10x10_M6` ($M=6, K=9,153$): **12,595 ms** vs **16,107 ms** (**1.28× faster**, **2.57×** fewer `CMP_CHOOSEH`)
  - `US_ChicagoSketch` ($M=5, K=4.1\text{k}$): **7,225 ms** vs **23,145 ms** (**3.20× faster**)

*(On `US_ChicagoSketch` `dh K=255` with `|P*| = 29,683`, `FAST_LEX_HKDT_WIT` was the only mode to finish under 60s at **58,594 ms**.)*
