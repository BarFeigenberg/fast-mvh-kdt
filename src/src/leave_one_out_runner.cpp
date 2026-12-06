#include <iostream>
#include <vector>
#include <string>
#include <fstream>
#include <algorithm>
#include <cstdint>
#include <limits>
#include <chrono>
#include <queue>
#include <cstring>

#include <boost/program_options.hpp>

#include "parser.h"
#include "parsers/multi_valued_heuristic_parser.h"
#include "multivalued_heuristic/apex_mvh.h"
#include "multivalued_heuristic/l_namoa_dr_mvh.h"
#include "fast_mvh/kdtree/hybrid_frontier.h"
#include "fast_mvh/kdtree/ablation_fallback_index.h"
#include "fast_mvh/heuristic_index.h"

namespace po = boost::program_options;

struct SolverConfig {
    std::string mode = "FAST_MVH_FULL";
    bool local_kdt_enabled = true;
    bool goal_kdt_enabled = true;
    bool fallback_forest_enabled = true;
    bool residue_filtering_enabled = true;
    bool witness_bypass_enabled = true;
    bool local_first_enabled = true;
    bool heuristic_caching_enabled = true;
    bool heuristic_kdt_enabled = false;
    size_t leaf_size = 8;
    size_t goal_leaf_size = 1;
    size_t local_leaf_size = 1;
    size_t fb_leaf_size = 8;
    size_t h_leaf_size = 8;
};

