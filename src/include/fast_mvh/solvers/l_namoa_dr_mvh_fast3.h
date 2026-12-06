#ifndef L_NAMOA_DR_MVH_FAST3_H
#define L_NAMOA_DR_MVH_FAST3_H

// Hybrid integration layer (Maya + Shahaf + Roi) for L-NAMOA*dr-mvh.
// Same OPEN (NodePtr + CompareNodeByFValue), same push/pop sequence and same predicates as
// Maya's L_NAMOA_DR_MVH, hence identical expansions and bit-identical Pareto fronts.
//
// Integration decisions (all measured, see benchmarks/runs/<ts>/REPORT.md):
//  * G_cl^Tr(s) and T = G_cl^Tr(goal): fast_mvh::HybridFrontier (flat -> K-d tree on measured scan cost).
//  * LOCALDOMCHECK: witness query -> a full-D witness settles "dominated" without the fallback scan.
//  * Fallback (witness == TR_ONLY): instead of scanning all of G_cl(s), query only
//      R(s) = { p evicted from G_cl^Tr(s) by an expanded g with g[0] > p[0] }
//    in a lazy Bentley-Saxe K-d forest (fast_mvh::FallbackIndex). Exact: every expanded g enters
//    G_cl^Tr(s), so G_cl(s) = live U evicted; TR_ONLY means no live point fully dominates q; a point
//    evicted by g with g[0] <= p[0] is fully dominated by g, so following evictors from any full
//    dominator of q ends at a live point (impossible) or at a point of R(s).
//  * Generation: LOCALDOMCHECK before CHOOSEH (both are side-effect-free predicates, so the
//    conjunction and therefore the pushed node are unchanged; CHOOSEH is skipped for locally
//    dominated successors).
//  * CHOOSEH: fast_mvh::HeuristicIndex (contiguous Tr(H(s)), redundancy pointers, Roi tree only
//    for |H(s)| >= heuristic_tree_min).

#include "data_structures/adjacency_matrix.h"
#include "definitions.h"
#include "solvers/abstract_solver.h"
#include "fast_mvh/heuristic_index.h"
#include "fast_mvh/kdtree/hybrid_frontier.h"

#include <functional>
#include <iostream>
#include <limits>
#include <memory_resource>
#include <string>
#include <vector>

class L_NAMOA_DR_MVH_FAST3 : public AbstractSolver {
public:
    // Tunables (defaults from the empirical study).
    fast_mvh::PromotionPolicy promotion{};   // min_size = 8, mean_scan = 64
    size_t heuristic_tree_min = std::numeric_limits<size_t>::max();  // Roi tree off by default
    size_t heuristic_leaf_size = 8;
    uint64_t heuristic_promote_probes = 0;  // 0 = eager build, >0 = lazy HKDT promotion
    bool use_chooseh_witness = false;       // O(1) last-dominator witness short-circuit

    size_t fallback_buffer = 64;  // unindexed R(s) points scanned linearly before building a K-d block

    // Instrumentation.
    uint64_t cmpchk = 0;       // point comparisons in local/global dominance queries
    uint64_t cmpupd = 0;       // point comparisons in frontier updates
    uint64_t cmp_chooseh = 0;  // point comparisons in CHOOSEH target queries
    uint64_t cmp_full = 0;     // point comparisons in full-D fallback scans
    size_t num_reinsertion = 0, num_full_dominance_check = 0, num_good_fallback = 0, num_bad_fallback = 0;
    size_t num_chooseh = 0, num_frontier_trees = 0, num_heuristic_trees = 0, num_redundant_heuristics = 0;
    uint64_t num_htree_nodes = 0;
    uint64_t num_fallback_indexed = 0;  // total |R(s)| over all states

    L_NAMOA_DR_MVH_FAST3(const AdjacencyMatrix& adj_matrix, const EPS& eps) : AbstractSolver(adj_matrix, eps) {}

    std::string get_solver_name() override { return "L_NAMOA_DR_MVH_FAST3"; }

    void init_search() override {
        AbstractSolver::init_search();
        cmpchk = cmpupd = cmp_chooseh = cmp_full = 0;
        num_reinsertion = num_full_dominance_check = num_good_fallback = num_bad_fallback = 0;
        num_chooseh = num_frontier_trees = num_heuristic_trees = num_redundant_heuristics = 0;
        num_htree_nodes = 0;
        num_fallback_indexed = 0;
    }

    void operator()(const size_t& source, const size_t& target, const MultiValuedHeuristic& heuristic,
                    SolutionSet& solutions, unsigned int time_limit = 0,
                    const std::string& solutions_file = "", const std::string& stats_file = "");

    using LazyGetter = std::function<const std::vector<std::vector<size_t>>& (size_t)>;
    void solve_lazy(const size_t& source, const size_t& target, const LazyGetter& get_h,
                    SolutionSet& solutions, unsigned int time_limit = 0);

    void operator()(const size_t&, const size_t&, const Heuristic&, SolutionSet&, unsigned) override {
        std::cout << "Single-valued heuristic not supported in MVH solver." << std::endl;
    }

    // Node pool must outlive every NodePtr handed out through `solutions`.
    std::pmr::unsynchronized_pool_resource node_pool;
    const std::vector<size_t> zero_cost_ = std::vector<size_t>(8, 0);  // Node::c is a reference

private:
    template <int D, typename GetH>
    void run_impl(size_t source, size_t target, GetH&& get_h, SolutionSet& solutions,
                  unsigned int time_limit);
};

#endif  // L_NAMOA_DR_MVH_FAST3_H
