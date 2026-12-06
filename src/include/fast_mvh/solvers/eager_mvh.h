#ifndef FAST_MVH_EAGER_MVH_H
#define FAST_MVH_EAGER_MVH_H

// Fast Contiguous Eager MVH solver (Eager_NAMOA_DR_MVH_Fast<D>) for D = 2..6:
//  - Stores OPEN entries flat (no shared_ptr/vector heap churn).
//  - Maintains exact per-state closed Pareto frontiers:
//      * D == 2 : LocalFront2D (O(1) fast path + sparse 2D residue staircase)
//      * D >= 3 : fast_mvh::HybridFrontier<D> + FallbackIndex<D> (exact D-dim witness + fallback)
//  - Performs full D-dimensional target dominance pruning (safe under arbitrary admissible,
//    possibly inconsistent MVHs such as K-capped APEX and DH heuristics).

#include "data_structures/adjacency_matrix.h"
#include "definitions.h"
#include "fast_mvh/kdtree/fallback_index.h"
#include "fast_mvh/kdtree/hybrid_frontier.h"
#include "fast_mvh/solvers/boa_mvh.h"

#include <chrono>
#include <cstdint>
#include <cstring>
#include <queue>
#include <vector>

namespace fast_mvh {

template <int D>
class Eager_NAMOA_DR_MVH_Fast {
    static_assert(D >= 2 && D <= 8, "Supported dimensions: 2..8");

public:
    static SolverStats solve(const AdjacencyMatrix& fwd_adj,
                             size_t source,
                             size_t target,
                             const MultiValuedHeuristic& H,
                             unsigned int time_limit_s) {
        SolverStats st;
        const auto t0 = std::chrono::steady_clock::now();
        const size_t n_states = fwd_adj.size();
        if (source == 0 || target == 0 || source > n_states || target > n_states) return st;
        if (source >= H.size() || H[source].empty()) return st;

        struct Entry {
            size_t f[D];
            size_t g[D];
            uint32_t id;
            uint32_t h_idx;
        };
        struct Cmp {
            bool operator()(const Entry& a, const Entry& b) const noexcept {
                for (int k = 0; k < D; ++k) {
                    if (a.f[k] != b.f[k]) return a.f[k] > b.f[k];
                }
                return false;
            }
        };

        std::vector<Entry> heap;
        heap.reserve(1 << 14);
        std::priority_queue<Entry, std::vector<Entry>, Cmp> open(Cmp{}, std::move(heap));

        std::vector<uint8_t> seen(n_states + 1, 0);
        seen[source] = 1;
        st.visited_states = 1;
        st.sum_k_visited = H[source].size();

        if constexpr (D == 2) {
            LocalFront2D shared_closed;
            shared_closed.init(n_states);

            for (size_t i = 0; i < H[source].size(); ++i) {
                Entry e{};
                e.f[0] = H[source][i][0];
                e.f[1] = H[source][i][1];
                e.id = static_cast<uint32_t>(source);
                e.h_idx = static_cast<uint32_t>(i);
                open.push(e);
            }

            size_t iter = 0;
            while (!open.empty()) {
                if (time_limit_s > 0 && (++iter & 1023u) == 0u) {
                    if (std::chrono::duration<double>(std::chrono::steady_clock::now() - t0).count() >= static_cast<double>(time_limit_s)) {
                        st.timeout = true;
                        break;
                    }
                }
                const Entry x = open.top();
                open.pop();
                ++st.generations;

                // Exact 2D target bound check (sound for non-monotonic f0 from inconsistent MVH).
                const auto tloc = shared_closed.check(
                    static_cast<uint32_t>(target), x.f[0], x.f[1], st.cmp_chooseh, st.cmp_full);
                if (tloc != LocalFront2D::NONE) {
                    if (tloc == LocalFront2D::RESIDUE_FULL) ++st.bad_fb;
                    continue;
                }

                const auto sloc = shared_closed.check(x.id, x.g[0], x.g[1], st.cmpchk, st.cmp_full);
                if (sloc != LocalFront2D::NONE) {
                    if (sloc == LocalFront2D::RESIDUE_FULL) ++st.bad_fb;
                    continue;
                }
                if (x.g[1] >= shared_closed.min_g2[x.id]) ++st.good_fb;

                shared_closed.update(x.id, x.g[0], x.g[1], st.cmpupd);
                ++st.expansions;

                if (x.id == target) {
                    st.solutions.push_back({x.g[0], x.g[1]});
                    continue;
                }

                for (const auto& e : fwd_adj[x.id]) {
                    const uint32_t nid = static_cast<uint32_t>(e.target);
                    if (nid >= H.size() || H[nid].empty()) continue;
                    const size_t ng0 = x.g[0] + e.cost[0];
                    const size_t ng1 = x.g[1] + e.cost[1];

                    const auto nloc = shared_closed.check(nid, ng0, ng1, st.cmpchk, st.cmp_full);
                    if (nloc != LocalFront2D::NONE) {
                        if (nloc == LocalFront2D::RESIDUE_FULL) ++st.bad_fb;
                        continue;
                    }
                    if (ng1 >= shared_closed.min_g2[nid]) ++st.good_fb;

                    const auto& nhs = H[nid];
                    if (!seen[nid]) {
                        seen[nid] = 1;
                        ++st.visited_states;
                        st.sum_k_visited += nhs.size();
                    }

                    for (size_t i = 0; i < nhs.size(); ++i) {
                        const size_t nf0 = ng0 + nhs[i][0];
                        const size_t nf1 = ng1 + nhs[i][1];
                        const auto ntloc = shared_closed.check(
                            static_cast<uint32_t>(target), nf0, nf1, st.cmp_chooseh, st.cmp_full);
                        if (ntloc != LocalFront2D::NONE) {
                            if (ntloc == LocalFront2D::RESIDUE_FULL) ++st.bad_fb;
                            continue;
                        }

                        Entry ne;
                        ne.g[0] = ng0;
                        ne.g[1] = ng1;
                        ne.f[0] = nf0;
                        ne.f[1] = nf1;
                        ne.id = nid;
                        ne.h_idx = static_cast<uint32_t>(i);
                        open.push(ne);
                    }
                }
            }
        } else {
            // D >= 3: Exact HybridFrontier<D> + FallbackIndex<D> per state (and target pruning).
            PromotionPolicy pol{8, 64, 1};
            std::vector<HybridFrontier<D>> shared_front(n_states + 1, HybridFrontier<D>(pol));
            std::vector<FallbackIndex<D>> shared_fb(n_states + 1);

            auto shared_dom = [&](uint32_t id, const size_t* q, uint64_t& cmp_counter) -> bool {
                const auto w = shared_front[id].witness(q, cmp_counter);
                if (w == HybridFrontier<D>::NONE) return false;
                if (w == HybridFrontier<D>::FULL) return true;
                if (shared_fb[id].contains_dominator(q, 64, st.cmp_full)) {
                    ++st.bad_fb;
                    return true;
                }
                ++st.good_fb;
                return false;
            };

            for (size_t i = 0; i < H[source].size(); ++i) {
                Entry e{};
                for (int k = 0; k < D; ++k) e.f[k] = H[source][i][k];
                e.id = static_cast<uint32_t>(source);
                e.h_idx = static_cast<uint32_t>(i);
                open.push(e);
            }

            const uint32_t tid = static_cast<uint32_t>(target);
            size_t iter = 0;
            while (!open.empty()) {
                if (time_limit_s > 0 && (++iter & 1023u) == 0u) {
                    if (std::chrono::duration<double>(std::chrono::steady_clock::now() - t0).count() >= static_cast<double>(time_limit_s)) {
                        st.timeout = true;
                        break;
                    }
                }
                const Entry x = open.top();
                open.pop();
                ++st.generations;

                if (shared_dom(tid, x.f, st.cmp_chooseh)) continue;
                if (shared_dom(x.id, x.g, st.cmpchk)) continue;

                {
                    const size_t g0 = x.g[0];
                    auto& R = shared_fb[x.id];
                    shared_front[x.id].update(x.g, st.cmpupd, [&](const size_t* p) {
                        if (g0 > p[0]) R.insert(p);
                    });
                }
                ++st.expansions;

                if (x.id == target) {
                    st.solutions.emplace_back(x.g, x.g + D);
                    continue;
                }

                for (const auto& e : fwd_adj[x.id]) {
                    const uint32_t nid = static_cast<uint32_t>(e.target);
                    if (nid >= H.size() || H[nid].empty()) continue;

                    size_t ng[D];
                    for (int k = 0; k < D; ++k) ng[k] = x.g[k] + e.cost[k];
                    if (shared_dom(nid, ng, st.cmpchk)) continue;

                    const auto& nhs = H[nid];
                    if (!seen[nid]) {
                        seen[nid] = 1;
                        ++st.visited_states;
                        st.sum_k_visited += nhs.size();
                    }

                    size_t nf[D];
                    for (size_t i = 0; i < nhs.size(); ++i) {
                        for (int k = 0; k < D; ++k) nf[k] = ng[k] + nhs[i][k];
                        if (shared_dom(tid, nf, st.cmp_chooseh)) continue;

                        Entry ne;
                        std::memcpy(ne.f, nf, sizeof(nf));
                        std::memcpy(ne.g, ng, sizeof(ng));
                        ne.id = nid;
                        ne.h_idx = static_cast<uint32_t>(i);
                        open.push(ne);
                    }
                }
            }
        }

        st.search_time_ms = std::chrono::duration<double, std::milli>(std::chrono::steady_clock::now() - t0).count();
        return st;
    }
};

}  // namespace fast_mvh

#endif  // FAST_MVH_EAGER_MVH_H