template <int D>
void run_solver(const AdjacencyMatrix& adj_matrix, const MultiValuedHeuristic& heuristic,
                size_t source, size_t target, const SolverConfig& cfg,
                unsigned int time_limit, const std::string& sol_out) {
    using Frontier = fast_mvh::HybridFrontier<D>;
    const size_t n_states = adj_matrix.size() + 1;

    fast_mvh::PromotionPolicy pol_local_active{8, 64, cfg.local_leaf_size};
    fast_mvh::PromotionPolicy pol_goal_active{8, 64, cfg.goal_leaf_size};
    fast_mvh::PromotionPolicy pol_never{8, std::numeric_limits<uint64_t>::max(), 1};

    std::vector<Frontier> front(n_states, Frontier(cfg.local_kdt_enabled ? pol_local_active : pol_never));
    front[target] = Frontier(cfg.goal_kdt_enabled ? pol_goal_active : pol_never);

    std::vector<fast_mvh::AblationFallbackIndex<D>> fb(n_states, fast_mvh::AblationFallbackIndex<D>(cfg.fb_leaf_size));
    std::vector<fast_mvh::HeuristicIndex<D>> hidx(heuristic.size());

    uint64_t cmpchk = 0, cmpupd = 0, cmp_chooseh = 0, cmp_full = 0;
    uint64_t num_generation = 0, num_expansion = 0, num_reinsertion = 0;
    uint64_t num_full_dominance_check = 0, num_good_fallback = 0, num_bad_fallback = 0;
    uint64_t num_fallback_indexed = 0, num_chooseh = 0, num_htree_nodes = 0;

    Frontier& T = front[target];
    auto domT = [&](const size_t* q) { return T.dominated_tr(q, cmp_chooseh); };

    static constexpr int P = D - 1;
    auto chooseh = [&](size_t s, const size_t* g, size_t start, bool prev_refuted) -> size_t {
        ++num_chooseh;
        const auto& Hs = heuristic[s];
        if (start >= Hs.size()) return Hs.size();
        if (T.size() == 0) return start;

        if (cfg.heuristic_caching_enabled || cfg.heuristic_kdt_enabled) {
            auto& ix = hidx[s];
            if (!ix.loaded()) {
                size_t h_min = cfg.heuristic_kdt_enabled ? 2 : std::numeric_limits<size_t>::max();
                ix.build(Hs, h_min, cfg.h_leaf_size);
            }
            return ix.choose(g, start, prev_refuted, domT, num_htree_nodes);
        } else {
            // Uncached linear scan over Hs
            size_t q[D]; q[0] = 0;
            for (size_t i = start; i < Hs.size(); ++i) {
                for (int k = 0; k < P; ++k) q[k + 1] = g[k + 1] + Hs[i][k + 1];
                if (!domT(q)) return i;
            }
            return Hs.size();
        }
    };

    auto local_check = [&](const size_t* g, size_t id) -> bool {
        if (cfg.witness_bypass_enabled) {
            const auto w = front[id].witness(g, cmpchk);
            if (w == Frontier::NONE) return false;
            if (w == Frontier::FULL) return true;
        } else {
            // Maya's exact 2-step check:
            // 1. Is there any truncated dominator in F(s)?
            if (!front[id].dominated_tr(g, cmpchk)) return false;
            // 2. Does g[0] >= max_{p in F(s)} p[0]?
            if (front[id].max_g0() <= g[0]) return true;
        }

        ++num_full_dominance_check;
        bool dom = false;
        if (cfg.fallback_forest_enabled) {
            dom = fb[id].contains_dominator_forest(g, 64, cmp_full);
        } else {
            dom = fb[id].contains_dominator_linear(g, cmp_full);
        }

        if (dom) {
            ++num_bad_fallback;
            return true;
        }
        ++num_good_fallback;
        return false;
    };

    struct Rec { size_t g[D]; uint32_t id, parent, h_idx; };
    struct Entry {
        size_t f[D];
        uint32_t rec;
        uint32_t h_idx;
    };
    struct Cmp {
        bool operator()(const Entry& a, const Entry& b) const {
            for (int k = 0; k < D; ++k) if (a.f[k] != b.f[k]) return a.f[k] > b.f[k];
            return false;
        }
    };
    constexpr uint32_t NO_PARENT = UINT32_MAX;
    std::vector<Rec> recs;
    recs.reserve(1 << 16);
    std::vector<Entry> heap;
    heap.reserve(1 << 16);
    std::priority_queue<Entry, std::vector<Entry>, Cmp> open(Cmp{}, std::move(heap));
    std::vector<uint32_t> sol_recs;

    auto push = [&](uint32_t rec, size_t r) {
        Entry e;
        const auto& h = heuristic[recs[rec].id][r];
        for (int k = 0; k < D; ++k) e.f[k] = recs[rec].g[k] + h[k];
        e.rec = rec;
        e.h_idx = static_cast<uint32_t>(r);
        open.push(e);
    };

    {
        Rec r0{};
        r0.id = static_cast<uint32_t>(source); r0.parent = NO_PARENT; r0.h_idx = 0;
        recs.push_back(r0);
        Entry e{};
        e.rec = 0; e.h_idx = 0;
        open.push(e);
    }

    auto start_time = std::chrono::high_resolution_clock::now();
    bool time_limit_reached = false;

    while (!open.empty()) {
        if (time_limit > 0) {
            auto now = std::chrono::high_resolution_clock::now();
            if (std::chrono::duration<double>(now - start_time).count() >= time_limit) {
                time_limit_reached = true;
                break;
            }
        }
        const Entry top = open.top();
        open.pop();
        ++num_generation;
        const uint32_t ri = top.rec;
        const size_t id = recs[ri].id;

        if (T.dominated_tr(top.f, cmpchk)) {
            const size_t r = chooseh(id, recs[ri].g, top.h_idx + 1, true);
            if (r >= heuristic[id].size()) continue;
            push(ri, r);
            ++num_reinsertion;
            continue;
        }
        if (local_check(recs[ri].g, id)) continue;

        if (cfg.residue_filtering_enabled) {
            const size_t g0 = recs[ri].g[0];
            auto& R = fb[id];
            front[id].update(recs[ri].g, cmpupd, [&](const size_t* p) {
                if (g0 > p[0]) { R.insert(p); ++num_fallback_indexed; }
            });
        } else {
            fb[id].insert(recs[ri].g);
            ++num_fallback_indexed;
            front[id].update(recs[ri].g, cmpupd);
        }
        ++num_expansion;

        if (id == target) {
            sol_recs.push_back(ri);
            continue;
        }
        for (const auto& e : adj_matrix[id]) {
            size_t ng[D];
            for (int i = 0; i < D; ++i) ng[i] = recs[ri].g[i] + e.cost[i];

            if (cfg.local_first_enabled) {
                if (local_check(ng, e.target)) continue;
                const size_t r = chooseh(e.target, ng, 0, false);
                if (r >= heuristic[e.target].size()) continue;
                Rec nr;
                std::memcpy(nr.g, ng, sizeof(ng));
                nr.id = static_cast<uint32_t>(e.target); nr.parent = ri; nr.h_idx = static_cast<uint32_t>(r);
                recs.push_back(nr);
                push(static_cast<uint32_t>(recs.size() - 1), r);
            } else {
                const size_t r = chooseh(e.target, ng, 0, false);
                if (r >= heuristic[e.target].size()) continue;
                if (local_check(ng, e.target)) continue;
                Rec nr;
                std::memcpy(nr.g, ng, sizeof(ng));
                nr.id = static_cast<uint32_t>(e.target); nr.parent = ri; nr.h_idx = static_cast<uint32_t>(r);
                recs.push_back(nr);
                push(static_cast<uint32_t>(recs.size() - 1), r);
            }
        }
    }

    auto end_time = std::chrono::high_resolution_clock::now();
    double runtime_s = std::chrono::duration<double>(end_time - start_time).count();

    size_t num_local_trees = 0;
    for (size_t s = 0; s < n_states; ++s) {
        if (s != target && front[s].is_tree()) ++num_local_trees;
    }
    bool goal_is_tree = front[target].is_tree();

    std::cout << "mode=" << cfg.mode
              << "\tsource=" << source << "\ttarget=" << target
              << "\tnum_solutions=" << sol_recs.size()
              << "\tnum_expansion=" << num_expansion
              << "\tnum_generation=" << num_generation
              << "\tnum_reinsertion=" << num_reinsertion
              << "\truntime_s=" << runtime_s
              << "\ttime_limit_reached=" << time_limit_reached
              << "\tcmpchk=" << cmpchk
              << "\tcmpupd=" << cmpupd
              << "\tcmp_chooseh=" << cmp_chooseh
              << "\tcmp_full=" << cmp_full
              << "\tnum_full_dominance_check=" << num_full_dominance_check
              << "\tnum_good_fallback=" << num_good_fallback
              << "\tnum_bad_fallback=" << num_bad_fallback
              << "\tnum_fallback_indexed=" << num_fallback_indexed
              << "\tnum_local_trees=" << num_local_trees
              << "\tgoal_is_tree=" << goal_is_tree
              << "\tnum_htree_nodes=" << num_htree_nodes
              << "\n";

    if (!sol_out.empty()) {
        std::ofstream out(sol_out);
        for (uint32_t ri : sol_recs) {
            for (int k = 0; k < D; ++k) {
                if (k > 0) out << " ";
                out << recs[ri].g[k];
            }
            out << "\n";
        }
    }
}

