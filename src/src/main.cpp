#include <iostream>
#include <vector>
#include <string>
#include <fstream>
#include <algorithm>
#include <cstdint>
#include <limits>

#include <boost/program_options.hpp>

#include "fast_mvh/solvers/l_namoa_kdt_chooseh.h"
#include "fast_mvh/solvers/l_namoa_dr_mvh_kdt.h"
#include "fast_mvh/solvers/l_namoa_dr_mvh_fast.h"
#include "fast_mvh/solvers/l_namoa_dr_mvh_fast3.h"
#include "fast_mvh/solvers/l_namoa_dr_mvh_ablation.h"
#include "dr_optimizer.h"
#include "parser.h"
#include "parsers/multi_valued_heuristic_parser.h"
#include "multivalued_heuristic/apex_mvh.h"

namespace po = boost::program_options;

int main(int argc, char** argv) {
    try {
        po::options_description desc("Allowed options");
        desc.add_options()
            ("help,h", "Produce help message")
            ("map,m", po::value<std::string>()->required(), "Directory for edge weights files")
            ("start,s", po::value<int>()->required(), "Start location")
            ("goal,g", po::value<int>()->required(), "Goal location")
            ("objectives", po::value<std::vector<int>>()->multitoken()->default_value(std::vector<int>{}, ""), "0-based indices of objectives to load")
            ("algorithm,a", po::value<std::string>()->default_value("L_NAMOA_KDT_CHOOSEH"), "Solver algorithm")
            ("mvh", po::value<std::string>()->default_value(""), "Directory for multi valued heuristic file")
            ("sol-out", po::value<std::string>()->default_value(""), "File to output solutions")
            ("stats-out", po::value<std::string>()->default_value(""), "File to output statistics")
            ("cutoffTime,t", po::value<unsigned int>()->default_value(120), "Cutoff time in seconds (0 = no limit)")
            ("h-tree-min", po::value<size_t>()->default_value(std::numeric_limits<size_t>::max()), "L_NAMOA_DR_MVH_FAST: build Roi heuristic tree when |H(s)| >= this")
            ("promote-min", po::value<size_t>()->default_value(8), "L_NAMOA_DR_MVH_FAST: min frontier size before K-d promotion")
            ("promote-scan", po::value<uint64_t>()->default_value(64), "L_NAMOA_DR_MVH_FAST: promote when mean flat scan length >= this")
            ("fb-buffer", po::value<size_t>()->default_value(64), "L_NAMOA_DR_MVH_FAST3: unindexed fallback points before building a K-d block")
            ("h-promote-probes", po::value<uint64_t>()->default_value(0), "L_NAMOA_DR_MVH_FAST3: lazy HKDT promotion after this many failed probes (0=eager)")
            ("h-witness", po::bool_switch()->default_value(false), "L_NAMOA_DR_MVH_FAST3: enable O(1) last-dominator witness short-circuit in CHOOSEH")
            ("fb-target", po::value<std::string>()->default_value("residue"), "Fallback target: 'residue' (R(s)) or 'history' (C(s))")
            ("fb-mode", po::value<std::string>()->default_value("forest"), "Fallback mode: 'forest' (K-d forest) or 'linear' (linear scan)");

        po::variables_map vm;
        po::store(po::parse_command_line(argc, argv, desc), vm);

        if (vm.count("help")) {
            std::cout << desc << "\n";
            return 0;
        }

        po::notify(vm);

        std::string map_dir = vm["map"].as<std::string>();
        int start = vm["start"].as<int>();
        int goal = vm["goal"].as<int>();
        std::string algorithm = vm["algorithm"].as<std::string>();
        std::string mvh_path = vm["mvh"].as<std::string>();
        std::string sol_out = vm["sol-out"].as<std::string>();
        std::string stats_out = vm["stats-out"].as<std::string>();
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

        SolutionSet solutions;

        if (algorithm == "L_NAMOA_KDT_CHOOSEH" || algorithm == "L_NAMOA_DR_MVH_INSTRUMENTED" || algorithm == "L_NAMOA_KDT_V1" || algorithm == "L_NAMOA_KDT_V2" || algorithm == "L_NAMOA_KDT_V3" || algorithm == "L_NAMOA_KDT_V5") {
            L_NAMOA_KDT_CHOOSEH solver(adj_matrix, eps);
            solver.use_kdt_chooseh = (algorithm != "L_NAMOA_DR_MVH_INSTRUMENTED");
            if (algorithm == "L_NAMOA_KDT_V1") solver.variant = L_NAMOA_KDT_CHOOSEH::Variant::V1;
            else if (algorithm == "L_NAMOA_KDT_V2") solver.variant = L_NAMOA_KDT_CHOOSEH::Variant::V2;
            else if (algorithm == "L_NAMOA_KDT_V3") solver.variant = L_NAMOA_KDT_CHOOSEH::Variant::V3;
            else if (algorithm == "L_NAMOA_KDT_V5") solver.variant = L_NAMOA_KDT_CHOOSEH::Variant::V5;
            else solver.variant = L_NAMOA_KDT_CHOOSEH::Variant::ORIGINAL;
            solver(start, goal, mvh, solutions, timeout, sol_out, stats_out);

            std::cout << "algorithm=" << algorithm
                      << "\tsource=" << start << "\ttarget=" << goal
                      << "\tnum_solutions=" << solutions.size()
                      << "\tnum_expansion=" << solver.num_expansion
                      << "\tnum_generation=" << solver.num_generation
                      << "\tnum_reinsertion=" << solver.num_reinsertion
                      << "\tnum_full_dominance_check=" << solver.num_full_dominance_check
                      << "\tnum_dr_dominance_check=" << solver.num_dr_dominance_check
                      << "\tnum_global_dominance_check=" << solver.num_global_dominance_check
                      << "\tcmp_chooseh=" << solver.cmp_chooseh
                      << "\truntime_s=" << solver.runtime / CLOCKS_PER_SEC
                      << "\ttime_limit_reached=" << solver.time_limit_reached
                      << "\n";
            solutions.clear();
        } else if (algorithm == "L_NAMOA_DR_MVH_KDT") {
            L_NAMOA_DR_MVH_KDT solver(adj_matrix, eps);
            solver(start, goal, mvh, solutions, timeout, sol_out, stats_out);

            std::cout << "algorithm=L_NAMOA_DR_MVH_KDT"
                      << "\tsource=" << start << "\ttarget=" << goal
                      << "\tnum_solutions=" << solutions.size()
                      << "\tnum_expansion=" << solver.num_expansion
                      << "\tnum_generation=" << solver.num_generation
                      << "\tnum_reinsertion=" << solver.num_reinsertion
                      << "\tnum_full_dominance_check=" << solver.num_full_dominance_check
                      << "\tnum_dr_dominance_check=" << solver.num_dr_dominance_check
                      << "\tnum_global_dominance_check=" << solver.num_global_dominance_check
                      << "\truntime_s=" << solver.runtime / CLOCKS_PER_SEC
                      << "\ttime_limit_reached=" << solver.time_limit_reached
                      << "\tcmpchk=" << solver.cmpchk
                      << "\tcmpupd=" << solver.cmpupd
                      << "\n";
            solutions.clear();
        } else if (algorithm == "L_NAMOA_DR_MVH_FAST") {
            L_NAMOA_DR_MVH_FAST solver(adj_matrix, eps);
            solver.heuristic_tree_min = vm["h-tree-min"].as<size_t>();
            solver.promotion.min_size = vm["promote-min"].as<size_t>();
            solver.promotion.mean_scan = vm["promote-scan"].as<uint64_t>();
            solver(start, goal, mvh, solutions, timeout, sol_out, stats_out);

            std::cout << "algorithm=L_NAMOA_DR_MVH_FAST"
                      << "\tsource=" << start << "\ttarget=" << goal
                      << "\tnum_solutions=" << solutions.size()
                      << "\tnum_expansion=" << solver.num_expansion
                      << "\tnum_generation=" << solver.num_generation
                      << "\tnum_reinsertion=" << solver.num_reinsertion
                      << "\tnum_full_dominance_check=" << solver.num_full_dominance_check
                      << "\tnum_good_fallback=" << solver.num_good_fallback
                      << "\tnum_bad_fallback=" << solver.num_bad_fallback
                      << "\tnum_chooseh=" << solver.num_chooseh
                      << "\tnum_frontier_trees=" << solver.num_frontier_trees
                      << "\tnum_heuristic_trees=" << solver.num_heuristic_trees
                      << "\tnum_redundant_heuristics=" << solver.num_redundant_heuristics
                      << "\truntime_s=" << solver.runtime / CLOCKS_PER_SEC
                      << "\ttime_limit_reached=" << solver.time_limit_reached
                      << "\tcmpchk=" << solver.cmpchk
                      << "\tcmpupd=" << solver.cmpupd
                      << "\tcmp_chooseh=" << solver.cmp_chooseh
                      << "\tcmp_full=" << solver.cmp_full
                      << "\n";
            solutions.clear();  // NodePtrs live in solver.node_pool
        } else if (algorithm == "L_NAMOA_DR_MVH_FAST3") {
            L_NAMOA_DR_MVH_FAST3 solver(adj_matrix, eps);
            solver.heuristic_tree_min = vm["h-tree-min"].as<size_t>();
            solver.heuristic_promote_probes = vm["h-promote-probes"].as<uint64_t>();
            solver.use_chooseh_witness = vm["h-witness"].as<bool>();
            solver.promotion.min_size = vm["promote-min"].as<size_t>();
            solver.promotion.mean_scan = vm["promote-scan"].as<uint64_t>();
            solver.fallback_buffer = vm["fb-buffer"].as<size_t>();

            solver(start, goal, mvh, solutions, timeout, sol_out, stats_out);
            
            std::cout << "algorithm=L_NAMOA_DR_MVH_FAST3"
                      << "\tsource=" << start << "\ttarget=" << goal
                      << "\tnum_solutions=" << solutions.size()
                      << "\tnum_expansion=" << solver.num_expansion
                      << "\tnum_generation=" << solver.num_generation
                      << "\tnum_reinsertion=" << solver.num_reinsertion
                      << "\truntime_s=" << solver.runtime / CLOCKS_PER_SEC
                      << "\ttime_limit_reached=" << solver.time_limit_reached
                      << "\tcmpchk=" << solver.cmpchk
                      << "\tcmpupd=" << solver.cmpupd
                      << "\tcmp_chooseh=" << solver.cmp_chooseh
                      << "\tcmp_full=" << solver.cmp_full
                      << "\tnum_full_dominance_check=" << solver.num_full_dominance_check
                      << "\tnum_good_fallback=" << solver.num_good_fallback
                      << "\tnum_bad_fallback=" << solver.num_bad_fallback
                      << "\tnum_fallback_indexed=" << solver.num_fallback_indexed
                      << "\tnum_heuristic_trees=" << solver.num_heuristic_trees
                      << "\tnum_htree_nodes=" << solver.num_htree_nodes
                      << "\n";
            solutions.clear();
        } else if (algorithm == "L_NAMOA_DR_MVH_ABLATION") {
            L_NAMOA_DR_MVH_ABLATION solver(adj_matrix, eps);
            solver.heuristic_tree_min = vm["h-tree-min"].as<size_t>();
            solver.promotion.min_size = vm["promote-min"].as<size_t>();
            solver.promotion.mean_scan = vm["promote-scan"].as<uint64_t>();
            solver.fallback_buffer = vm["fb-buffer"].as<size_t>();
            const std::string fb_target = vm["fb-target"].as<std::string>();
            const std::string fb_mode = vm["fb-mode"].as<std::string>();
            solver.fallback_target = (fb_target == "history" || fb_target == "c" || fb_target == "full_history") ?
                L_NAMOA_DR_MVH_ABLATION::FallbackTarget::FULL_HISTORY :
                L_NAMOA_DR_MVH_ABLATION::FallbackTarget::RESIDUE;
            solver.fallback_mode = (fb_mode == "linear") ?
                L_NAMOA_DR_MVH_ABLATION::FallbackMode::LINEAR :
                L_NAMOA_DR_MVH_ABLATION::FallbackMode::FOREST;

            solver(start, goal, mvh, solutions, timeout, sol_out, stats_out);

            std::cout << "algorithm=L_NAMOA_DR_MVH_ABLATION"
                      << "\tsource=" << start << "\ttarget=" << goal
                      << "\tnum_solutions=" << solutions.size()
                      << "\tnum_expansion=" << solver.num_expansion
                      << "\tnum_generation=" << solver.num_generation
                      << "\truntime_s=" << solver.runtime / CLOCKS_PER_SEC
                      << "\ttime_limit_reached=" << solver.time_limit_reached
                      << "\tcmpchk=" << solver.cmpchk
                      << "\tcmpupd=" << solver.cmpupd
                      << "\tcmp_chooseh=" << solver.cmp_chooseh
                      << "\tcmp_full=" << solver.cmp_full
                      << "\tcmpchk_fallback=" << solver.cmp_full
                      << "\tnum_full_dominance_check=" << solver.num_full_dominance_check
                      << "\tnum_good_fallback=" << solver.num_good_fallback
                      << "\tnum_bad_fallback=" << solver.num_bad_fallback
                      << "\tnum_fallback_indexed=" << solver.num_fallback_indexed
                      << "\tt_fallback_query_s=" << solver.t_fallback_query
                      << "\tt_index_build_s=" << solver.t_index_build
                      << "\tt_tracking_s=" << solver.t_tracking
                      << "\ttotal_indexed_vectors=" << solver.total_indexed_vectors
                      << "\tpeak_indexed_vectors=" << solver.peak_indexed_vectors
                      << "\tfb_target=" << fb_target
                      << "\tfb_mode=" << fb_mode
                      << "\n";
            solutions.clear();
        } else {
            std::cerr << "error: unknown algorithm '" << algorithm << "'" << std::endl;
            return 1;
        }

    } catch (const std::exception& e) {
        std::cerr << "Exception: " << e.what() << std::endl;
        return 1;
    }

    return 0;
}
