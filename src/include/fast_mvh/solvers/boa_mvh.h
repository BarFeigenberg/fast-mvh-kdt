#ifndef FAST_MVH_BOA_MVH_H
#define FAST_MVH_BOA_MVH_H

// Fast M=2 (Bi-Objective) solvers:
//  1. FlatMVH2D       : CSR contiguous 2D Pareto-filtered MVH sorted by (h1 asc, h2 desc)
//  2. choose_h_2d     : Exact O(log K) binary search over decreasing h2
//  3. LocalFront2D    : O(1) witness fast path + sparse 2D Pareto residue R[s]
//  4. BOAStarFast     : Flat-array single-valued (K=1) BOA* baseline
//  5. L_BOA_MVH       : Specialized M=2 Lazy MVH solver (bit-identical to L_NAMOA_DR_MVH / FAST3)

#include "data_structures/adjacency_matrix.h"
#include "definitions.h"

#include <algorithm>
#include <chrono>
#include <cstdint>
#include <limits>
#include <map>
#include <memory>
#include <queue>
#include <unordered_map>
#include <utility>
#include <vector>

namespace fast_mvh {

constexpr size_t INF_COST_2D = std::numeric_limits<size_t>::max() / 4;

struct SolverStats {
    std::vector<std::vector<size_t>> solutions;
    uint64_t expansions = 0;
    uint64_t generations = 0;
    uint64_t reinsertions = 0;
    uint64_t cmpchk = 0;
    uint64_t cmp_chooseh = 0;
    uint64_t cmp_full = 0;
    uint64_t cmpupd = 0;
    uint64_t good_fb = 0;
    uint64_t bad_fb = 0;
    uint64_t visited_states = 0;
    uint64_t sum_k_visited = 0;
    double search_time_ms = 0.0;
    double init_time_ms = 0.0;
    bool timeout = false;
};

struct FlatMVH2D {
    size_t num_states = 0;
    std::vector<uint32_t> offsets;
    std::vector<size_t> h1;
    std::vector<size_t> h2;
    size_t max_k = 0;
    size_t total_vecs = 0;

    bool is_reachable(size_t s) const noexcept { return offsets[s + 1] > offsets[s]; }
    bool may_have_multi() const noexcept { return max_k > 1; }
    void ensure(size_t) const noexcept {}
    size_t count(size_t s) const noexcept {
        return static_cast<size_t>(offsets[s + 1] - offsets[s]);
    }
    size_t h1_at(size_t s, size_t i) const noexcept { return h1[offsets[s] + i]; }
    size_t h2_at(size_t s, size_t i) const noexcept { return h2[offsets[s] + i]; }
    double avg_k() const noexcept {
        return num_states > 0 ? static_cast<double>(total_vecs) / static_cast<double>(num_states) : 0.0;
    }