void run_oracle_baseline(const AdjacencyMatrix& adj_matrix, const MultiValuedHeuristic& heuristic,
                         size_t source, size_t target, const EPS& eps,
                         unsigned int time_limit, const std::string& sol_out) {
    L_NAMOA_DR_MVH cfs(adj_matrix, eps);
    SolutionSet solutions;
    auto t0 = std::chrono::high_resolution_clock::now();
    cfs(source, target, heuristic, solutions, time_limit, sol_out, "");
    auto t1 = std::chrono::high_resolution_clock::now();
    double runtime_s = std::chrono::duration<double>(t1 - t0).count();

    std::cout << "mode=ORACLE_BASELINE"
              << "\tsource=" << source << "\ttarget=" << target
              << "\tnum_solutions=" << solutions.size()
              << "\tnum_expansion=" << cfs.num_expansion
              << "\tnum_generation=" << cfs.num_generation
              << "\tnum_reinsertion=" << cfs.num_reinsertion
              << "\truntime_s=" << runtime_s
              << "\ttime_limit_reached=" << cfs.time_limit_reached
              << "\tcmpchk=" << cfs.num_dr_dominance_check
              << "\tcmpupd=0"
              << "\tcmp_chooseh=" << cfs.num_global_dominance_check
              << "\tcmp_full=" << cfs.num_full_dominance_check
              << "\tnum_full_dominance_check=" << cfs.num_full_dominance_check
              << "\tnum_good_fallback=" << cfs.num_good_fallback
              << "\tnum_bad_fallback=" << cfs.num_bad_fallback
              << "\tnum_fallback_indexed=0"
              << "\tnum_local_trees=0"
              << "\tgoal_is_tree=0"
              << "\tnum_htree_nodes=0"
              << "\n";
}

