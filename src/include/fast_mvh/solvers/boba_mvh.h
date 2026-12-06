#ifndef FAST_MVH_BOBA_MVH_H
#define FAST_MVH_BOBA_MVH_H

// Bi-Objective Bidirectional A* (BOBA*, Ahmadi et al., ESA 2021) and BOBA*-MVH:
//  1. dijkstra_2d_with_ub : 1D Dijkstra on primary objective with (prim, sec) tie-breaking
//  2. BOBAStar            : SOTA single-valued (K=1) BOBA* (1-core & 2-core)
//  3. BOBA_MVH            : Bidirectional Lazy MVH solver at M=2 (1-core & 2-core),
//                           omitting unsafe Line 10* heuristic tuning and using exact
//                           LocalFront2D witness + residue fallback + O(log K) CHOOSEH.

#include "fast_mvh/solvers/boa_mvh.h"

#include <algorithm>
#include <atomic>
#include <chrono>
#include <cstdint>
#include <mutex>
#include <queue>
#include <thread>
#include <utility>
#include <vector>

namespace fast_mvh {

// Computes single-objective shortest path costs from `root` on `adj` along `primary_obj` (0 or 1),
// lexicographically tie-breaking on secondary objective `1 - primary_obj`, recording both `h_prim`
// and the complementary exact path cost `ub_sec`.
inline void dijkstra_2d_with_ub(const AdjacencyMatrix& adj,
                                size_t root,
                                int primary_obj,
                                std::vector<size_t>& h_prim,
                                std::vector<size_t>& ub_sec) {
    const size_t n_states = adj.size();
    const int sec_obj = 1 - primary_obj;
    h_prim.assign(n_states + 1, INF_COST_2D);
    ub_sec.assign(n_states + 1, INF_COST_2D);
    if (root == 0 || root > n_states) return;

    struct QItem {
        size_t p, s;
        uint32_t u;
        bool operator>(const QItem& o) const noexcept {
            if (p != o.p) return p > o.p;
            return s > o.s;
        }
    };
    std::vector<QItem> buf;
    buf.reserve(std::min<size_t>(n_states, 1 << 16));
    std::priority_queue<QItem, std::vector<QItem>, std::greater<QItem>> pq(std::greater<QItem>{}, std::move(buf));

    h_prim[root] = 0;
    ub_sec[root] = 0;
    pq.push({0, 0, static_cast<uint32_t>(root)});

    while (!pq.empty()) {
        const QItem cur = pq.top();
        pq.pop();
        if (cur.p > h_prim[cur.u] || (cur.p == h_prim[cur.u] && cur.s > ub_sec[cur.u])) continue;

        for (const auto& e : adj[cur.u]) {
            const uint32_t v = static_cast<uint32_t>(e.target);
            const size_t np = cur.p + e.cost[primary_obj];
            const size_t ns = cur.s + e.cost[sec_obj];
            if (np < h_prim[v] || (np == h_prim[v] && ns < ub_sec[v])) {
                h_prim[v] = np;
                ub_sec[v] = ns;
                pq.push({np, ns, v});
            }
        }
    }
}

namespace detail {

inline std::vector<std::vector<size_t>> merge_pareto_2d(std::vector<std::pair<size_t, size_t>> pts) {
    std::sort(pts.begin(), pts.end());
    std::vector<std::vector<size_t>> out;
    out.reserve(pts.size());
    size_t min_c2 = std::numeric_limits<size_t>::max();
    for (const auto& p : pts) {
        if (p.second < min_c2) {
            min_c2 = p.second;
            out.push_back({p.first, p.second});
        }
    }
    return out;
}

inline void atomic_min_store(std::atomic<size_t>& target, size_t val) noexcept {
    size_t cur = target.load(std::memory_order_acquire);
    while (val < cur && !target.compare_exchange_weak(cur, val, std::memory_order_release, std::memory_order_acquire)) {
    }
}

}  // namespace detail

// SOTA Single-Valued (K=1) BOBA* (Ahmadi et al., ESA 2021, Algorithms 1-3).
class BOBAStar {
public:
    static SolverStats solve(const AdjacencyMatrix& fwd_adj,
                             const AdjacencyMatrix& rev_adj,
                             size_t source,
                             size_t target,
                             bool single_core,
                             unsigned int time_limit_s) {
        SolverStats st;
        const size_t n_states = fwd_adj.size();
        if (source == 0 || target == 0 || source > n_states || target > n_states) return st;

        const auto t_init0 = std::chrono::steady_clock::now();
        // Preliminary 4 Dijkstras (matching Algorithm 1 lower/upper bounds for both directions)
        std::vector<size_t> h1_f, ub2_f, h2_f, ub1_f;
        std::vector<size_t> h1_b, ub2_b, h2_b, ub1_b;
        dijkstra_2d_with_ub(rev_adj, target, 0, h1_f, ub2_f);
        dijkstra_2d_with_ub(rev_adj, target, 1, h2_f, ub1_f);
        dijkstra_2d_with_ub(fwd_adj, source, 0, h1_b, ub2_b);
        dijkstra_2d_with_ub(fwd_adj, source, 1, h2_b, ub1_b);
        st.init_time_ms = std::chrono::duration<double, std::milli>(std::chrono::steady_clock::now() - t_init0).count();

        if (h1_f[source] >= INF_COST_2D || h2_f[source] >= INF_COST_2D) return st;

        const auto t_search0 = std::chrono::steady_clock::now();

        std::atomic<size_t> ub1{INF_COST_2D};
        std::atomic<size_t> ub2{INF_COST_2D};
        std::atomic<bool> stop_timeout{false};

        // Secondary heuristics tuned atomically (Lemma 10: safe for K=1 SVH BOBA*)
        std::vector<std::atomic<size_t>> tuned_h2_f(n_states + 1);
        std::vector<std::atomic<size_t>> tuned_h1_b(n_states + 1);
        for (size_t s = 0; s <= n_states; ++s) {
            tuned_h2_f[s].store(h2_f[s], std::memory_order_relaxed);
            tuned_h1_b[s].store(h1_b[s], std::memory_order_relaxed);
        }

        struct Entry {
            size_t fp, fs, gp, gs;
            uint32_t id;
            bool operator>(const Entry& o) const noexcept {
                if (fp != o.fp) return fp > o.fp;
                return fs > o.fs;
            }
        };

        struct DirState {
            std::vector<size_t> min_g_sec;
            std::vector<uint8_t> seen;
            std::priority_queue<Entry, std::vector<Entry>, std::greater<Entry>> open;
            std::vector<std::pair<size_t, size_t>> sols;
            uint64_t expansions = 0, generations = 0, cmpchk = 0, cmp_chooseh = 0;
            uint64_t visited_states = 0;
            bool done = false;
            bool timed_out = false;
        };

        DirState fwd, bwd;
        fwd.min_g_sec.assign(n_states + 1, INF_COST_2D);
        bwd.min_g_sec.assign(n_states + 1, INF_COST_2D);
        fwd.seen.assign(n_states + 1, 0);
        bwd.seen.assign(n_states + 1, 0);

        fwd.open.push({h1_f[source], h2_f[source], 0, 0, static_cast<uint32_t>(source)});
        fwd.seen[source] = 1;
        fwd.visited_states = 1;

        bwd.open.push({h2_b[target], h1_b[target], 0, 0, static_cast<uint32_t>(target)});
        bwd.seen[target] = 1;
        bwd.visited_states = 1;

        auto step_dir = [&](DirState& D,
                            const AdjacencyMatrix& adj,
                            size_t goal_id,
                            bool is_fwd,
                            const std::vector<size_t>& h_prim,
                            const std::vector<std::atomic<size_t>>& h_sec_tuned,
                            std::vector<std::atomic<size_t>>& opp_h_sec_tuned,
                            const std::vector<size_t>& ub_sec_path,
                            const std::vector<size_t>& ub_prim_path,
                            std::atomic<size_t>& my_ub_sec,
                            const std::atomic<size_t>& my_ub_prim,
                            size_t max_pops) {
            size_t pops = 0;
            while (!D.open.empty() && pops < max_pops) {
                if (time_limit_s > 0 && ((D.generations & 1023u) == 0u)) {
                    if (stop_timeout.load(std::memory_order_relaxed) ||
                        std::chrono::duration<double>(std::chrono::steady_clock::now() - t_search0).count() >= static_cast<double>(time_limit_s)) {
                        stop_timeout.store(true, std::memory_order_relaxed);
                        D.timed_out = true;
                        D.done = true;
                        return;
                    }
                }
                const Entry x = D.open.top();
                if (x.fp >= my_ub_prim.load(std::memory_order_acquire)) {
                    D.done = true;
                    return;
                }
                D.open.pop();
                ++D.generations;
                ++pops;

                const size_t cur_ub_sec = my_ub_sec.load(std::memory_order_acquire);
                ++D.cmpchk;
                if (x.gs >= D.min_g_sec[x.id]) continue;
                ++D.cmp_chooseh;
                if (x.fs >= cur_ub_sec) continue;

                // Line 10*: Secondary heuristic tuning on first expansion of x.id
                if (D.min_g_sec[x.id] == INF_COST_2D) {
                    const size_t old_opp = opp_h_sec_tuned[x.id].load(std::memory_order_relaxed);
                    if (x.gp > old_opp) {
                        opp_h_sec_tuned[x.id].store(x.gp, std::memory_order_relaxed);
                    }
                }
                D.min_g_sec[x.id] = x.gs;
                ++D.expansions;

                if (x.id == goal_id) {
                    if (!D.sols.empty()) {
                        auto& last = D.sols.back();
                        const size_t last_p = is_fwd ? last.first : last.second;
                        if (last_p == x.fp) D.sols.pop_back();
                    }
                    D.sols.push_back(is_fwd ? std::make_pair(x.gp, x.gs) : std::make_pair(x.gs, x.gp));
                    detail::atomic_min_store(my_ub_sec, x.gs);
                    continue;
                }

                // Lines 17*-22*: Early solution update + terminal node skip
                if (ub_sec_path[x.id] < INF_COST_2D) {
                    const size_t c_sec = x.gs + ub_sec_path[x.id];
                    const size_t c_prim = x.gp + h_prim[x.id];
                    if (c_sec < my_ub_sec.load(std::memory_order_acquire) &&
                        c_prim < my_ub_prim.load(std::memory_order_acquire)) {
                        if (!D.sols.empty()) {
                            auto& last = D.sols.back();
                            const size_t last_p = is_fwd ? last.first : last.second;
                            if (last_p == x.fp) D.sols.pop_back();
                        }
                        D.sols.push_back(is_fwd ? std::make_pair(c_prim, c_sec) : std::make_pair(c_sec, c_prim));
                        detail::atomic_min_store(my_ub_sec, c_sec);
                    }
                    if (h_prim[x.id] == ub_prim_path[x.id]) continue;
                }

                const int p_idx = is_fwd ? 0 : 1;
                const int s_idx = 1 - p_idx;
                const size_t lim_p = my_ub_prim.load(std::memory_order_acquire);
                const size_t lim_s = my_ub_sec.load(std::memory_order_acquire);

                for (const auto& e : adj[x.id]) {
                    const uint32_t nid = static_cast<uint32_t>(e.target);
                    const size_t ngp = x.gp + e.cost[p_idx];
                    const size_t ngs = x.gs + e.cost[s_idx];
                    ++D.cmpchk;
                    if (ngs >= D.min_g_sec[nid]) continue;

                    const size_t nhp = h_prim[nid];
                    const size_t nhs = h_sec_tuned[nid].load(std::memory_order_relaxed);
                    if (nhp >= INF_COST_2D || nhs >= INF_COST_2D) continue;
                    const size_t nfp = ngp + nhp;
                    const size_t nfs = ngs + nhs;
                    ++D.cmp_chooseh;
                    if (nfs >= lim_s || nfp >= lim_p) continue;

                    if (!D.seen[nid]) {
                        D.seen[nid] = 1;
                        ++D.visited_states;
                    }
                    D.open.push({nfp, nfs, ngp, ngs, nid});
                }
            }
            if (D.open.empty()) D.done = true;
        };

        if (single_core) {
            while (!fwd.done || !bwd.done) {
                if (time_limit_s > 0) {
                    const double el = std::chrono::duration<double>(std::chrono::steady_clock::now() - t_search0).count();
                    if (el >= static_cast<double>(time_limit_s)) {
                        st.timeout = true;
                        break;
                    }
                }
                if (!fwd.done) step_dir(fwd, fwd_adj, target, true, h1_f, tuned_h2_f, tuned_h1_b, ub2_f, ub1_f, ub2, ub1, 64);
                if (!bwd.done) step_dir(bwd, rev_adj, source, false, h2_b, tuned_h1_b, tuned_h2_f, ub1_b, ub2_b, ub1, ub2, 64);
            }
        } else {
            const size_t unlimited = std::numeric_limits<size_t>::max();
            std::thread tf([&]() {
                step_dir(fwd, fwd_adj, target, true, h1_f, tuned_h2_f, tuned_h1_b, ub2_f, ub1_f, ub2, ub1, unlimited);
            });
            std::thread tb([&]() {
                step_dir(bwd, rev_adj, source, false, h2_b, tuned_h1_b, tuned_h2_f, ub1_b, ub2_b, ub1, ub2, unlimited);
            });
            tf.join();
            tb.join();
        }

        if (stop_timeout.load(std::memory_order_relaxed) || fwd.timed_out || bwd.timed_out) {
            st.timeout = true;
        }

        st.search_time_ms = std::chrono::duration<double, std::milli>(std::chrono::steady_clock::now() - t_search0).count();
        st.expansions = fwd.expansions + bwd.expansions;
        st.generations = fwd.generations + bwd.generations;
        st.cmpchk = fwd.cmpchk + bwd.cmpchk;
        st.cmp_chooseh = fwd.cmp_chooseh + bwd.cmp_chooseh;
        st.visited_states = fwd.visited_states + bwd.visited_states;
        st.sum_k_visited = st.visited_states;  // K=1

        std::vector<std::pair<size_t, size_t>> merged;
        merged.reserve(fwd.sols.size() + bwd.sols.size());
        merged.insert(merged.end(), fwd.sols.begin(), fwd.sols.end());
        merged.insert(merged.end(), bwd.sols.begin(), bwd.sols.end());
        st.solutions = detail::merge_pareto_2d(std::move(merged));
        return st;
    }
};

// Provably Sound Bidirectional M=2 Lazy MVH solver (BOBA*-MVH):
// - H_F covers s->target sorted (h1 asc, h2 desc), clamped >= (h1_f, h2_f)
// - H_B_swapped covers source->s sorted (h2 asc, h1 desc), clamped >= (h2_b, h1_b)
// - Secondary heuristic tuning (Line 10*) is disabled for soundness under MVH.
// - Local dominance uses exact LocalFront2D (O(1) witness + sparse 2D Pareto residue R[s]).
// - Global heuristic selection uses exact O(log K) choose_h_2d binary search.
class BOBA_MVH {
public:
    template <typename HProvider>
    static SolverStats solve_with(const AdjacencyMatrix& fwd_adj,
                                  const AdjacencyMatrix& rev_adj,
                                  size_t source,
                                  size_t target,
                                  HProvider& H_F,
                                  HProvider& H_B_swapped,
                                  const std::vector<size_t>& h1_f,
                                  const std::vector<size_t>& ub2_f,
                                  const std::vector<size_t>& ub1_f,
                                  const std::vector<size_t>& h2_b,
                                  const std::vector<size_t>& ub1_b,
                                  const std::vector<size_t>& ub2_b,
                                  bool single_core,
                                  unsigned int time_limit_s) {
        SolverStats st;
        const size_t n_states = fwd_adj.size();
        if (source == 0 || target == 0 || source > n_states || target > n_states) return st;
        H_F.ensure(source);
        H_B_swapped.ensure(target);
        if (H_F.count(source) == 0 || H_B_swapped.count(target) == 0) return st;

        const auto t_search0 = std::chrono::steady_clock::now();

        std::atomic<size_t> ub1{INF_COST_2D};
        std::atomic<size_t> ub2{INF_COST_2D};
        std::atomic<bool> stop_timeout{false};

        struct Entry {
            size_t fp, fs, gp, gs;
            uint32_t id, h_idx;
            bool operator>(const Entry& o) const noexcept {
                if (fp != o.fp) return fp > o.fp;
                return fs > o.fs;
            }
        };

        struct DirState {
            LocalFront2D closed;
            std::vector<uint8_t> seen;
            std::priority_queue<Entry, std::vector<Entry>, std::greater<Entry>> open;
            std::vector<std::pair<size_t, size_t>> sols;
            uint64_t expansions = 0, generations = 0, reinsertions = 0;
            uint64_t cmpchk = 0, cmp_chooseh = 0, cmp_full = 0, cmpupd = 0;
            uint64_t good_fb = 0, bad_fb = 0;
            uint64_t visited_states = 0, sum_k_visited = 0;
            bool done = false;
            bool timed_out = false;
        };

        DirState fwd, bwd;
        fwd.closed.init(n_states, H_F.may_have_multi());
        bwd.closed.init(n_states, H_B_swapped.may_have_multi());
        fwd.seen.assign(n_states + 1, 0);
        bwd.seen.assign(n_states + 1, 0);

        fwd.open.push({H_F.h1_at(source, 0), H_F.h2_at(source, 0), 0, 0, static_cast<uint32_t>(source), 0});
        fwd.seen[source] = 1;
        fwd.visited_states = 1;
        fwd.sum_k_visited = H_F.count(source);

        bwd.open.push({H_B_swapped.h1_at(target, 0), H_B_swapped.h2_at(target, 0), 0, 0, static_cast<uint32_t>(target), 0});
        bwd.seen[target] = 1;
        bwd.visited_states = 1;
        bwd.sum_k_visited = H_B_swapped.count(target);

        auto step_dir = [&](DirState& D,
                            const AdjacencyMatrix& adj,
                            size_t goal_id,
                            bool is_fwd,
                            HProvider& H,
                            const std::vector<size_t>& h_prim_ideal,
                            const std::vector<size_t>& ub_sec_path,
                            const std::vector<size_t>& ub_prim_path,
                            std::atomic<size_t>& my_ub_sec,
                            const std::atomic<size_t>& my_ub_prim,
                            size_t max_pops) {
            size_t pops = 0;
            const int p_idx = is_fwd ? 0 : 1;
            const int s_idx = 1 - p_idx;

            while (!D.open.empty() && pops < max_pops) {
                if (time_limit_s > 0 && ((D.generations & 1023u) == 0u)) {
                    if (stop_timeout.load(std::memory_order_relaxed) ||
                        std::chrono::duration<double>(std::chrono::steady_clock::now() - t_search0).count() >= static_cast<double>(time_limit_s)) {
                        stop_timeout.store(true, std::memory_order_relaxed);
                        D.timed_out = true;
                        D.done = true;
                        return;
                    }
                }
                const Entry x = D.open.top();
                if (x.fp >= my_ub_prim.load(std::memory_order_acquire)) {
                    D.done = true;
                    return;
                }
                D.open.pop();
                ++D.generations;
                ++pops;

                const size_t cur_ub_sec = my_ub_sec.load(std::memory_order_acquire);
                ++D.cmpchk;
                if (x.fs >= cur_ub_sec) {
                    const size_t r = choose_h_2d(H, x.id, x.gs, static_cast<size_t>(x.h_idx) + 1, cur_ub_sec, D.cmp_chooseh);
                    if (r < H.count(x.id)) {
                        const size_t nfp = x.gp + H.h1_at(x.id, r);
                        if (nfp < my_ub_prim.load(std::memory_order_acquire)) {
                            D.open.push({nfp, x.gs + H.h2_at(x.id, r), x.gp, x.gs, x.id, static_cast<uint32_t>(r)});
                            ++D.reinsertions;
                        }
                    }
                    continue;
                }

                const auto loc = D.closed.check(x.id, x.gp, x.gs, D.cmpchk, D.cmp_full);
                if (loc != LocalFront2D::NONE) {
                    if (loc == LocalFront2D::RESIDUE_FULL) ++D.bad_fb;
                    continue;
                }
                if (x.gs >= D.closed.min_g2[x.id]) ++D.good_fb;

                D.closed.update(x.id, x.gp, x.gs, D.cmpupd);
                ++D.expansions;

                if (x.id == goal_id) {
                    while (!D.sols.empty()) {
                        const size_t last_p = is_fwd ? D.sols.back().first : D.sols.back().second;
                        if (last_p >= x.gp) D.sols.pop_back();
                        else break;
                    }
                    D.sols.push_back(is_fwd ? std::make_pair(x.gp, x.gs) : std::make_pair(x.gs, x.gp));
                    detail::atomic_min_store(my_ub_sec, x.gs);
                    continue;
                }

                // Safe Early Solution Update:
                // Valid only when c_prim = x.gp + h_prim_ideal[x.id] <= x.fp (always holds because H is clamped >= ideal!).
                // Note: if x.h_idx == 0, H[x.id][0].h1 == h_prim_ideal[x.id], so c_prim == x.fp.
                // Even if x.h_idx > 0 or H was strengthened, checking ub_sec_path against BOTH atomic bounds
                // and popping any dominated tail from D.sols (ordered by gp) keeps Sols exact.
                if (x.h_idx == 0 && ub_sec_path[x.id] < INF_COST_2D) {
                    const size_t c_prim = x.gp + h_prim_ideal[x.id];
                    const size_t c_sec = x.gs + ub_sec_path[x.id];
                    if (c_sec < my_ub_sec.load(std::memory_order_acquire) &&
                        c_prim < my_ub_prim.load(std::memory_order_acquire)) {
                        while (!D.sols.empty()) {
                            const size_t last_p = is_fwd ? D.sols.back().first : D.sols.back().second;
                            if (last_p >= c_prim) D.sols.pop_back();
                            else break;
                        }
                        D.sols.push_back(is_fwd ? std::make_pair(c_prim, c_sec) : std::make_pair(c_sec, c_prim));
                        detail::atomic_min_store(my_ub_sec, c_sec);
                    }
                    if (h_prim_ideal[x.id] == ub_prim_path[x.id]) continue;
                }

                const size_t lim_p = my_ub_prim.load(std::memory_order_acquire);
                for (const auto& e : adj[x.id]) {
                    const uint32_t nid = static_cast<uint32_t>(e.target);
                    if (!H.is_reachable(nid)) continue;

                    const size_t ngp = x.gp + e.cost[p_idx];
                    const size_t ngs = x.gs + e.cost[s_idx];

                    const auto nloc = D.closed.check(nid, ngp, ngs, D.cmpchk, D.cmp_full);
                    if (nloc != LocalFront2D::NONE) {
                        if (nloc == LocalFront2D::RESIDUE_FULL) ++D.bad_fb;
                        continue;
                    }
                    if (ngs >= D.closed.min_g2[nid]) ++D.good_fb;

                    H.ensure(nid);
                    const size_t k_nid = H.count(nid);
                    if (k_nid == 0) continue;
                    const size_t lim_s = my_ub_sec.load(std::memory_order_acquire);
                    const size_t r = choose_h_2d(H, nid, ngs, 0, lim_s, D.cmp_chooseh);
                    if (r >= k_nid) continue;

                    const size_t nfp = ngp + H.h1_at(nid, r);
                    if (nfp >= lim_p) continue;

                    if (!D.seen[nid]) {
                        D.seen[nid] = 1;
                        ++D.visited_states;
                        D.sum_k_visited += k_nid;
                    }
                    D.open.push({nfp, ngs + H.h2_at(nid, r), ngp, ngs, nid, static_cast<uint32_t>(r)});
                }
            }
            if (D.open.empty()) D.done = true;
        };

        if (single_core) {
            while (!fwd.done || !bwd.done) {
                if (time_limit_s > 0) {
                    const double el = std::chrono::duration<double>(std::chrono::steady_clock::now() - t_search0).count();
                    if (el >= static_cast<double>(time_limit_s)) {
                        st.timeout = true;
                        break;
                    }
                }
                if (!fwd.done) step_dir(fwd, fwd_adj, target, true, H_F, h1_f, ub2_f, ub1_f, ub2, ub1, 64);
                if (!bwd.done) step_dir(bwd, rev_adj, source, false, H_B_swapped, h2_b, ub1_b, ub2_b, ub1, ub2, 64);
            }
        } else {
            const size_t unlimited = std::numeric_limits<size_t>::max();
            std::thread tf([&]() {
                step_dir(fwd, fwd_adj, target, true, H_F, h1_f, ub2_f, ub1_f, ub2, ub1, unlimited);
            });
            std::thread tb([&]() {
                step_dir(bwd, rev_adj, source, false, H_B_swapped, h2_b, ub1_b, ub2_b, ub1, ub2, unlimited);
            });
            tf.join();
            tb.join();
        }

        if (stop_timeout.load(std::memory_order_relaxed) || fwd.timed_out || bwd.timed_out) {
            st.timeout = true;
        }

        st.search_time_ms = std::chrono::duration<double, std::milli>(std::chrono::steady_clock::now() - t_search0).count();
        st.expansions = fwd.expansions + bwd.expansions;
        st.generations = fwd.generations + bwd.generations;
        st.reinsertions = fwd.reinsertions + bwd.reinsertions;
        st.cmpchk = fwd.cmpchk + bwd.cmpchk;
        st.cmp_chooseh = fwd.cmp_chooseh + bwd.cmp_chooseh;
        st.cmp_full = fwd.cmp_full + bwd.cmp_full;
        st.cmpupd = fwd.cmpupd + bwd.cmpupd;
        st.good_fb = fwd.good_fb + bwd.good_fb;
        st.bad_fb = fwd.bad_fb + bwd.bad_fb;
        st.visited_states = fwd.visited_states + bwd.visited_states;
        st.sum_k_visited = fwd.sum_k_visited + bwd.sum_k_visited;

        std::vector<std::pair<size_t, size_t>> merged;
        merged.reserve(fwd.sols.size() + bwd.sols.size());
        merged.insert(merged.end(), fwd.sols.begin(), fwd.sols.end());
        merged.insert(merged.end(), bwd.sols.begin(), bwd.sols.end());
        st.solutions = detail::merge_pareto_2d(std::move(merged));
        return st;
    }

    static SolverStats solve(const AdjacencyMatrix& fwd_adj,
                             const AdjacencyMatrix& rev_adj,
                             size_t source,
                             size_t target,
                             const FlatMVH2D& H_F,
                             const FlatMVH2D& H_B_swapped,
                             const std::vector<size_t>& h1_f,
                             const std::vector<size_t>& ub2_f,
                             const std::vector<size_t>& ub1_f,
                             const std::vector<size_t>& h2_b,
                             const std::vector<size_t>& ub1_b,
                             const std::vector<size_t>& ub2_b,
                             bool single_core,
                             unsigned int time_limit_s) {
        return solve_with(fwd_adj, rev_adj, source, target, H_F, H_B_swapped,
                          h1_f, ub2_f, ub1_f, h2_b, ub1_b, ub2_b, single_core, time_limit_s);
    }
};

}  // namespace fast_mvh

#endif  // FAST_MVH_BOBA_MVH_H