    // Build CSR 2D Pareto-filtered MVH clamped >= (ideal_p1, ideal_p2).
    // When swap_coords == true, input vectors' (v[1], v[0]) become (prim, sec).
    static FlatMVH2D build(const MultiValuedHeuristic& mvh,
                           size_t n_states,
                           size_t target,
                           const std::vector<size_t>& ideal_p1,
                           const std::vector<size_t>& ideal_p2,
                           bool swap_coords = false) {
        FlatMVH2D out;
        out.num_states = n_states;
        out.offsets.assign(n_states + 2, 0);
        out.h1.reserve(n_states * 2);
        out.h2.reserve(n_states * 2);

        std::vector<std::pair<size_t, size_t>> tmp;
        for (size_t s = 0; s <= n_states; ++s) {
            out.offsets[s] = static_cast<uint32_t>(out.h1.size());
            if (s == 0) continue;
            if (s == target) {
                out.h1.push_back(0);
                out.h2.push_back(0);
                out.max_k = std::max<size_t>(out.max_k, 1);
                ++out.total_vecs;
                continue;
            }
            const size_t ip1 = (s < ideal_p1.size()) ? ideal_p1[s] : INF_COST_2D;
            const size_t ip2 = (s < ideal_p2.size()) ? ideal_p2[s] : INF_COST_2D;
            if (ip1 >= INF_COST_2D || ip2 >= INF_COST_2D) {
                continue;  // Unreachable from/to target
            }

            tmp.clear();
            if (s < mvh.size() && !mvh[s].empty()) {
                tmp.reserve(mvh[s].size());
                for (const auto& v : mvh[s]) {
                    if (v.size() < 2) continue;
                    size_t a = swap_coords ? v[1] : v[0];
                    size_t b = swap_coords ? v[0] : v[1];
                    if (a >= INF_COST_2D || b >= INF_COST_2D) continue;
                    tmp.emplace_back(std::max(a, ip1), std::max(b, ip2));
                }
            }
            if (tmp.empty()) {
                tmp.emplace_back(ip1, ip2);
            }
            std::sort(tmp.begin(), tmp.end());
            size_t min_sec = std::numeric_limits<size_t>::max();
            size_t kept = 0;
            for (const auto& p : tmp) {
                if (p.second < min_sec) {
                    min_sec = p.second;
                    out.h1.push_back(p.first);
                    out.h2.push_back(p.second);
                    ++kept;
                }
            }
            out.max_k = std::max(out.max_k, kept);
            out.total_vecs += kept;
        }
        out.offsets[n_states + 1] = static_cast<uint32_t>(out.h1.size());
        return out;
    }
};

// Exact O(log K) CHOOSEH for M=2:
// Returns lowest index i >= start such that g2 + H.h2_at(s, i) < ub2 (or k if none).
template <typename HProvider>
inline size_t choose_h_2d(const HProvider& H,
                          size_t s,
                          size_t g2,
                          size_t start,
                          size_t ub2,
                          uint64_t& cmp_chooseh) noexcept {
    const size_t k = H.count(s);
    if (start >= k || g2 >= ub2) return k;
    const size_t limit = ub2 - g2;  // need h2[i] < limit

    ++cmp_chooseh;
    if (H.h2_at(s, start) < limit) return start;
    if (start + 1 >= k) return k;

    ++cmp_chooseh;
    if (H.h2_at(s, k - 1) >= limit) return k;

    size_t lo = start + 1;
    size_t hi = k - 1;
    while (lo < hi) {
        const size_t mid = lo + ((hi - lo) >> 1);
        ++cmp_chooseh;
        if (H.h2_at(s, mid) < limit) {
            hi = mid;
        } else {
            lo = mid + 1;
        }
    }
    return lo;
}

// Exact 2D local dominance frontier:
// Stores (g1_at_min_g2[s], min_g2[s]) flat for O(1) fast path + flat sparse residue R[s]
// with lazy O(log |R|) std::map promotion when |R[s]| >= 64.
struct LocalFront2D {
    enum Result { NONE = 0, WITNESS_FULL = 1, RESIDUE_FULL = 2 };

    std::vector<size_t> min_g2;
    std::vector<size_t> g1_at_min_g2;
    std::vector<std::vector<std::pair<size_t, size_t>>> vec_res;
    std::vector<std::unique_ptr<std::map<size_t, size_t>>> tree_res;
    bool track_residue = true;

    void init(size_t n_states, bool enable_residue = true) {
        track_residue = enable_residue;
        min_g2.assign(n_states + 1, INF_COST_2D);
        g1_at_min_g2.assign(n_states + 1, INF_COST_2D);
        tree_res.clear();
        if (enable_residue) {
            vec_res.assign(n_states + 1, {});
            tree_res.resize(n_states + 1);
        } else {
            vec_res.clear();
        }
    }

    Result check(uint32_t s, size_t g1, size_t g2, uint64_t& cmpchk, uint64_t& cmp_full) const {
        ++cmpchk;
        if (g2 < min_g2[s]) return NONE;
        if (g1 >= g1_at_min_g2[s]) return WITNESS_FULL;
        if (!track_residue) return NONE;

        if (tree_res[s]) {
            const auto& mp = *tree_res[s];
            auto ub = mp.upper_bound(g1);
            if (ub == mp.begin()) return NONE;
            --ub;
            ++cmp_full;
            return (ub->second <= g2) ? RESIDUE_FULL : NONE;
        }
        const auto& pts = vec_res[s];
        if (pts.empty()) return NONE;
        // pts is sorted by g1 ascending, g2 strictly descending.
        auto ub = std::upper_bound(
            pts.begin(), pts.end(), g1,
            [](size_t val, const std::pair<size_t, size_t>& p) { return val < p.first; });
        if (ub == pts.begin()) return NONE;
        --ub;
        ++cmp_full;
        return (ub->second <= g2) ? RESIDUE_FULL : NONE;
    }