int main(int argc, char** argv) {
    try {
        po::options_description desc("Allowed options");
        desc.add_options()
            ("help,h", "Produce help message")
            ("map,m", po::value<std::string>()->required(), "Directory for edge weights files")
            ("start,s", po::value<int>()->required(), "Start location")
            ("goal,g", po::value<int>()->required(), "Goal location")
            ("objectives", po::value<std::vector<int>>()->multitoken()->default_value(std::vector<int>{}, ""), "0-based indices of objectives to load")
            ("mvh", po::value<std::string>()->default_value(""), "Directory for multi valued heuristic file")
            ("mode", po::value<std::string>()->default_value("FAST_MVH_FULL"), "Solver mode preset or CUSTOM")
            ("sol-out", po::value<std::string>()->default_value(""), "File to output solutions")
            ("cutoffTime,t", po::value<unsigned int>()->default_value(0), "Cutoff time in seconds (0 = no limit)")
            ("leaf-size", po::value<size_t>()->default_value(0), "Override leaf size for all enabled K-d trees (0 = use defaults)")
            ("goal-leaf", po::value<size_t>()->default_value(1), "Leaf size for Goal Frontier KDT")
            ("local-leaf", po::value<size_t>()->default_value(1), "Leaf size for Local Frontier KDT")
            ("fb-leaf", po::value<size_t>()->default_value(8), "Leaf size for Fallback KDT")
            ("h-leaf", po::value<size_t>()->default_value(8), "Leaf size for Heuristic KDT");

        po::variables_map vm;
        po::store(po::parse_command_line(argc, argv, desc), vm);
        if (vm.count("help")) { std::cout << desc << "\n"; return 0; }
        po::notify(vm);

        std::string map_dir = vm["map"].as<std::string>();
        int start = vm["start"].as<int>();
        int goal = vm["goal"].as<int>();
        std::string mvh_path = vm["mvh"].as<std::string>();
        std::string mode_str = vm["mode"].as<std::string>();
        std::string sol_out = vm["sol-out"].as<std::string>();
        unsigned int timeout = vm["cutoffTime"].as<unsigned int>();

        std::vector<int> obj_raw = vm["objectives"].as<std::vector<int>>();
        std::vector<size_t> objectives(obj_raw.begin(), obj_raw.end());

        AdjacencyMatrix adj_matrix = Parser(map_dir, objectives).default_graph();
        MultiValuedHeuristic mvh = {};
        if (!mvh_path.empty()) {
            mvh = MVHParser::parse_heuristic(mvh_path);
        }
        EPS eps(adj_matrix.num_of_objectives, 0.0);
        if (mvh.empty()) {
            auto apex_mvh_builder = APEX_MVH(adj_matrix, eps);
            mvh = apex_mvh_builder(goal, "");
        }

        if (mode_str == "ORACLE_BASELINE") {
            run_oracle_baseline(adj_matrix, mvh, start, goal, eps, timeout, sol_out);
            return 0;
        }

        SolverConfig cfg;
        cfg.mode = mode_str;
        cfg.goal_leaf_size = vm["goal-leaf"].as<size_t>();
        cfg.local_leaf_size = vm["local-leaf"].as<size_t>();
        cfg.fb_leaf_size = vm["fb-leaf"].as<size_t>();
        cfg.h_leaf_size = vm["h-leaf"].as<size_t>();
        size_t override_leaf = vm["leaf-size"].as<size_t>();
        if (override_leaf > 0) {
            cfg.goal_leaf_size = override_leaf;
            cfg.local_leaf_size = override_leaf;
            cfg.fb_leaf_size = override_leaf;
            cfg.h_leaf_size = override_leaf;
        }

        if (mode_str == "FAST_MVH_FULL") {
            // default: all true except heuristic_kdt_enabled = false
        } else if (mode_str == "FAST_MVH_WITH_HKDT") {
            cfg.heuristic_kdt_enabled = true;
        } else if (mode_str == "WO_FALLBACK_FOREST") {
            cfg.fallback_forest_enabled = false;
        } else if (mode_str == "WO_RESIDUE_FILTERING") {
            cfg.residue_filtering_enabled = false;
        } else if (mode_str == "WO_GOAL_KDT") {
            cfg.goal_kdt_enabled = false;
        } else if (mode_str == "WO_LOCAL_KDT") {
            cfg.local_kdt_enabled = false;
        } else if (mode_str == "WO_WITNESS_BYPASS") {
            cfg.witness_bypass_enabled = false;
        } else if (mode_str == "WO_LOCAL_FIRST") {
            cfg.local_first_enabled = false;
        } else if (mode_str == "WO_HEURISTIC_CACHING") {
            cfg.heuristic_caching_enabled = false;
        } else if (mode_str == "MAYA_BASELINE" || mode_str == "CONTIGUOUS_BASELINE") {
            cfg.local_kdt_enabled = false;
            cfg.goal_kdt_enabled = false;
            cfg.fallback_forest_enabled = false;
            cfg.residue_filtering_enabled = false;
            cfg.witness_bypass_enabled = false;
            cfg.local_first_enabled = false;
            cfg.heuristic_caching_enabled = false;
            cfg.heuristic_kdt_enabled = false;
        } else if (mode_str == "ONLY_GOAL_KDT") {
            cfg.local_kdt_enabled = false;
            cfg.goal_kdt_enabled = true;
            cfg.fallback_forest_enabled = false;
            cfg.residue_filtering_enabled = false;
            cfg.witness_bypass_enabled = false;
            cfg.local_first_enabled = false;
            cfg.heuristic_caching_enabled = false;
            cfg.heuristic_kdt_enabled = false;
        } else if (mode_str == "ONLY_LOCAL_KDT") {
            cfg.local_kdt_enabled = true;
            cfg.goal_kdt_enabled = false;
            cfg.fallback_forest_enabled = false;
            cfg.residue_filtering_enabled = false;
            cfg.witness_bypass_enabled = false;
            cfg.local_first_enabled = false;
            cfg.heuristic_caching_enabled = false;
            cfg.heuristic_kdt_enabled = false;
        } else if (mode_str == "ONLY_FB_KDT") {
            cfg.local_kdt_enabled = false;
            cfg.goal_kdt_enabled = false;
            cfg.fallback_forest_enabled = true;
            cfg.residue_filtering_enabled = false;
            cfg.witness_bypass_enabled = false;
            cfg.local_first_enabled = false;
            cfg.heuristic_caching_enabled = false;
            cfg.heuristic_kdt_enabled = false;
        } else if (mode_str == "ONLY_H_KDT") {
            cfg.local_kdt_enabled = false;
            cfg.goal_kdt_enabled = false;
            cfg.fallback_forest_enabled = false;
            cfg.residue_filtering_enabled = false;
            cfg.witness_bypass_enabled = false;
            cfg.local_first_enabled = false;
            cfg.heuristic_caching_enabled = false;
            cfg.heuristic_kdt_enabled = true;
        } else if (mode_str == "KDT_GOAL_LOCAL") {
            cfg.local_kdt_enabled = true;
            cfg.goal_kdt_enabled = true;
            cfg.fallback_forest_enabled = false;
            cfg.residue_filtering_enabled = false;
            cfg.witness_bypass_enabled = false;
            cfg.local_first_enabled = false;
            cfg.heuristic_caching_enabled = false;
            cfg.heuristic_kdt_enabled = false;
        } else if (mode_str == "KDT_3_NO_RESIDUE") {
            cfg.local_kdt_enabled = true;
            cfg.goal_kdt_enabled = true;
            cfg.fallback_forest_enabled = true;
            cfg.residue_filtering_enabled = false;
            cfg.witness_bypass_enabled = false;
            cfg.local_first_enabled = false;
            cfg.heuristic_caching_enabled = false;
            cfg.heuristic_kdt_enabled = false;
        } else if (mode_str == "KDT_4_NO_RESIDUE") {
            cfg.local_kdt_enabled = true;
            cfg.goal_kdt_enabled = true;
            cfg.fallback_forest_enabled = true;
            cfg.residue_filtering_enabled = false;
            cfg.witness_bypass_enabled = false;
            cfg.local_first_enabled = false;
            cfg.heuristic_caching_enabled = false;
            cfg.heuristic_kdt_enabled = true;
        } else if (mode_str == "FAST_NO_RESIDUE") {
            cfg.local_kdt_enabled = true;
            cfg.goal_kdt_enabled = true;
            cfg.fallback_forest_enabled = true;
            cfg.residue_filtering_enabled = false;
            cfg.witness_bypass_enabled = true;
            cfg.local_first_enabled = true;
            cfg.heuristic_caching_enabled = true;
            cfg.heuristic_kdt_enabled = false;
        }

        const size_t D = adj_matrix.num_of_objectives;
        switch (D) {
            case 2: run_solver<2>(adj_matrix, mvh, start, goal, cfg, timeout, sol_out); break;
            case 3: run_solver<3>(adj_matrix, mvh, start, goal, cfg, timeout, sol_out); break;
            case 4: run_solver<4>(adj_matrix, mvh, start, goal, cfg, timeout, sol_out); break;
            case 5: run_solver<5>(adj_matrix, mvh, start, goal, cfg, timeout, sol_out); break;
            case 6: run_solver<6>(adj_matrix, mvh, start, goal, cfg, timeout, sol_out); break;
            case 7: run_solver<7>(adj_matrix, mvh, start, goal, cfg, timeout, sol_out); break;
            case 8: run_solver<8>(adj_matrix, mvh, start, goal, cfg, timeout, sol_out); break;
            default: std::cerr << "Unsupported objective dimension: " << D << "\n"; return 1;
        }
    } catch (const std::exception& e) {
        std::cerr << "Error: " << e.what() << "\n";
        return 1;
    }
    return 0;
}