    // Insert a non-dominated point (g1, g2) into state s's expanded set.
    void update(uint32_t s, size_t g1, size_t g2, uint64_t& cmpupd) {
        if (min_g2[s] == INF_COST_2D) {
            min_g2[s] = g2;
            g1_at_min_g2[s] = g1;
            return;
        }
        ++cmpupd;
        if (g2 < min_g2[s]) {
            if (track_residue && g1 > g1_at_min_g2[s]) {
                insert_residue(s, g1_at_min_g2[s], min_g2[s], cmpupd);
            }
            min_g2[s] = g2;
            g1_at_min_g2[s] = g1;
            return;
        }
        if (g2 == min_g2[s]) {
            if (g1 < g1_at_min_g2[s]) g1_at_min_g2[s] = g1;
            return;
        }
        // g2 > min_g2[s] and g1 < g1_at_min_g2[s]
        if (track_residue) {
            insert_residue(s, g1, g2, cmpupd);
        }
    }

private:
    void insert_residue(uint32_t s, size_t g1, size_t g2, uint64_t& cmpupd) {
        if (!tree_res[s]) {
            auto& pts = vec_res[s];
            if (pts.empty() || g1 > pts.back().first) {
                if (!pts.empty()) {
                    ++cmpupd;
                    if (pts.back().second <= g2) return;
                }
                pts.emplace_back(g1, g2);
                return;
            }
            if (pts.size() >= 64) {
                auto mp = std::make_unique<std::map<size_t, size_t>>();
                for (const auto& kv : pts) {
                    mp->emplace_hint(mp->end(), kv.first, kv.second);
                }
                tree_res[s] = std::move(mp);
                std::vector<std::pair<size_t, size_t>>().swap(pts);
            }
        }
        if (tree_res[s]) {
            auto& mp = *tree_res[s];
            auto pos = mp.lower_bound(g1);
            if (pos != mp.begin()) {
                ++cmpupd;
                if (std::prev(pos)->second <= g2) return;
            }
            if (pos != mp.end() && pos->first == g1) {
                ++cmpupd;
                if (pos->second <= g2) return;
                pos->second = g2;
                auto er = std::next(pos);
                while (er != mp.end() && er->second >= g2) {
                    ++cmpupd;
                    er = mp.erase(er);
                }
                return;
            }
            while (pos != mp.end() && pos->second >= g2) {
                ++cmpupd;
                pos = mp.erase(pos);
            }
            mp.emplace_hint(pos, g1, g2);
            return;
        }

        auto& pts = vec_res[s];
        // Maintain sorted by g1 asc, g2 strictly desc.
        auto pos = std::lower_bound(
            pts.begin(), pts.end(), std::make_pair(g1, size_t(0)),
            [](const std::pair<size_t, size_t>& a, const std::pair<size_t, size_t>& b) {
                return a.first < b.first;
            });
        // Dominated by predecessor?
        if (pos != pts.begin()) {
            ++cmpupd;
            if (std::prev(pos)->second <= g2) return;
        }
        if (pos != pts.end() && pos->first == g1) {
            ++cmpupd;
            if (pos->second <= g2) return;
            pos->second = g2;
            auto next_it = std::next(pos);
            auto erase_end = next_it;
            while (erase_end != pts.end() && erase_end->second >= g2) {
                ++cmpupd;
                ++erase_end;
            }
            pts.erase(next_it, erase_end);
            return;
        }
        auto erase_end = pos;
        while (erase_end != pts.end() && erase_end->second >= g2) {
            ++cmpupd;
            ++erase_end;
        }
        const size_t idx = static_cast<size_t>(pos - pts.begin());
        if (erase_end != pos) {
            pts.erase(pos, erase_end);
        }
        pts.insert(pts.begin() + static_cast<std::ptrdiff_t>(idx), {g1, g2});
    }
};

// Fast flat-array single-valued (K=1) BOA* baseline for M=2.
class BOAStarFast {
public:
    static SolverStats solve(const AdjacencyMatrix& fwd_adj,
                             size_t source,
                             size_t target,
                             const std::vector<size_t>& h1,
                             const std::vector<size_t>& h2,
                             unsigned int time_limit_s) {
        SolverStats st;
        const auto t0 = std::chrono::steady_clock::now();
        const size_t n_states = fwd_adj.size();
        if (source == 0 || target == 0 || source > n_states || target > n_states) return st;
        if (h1[source] >= INF_COST_2D || h2[source] >= INF_COST_2D) return st;

        struct Entry {
            size_t f1, f2, g1, g2;
            uint32_t id;
            bool operator>(const Entry& o) const noexcept {
                if (f1 != o.f1) return f1 > o.f1;
                return f2 > o.f2;
            }
        };

        std::vector<size_t> min_g2(n_states + 1, INF_COST_2D);
        std::vector<uint8_t> seen(n_states + 1, 0);
        std::vector<Entry> heap;
        heap.reserve(1 << 14);
        std::priority_queue<Entry, std::vector<Entry>, std::greater<Entry>> open(std::greater<Entry>{}, std::move(heap));

        open.push({h1[source], h2[source], 0, 0, static_cast<uint32_t>(source)});
        seen[source] = 1;
        st.visited_states = 1;
        st.sum_k_visited = 1;

        size_t iter = 0;
        while (!open.empty()) {
            if (time_limit_s > 0 && (++iter & 1023u) == 0u) {
                const double elapsed_s = std::chrono::duration<double>(std::chrono::steady_clock::now() - t0).count();
                if (elapsed_s >= static_cast<double>(time_limit_s)) {
                    st.timeout = true;
                    break;
                }
            }

            const Entry x = open.top();
            open.pop();
            ++st.generations;

            ++st.cmpchk;
            if (x.g2 >= min_g2[x.id]) continue;
            ++st.cmp_chooseh;
            if (x.f2 >= min_g2[target]) continue;

            min_g2[x.id] = x.g2;
            ++st.expansions;

            if (x.id == target) {
                st.solutions.push_back({x.g1, x.g2});
                continue;
            }

            for (const auto& e : fwd_adj[x.id]) {
                const uint32_t nid = static_cast<uint32_t>(e.target);
                const size_t ng1 = x.g1 + e.cost[0];
                const size_t ng2 = x.g2 + e.cost[1];
                ++st.cmpchk;
                if (ng2 >= min_g2[nid]) continue;
                const size_t nh1 = h1[nid];
                const size_t nh2 = h2[nid];
                if (nh1 >= INF_COST_2D || nh2 >= INF_COST_2D) continue;
                const size_t nf2 = ng2 + nh2;
                ++st.cmp_chooseh;
                if (nf2 >= min_g2[target]) continue;

                if (!seen[nid]) {
                    seen[nid] = 1;
                    ++st.visited_states;
                    ++st.sum_k_visited;
                }
                open.push({ng1 + nh1, nf2, ng1, ng2, nid});
            }
        }

        st.search_time_ms = std::chrono::duration<double, std::milli>(std::chrono::steady_clock::now() - t0).count();
        return st;
    }
};

// Specialized M=2 Lazy MVH solver (O(log K) CHOOSEH + O(1) witness + sparse 2D Pareto residue R[s]).
// Produces bit-identical Pareto fronts and expansion sequences to L_NAMOA_DR_MVH / FAST3.
class L_BOA_MVH {
public:
    template <typename HProvider>
    static SolverStats solve_with(const AdjacencyMatrix& fwd_adj,
                                  size_t source,
                                  size_t target,
                                  HProvider& H,
                                  unsigned int time_limit_s) {
        SolverStats st;
        const auto t0 = std::chrono::steady_clock::now();
        const size_t n_states = fwd_adj.size();
        if (source == 0 || target == 0 || source > n_states || target > n_states) return st;
        H.ensure(source);
        if (H.count(source) == 0) return st;

        struct Entry {
            size_t f1, f2, g1, g2;
            uint32_t id, h_idx;
            bool operator>(const Entry& o) const noexcept {
                if (f1 != o.f1) return f1 > o.f1;
                return f2 > o.f2;
            }
        };

        LocalFront2D closed;
        closed.init(n_states, H.may_have_multi());
        std::vector<uint8_t> seen(n_states + 1, 0);

        std::vector<Entry> heap;
        heap.reserve(1 << 14);
        std::priority_queue<Entry, std::vector<Entry>, std::greater<Entry>> open(std::greater<Entry>{}, std::move(heap));

        // Root uses f={0,0}, h_idx=0 to match L_NAMOA_DR_MVH / FAST3 exact trajectory.
        open.push({0, 0, 0, 0, static_cast<uint32_t>(source), 0});
        seen[source] = 1;
        st.visited_states = 1;
        st.sum_k_visited = H.count(source);

        size_t iter = 0;
        while (!open.empty()) {
            if (time_limit_s > 0 && (++iter & 1023u) == 0u) {
                const double elapsed_s = std::chrono::duration<double>(std::chrono::steady_clock::now() - t0).count();
                if (elapsed_s >= static_cast<double>(time_limit_s)) {
                    st.timeout = true;
                    break;
                }
            }

            const Entry x = open.top();
            open.pop();
            ++st.generations;

            const size_t ub2 = closed.min_g2[target];
            ++st.cmpchk;
            if (x.f2 >= ub2) {
                const size_t r = choose_h_2d(H, x.id, x.g2, static_cast<size_t>(x.h_idx) + 1, ub2, st.cmp_chooseh);
                if (r < H.count(x.id)) {
                    open.push({x.g1 + H.h1_at(x.id, r), x.g2 + H.h2_at(x.id, r), x.g1, x.g2, x.id, static_cast<uint32_t>(r)});
                    ++st.reinsertions;
                }
                continue;
            }

            const auto loc = closed.check(x.id, x.g1, x.g2, st.cmpchk, st.cmp_full);
            if (loc != LocalFront2D::NONE) {
                if (loc == LocalFront2D::RESIDUE_FULL) ++st.bad_fb;
                continue;
            }
            if (x.g2 >= closed.min_g2[x.id]) ++st.good_fb;

            closed.update(x.id, x.g1, x.g2, st.cmpupd);
            ++st.expansions;

            if (x.id == target) {
                st.solutions.push_back({x.g1, x.g2});
                continue;
            }

            for (const auto& e : fwd_adj[x.id]) {
                const uint32_t nid = static_cast<uint32_t>(e.target);
                if (!H.is_reachable(nid)) continue;

                const size_t ng1 = x.g1 + e.cost[0];
                const size_t ng2 = x.g2 + e.cost[1];
                const auto nloc = closed.check(nid, ng1, ng2, st.cmpchk, st.cmp_full);
                if (nloc != LocalFront2D::NONE) {
                    if (nloc == LocalFront2D::RESIDUE_FULL) ++st.bad_fb;
                    continue;
                }
                if (ng2 >= closed.min_g2[nid]) ++st.good_fb;

                H.ensure(nid);
                const size_t k_nid = H.count(nid);
                if (k_nid == 0) continue;
                const size_t cur_ub2 = closed.min_g2[target];
                const size_t r = choose_h_2d(H, nid, ng2, 0, cur_ub2, st.cmp_chooseh);
                if (r >= k_nid) continue;

                if (!seen[nid]) {
                    seen[nid] = 1;
                    ++st.visited_states;
                    st.sum_k_visited += k_nid;
                }
                open.push({ng1 + H.h1_at(nid, r), ng2 + H.h2_at(nid, r), ng1, ng2, nid, static_cast<uint32_t>(r)});
            }
        }

        st.search_time_ms = std::chrono::duration<double, std::milli>(std::chrono::steady_clock::now() - t0).count();
        return st;
    }

    static SolverStats solve(const AdjacencyMatrix& fwd_adj,
                             size_t source,
                             size_t target,
                             const FlatMVH2D& H,
                             unsigned int time_limit_s) {
        return solve_with(fwd_adj, source, target, H, time_limit_s);
    }
};

}  // namespace fast_mvh

#endif  // FAST_MVH_BOA_MVH_H
