#include <boost/program_options.hpp>

#include "fast_mvh/mvh_builders.h"
#include "fast_mvh/solvers/boa_mvh.h"
#include "fast_mvh/solvers/boba_mvh.h"
#include "fast_mvh/solvers/eager_mvh.h"
#include "fast_mvh/solvers/l_namoa_dr_mvh_fast3.h"
#include "parsers/multi_valued_heuristic_parser.h"

#include <chrono>
#include <filesystem>
#include <fstream>
#include <iomanip>
#include <iostream>
#include <sstream>
#include <string>
#include <vector>

namespace po = boost::program_options;
namespace fs = std::filesystem;

namespace {

std::vector<std::string> split_csv(const std::string& s) {
    std::vector<std::string> out;
    std::stringstream ss(s);
    std::string tok;
    while (std::getline(ss, tok, ',')) {
        if (!tok.empty()) out.push_back(tok);
    }
    return out;
}

std::vector<size_t> parse_size_list(const std::string& s) {
    std::vector<size_t> out;
    for (const auto& tok : split_csv(s)) {
        out.push_back(static_cast<size_t>(std::stoull(tok)));
    }
    return out;
}

std::vector<double> parse_double_list(const std::string& s) {
    std::vector<double> out;
    for (const auto& tok : split_csv(s)) {
        out.push_back(std::stod(tok));
    }
    return out;
}

struct QueryPair {
    std::string qid;
    size_t start = 0;
    size_t goal = 0;
    std::string tier = "default";
};

std::vector<QueryPair> load_queries(const std::string& qfile) {
    std::vector<QueryPair> out;
    std::ifstream in(qfile);
    if (!in) throw std::runtime_error("Cannot open queries file: " + qfile);
    std::string line;
    size_t idx = 0;
    while (std::getline(in, line)) {
        if (line.empty() || line[0] == '#') continue;
        if (line.find("start") != std::string::npos && line.find("goal") != std::string::npos) continue;
        if (line.find("source") != std::string::npos && line.find("target") != std::string::npos) continue;
        std::string norm = line;
        for (char& ch : norm) {
            if (ch == ',' || ch == '\t' || ch == ';') ch = ' ';
        }
        std::istringstream iss(norm);
        std::vector<std::string> cols;
        std::string c;
        while (iss >> c) cols.push_back(c);
        if (cols.size() < 2) continue;
        QueryPair q;
        auto is_num = [](const std::string& t) {
            if (t.empty()) return false;
            for (char ch : t) if (ch < '0' || ch > '9') return false;
            return true;
        };
        if (cols.size() >= 3 && !is_num(cols[0])) {
            q.qid = cols[0];
            q.start = std::stoull(cols[1]);
            q.goal = std::stoull(cols[2]);
            if (cols.size() >= 4) q.tier = cols[3];
        } else if (cols.size() >= 3 && is_num(cols[0]) && is_num(cols[1]) && is_num(cols[2])) {
            q.qid = "q" + cols[0];
            q.start = std::stoull(cols[1]);
            q.goal = std::stoull(cols[2]);
            if (cols.size() >= 4) q.tier = cols[3];
        } else {
            q.qid = "q" + std::to_string(++idx);
            q.start = std::stoull(cols[0]);
            q.goal = std::stoull(cols[1]);
            if (cols.size() >= 3) q.tier = cols[2];
        }
        out.push_back(q);
    }
    return out;
}

template <int D>
void run_fast3_wrapped(const AdjacencyMatrix& fwd_adj,
                       size_t source,
                       size_t target,
                       const MultiValuedHeuristic& H,
                       size_t h_tree_min,
                       unsigned int time_limit_s,
                       fast_mvh::SolverStats& st,
                       bool use_wit = false,
                       uint64_t h_promote_probes = 0) {
    EPS eps(D, 0.0);
    L_NAMOA_DR_MVH_FAST3 solver(fwd_adj, eps);
    solver.heuristic_tree_min = h_tree_min;
    solver.use_chooseh_witness = use_wit;
    solver.heuristic_promote_probes = h_promote_probes;
    SolutionSet sols;
    const auto t0 = std::chrono::steady_clock::now();
    solver(source, target, H, sols, time_limit_s, "", "");
    st.search_time_ms = std::chrono::duration<double, std::milli>(std::chrono::steady_clock::now() - t0).count();
    st.expansions = solver.num_expansion;
    st.generations = solver.num_generation;
    st.reinsertions = solver.num_reinsertion;
    st.cmpchk = solver.cmpchk;
    st.cmp_chooseh = solver.cmp_chooseh;
    st.cmp_full = solver.cmp_full;
    st.cmpupd = solver.cmpupd;
    st.good_fb = solver.num_good_fallback;
    st.bad_fb = solver.num_bad_fallback;
    st.timeout = solver.time_limit_reached;
    st.solutions.reserve(sols.size());
    for (const auto& s : sols) st.solutions.push_back(s->g);
    sols.clear();
}

template <int D>
void run_fast3_lazy_wrapped(const AdjacencyMatrix& fwd_adj,
                            size_t source,
                            size_t target,
                            fast_mvh::LazyDHQuery<D>& lazy,
                            size_t h_tree_min,
                            unsigned int time_limit_s,
                            fast_mvh::SolverStats& st,
                            bool use_wit = false,
                            uint64_t h_promote_probes = 0) {
    EPS eps(D, 0.0);
    L_NAMOA_DR_MVH_FAST3 solver(fwd_adj, eps);
    solver.heuristic_tree_min = h_tree_min;
    solver.use_chooseh_witness = use_wit;
    solver.heuristic_promote_probes = h_promote_probes;
    SolutionSet sols;
    L_NAMOA_DR_MVH_FAST3::LazyGetter get_h = [&](size_t s) -> const std::vector<std::vector<size_t>>& {
        return lazy.get(s);
    };
    const auto t0 = std::chrono::steady_clock::now();
    solver.solve_lazy(source, target, get_h, sols, time_limit_s);
    st.search_time_ms = std::chrono::duration<double, std::milli>(std::chrono::steady_clock::now() - t0).count();
    st.expansions = solver.num_expansion;
    st.generations = solver.num_generation;
    st.reinsertions = solver.num_reinsertion;
    st.cmpchk = solver.cmpchk;
    st.cmp_chooseh = solver.cmp_chooseh;
    st.cmp_full = solver.cmp_full;
    st.cmpupd = solver.cmpupd;
    st.good_fb = solver.num_good_fallback;
    st.bad_fb = solver.num_bad_fallback;
    st.timeout = solver.time_limit_reached;
    st.solutions.reserve(sols.size());
    for (const auto& s : sols) st.solutions.push_back(s->g);
    sols.clear();
}

void write_csv_header_if_needed(const std::string& out_csv) {
    if (out_csv.empty()) return;
    if (fs::exists(out_csv) && fs::file_size(out_csv) > 0) return;
    fs::create_directories(fs::path(out_csv).parent_path());
    std::ofstream out(out_csv, std::ios::app);
    out << "map_id,domain,M,query_id,tier,start,goal,heuristic_family,base_eps,k_cap,max_k_actual,"
        << "avg_k_graph,avg_k_visited,solver,expansions,generations,reinsertions,"
        << "search_time_ms,build_time_ms,init_time_ms,us_per_node,pareto_size,"
        << "cmpchk,cmp_chooseh,cmp_full,cmpupd,total_dom_checks,good_fb,bad_fb,"
        << "timeout,sol_sha256,bit_status\n";
}

void append_csv_row(const std::string& out_csv,
                    const std::string& map_id,
                    const std::string& domain,
                    int M,
                    const QueryPair& q,
                    const std::string& h_family,
                    double base_eps,
                    size_t k_cap,
                    size_t max_k_actual,
                    double avg_k_graph,
                    double avg_k_visited,
                    const std::string& solver_name,
                    const fast_mvh::SolverStats& st,
                    double build_time_ms,
                    const std::string& sha,
                    const std::string& bit_status) {
    if (out_csv.empty()) return;
    std::ofstream out(out_csv, std::ios::app);
    const uint64_t total_dom = st.cmpchk + st.cmp_chooseh + st.cmp_full;
    const double us_per_node = st.expansions > 0
        ? (st.search_time_ms * 1000.0) / static_cast<double>(st.expansions)
        : 0.0;
    out << map_id << "," << domain << "," << M << "," << q.qid << "," << q.tier << ","
        << q.start << "," << q.goal << "," << h_family << ","
        << std::fixed << std::setprecision(4) << base_eps << ","
        << k_cap << "," << max_k_actual << ","
        << std::setprecision(3) << avg_k_graph << "," << avg_k_visited << ","
        << solver_name << ","
        << st.expansions << "," << st.generations << "," << st.reinsertions << ","
        << std::setprecision(4) << st.search_time_ms << ","
        << build_time_ms << "," << st.init_time_ms << ","
        << std::setprecision(4) << us_per_node << ","
        << st.solutions.size() << ","
        << st.cmpchk << "," << st.cmp_chooseh << "," << st.cmp_full << "," << st.cmpupd << ","
        << total_dom << "," << st.good_fb << "," << st.bad_fb << ","
        << (st.timeout ? 1 : 0) << "," << sha << "," << bit_status << "\n";
    out.flush();
}

template <int D>
void execute_sweep(const fast_mvh::LoadedGraph& g,
                   const std::string& map_id,
                   const std::string& domain,
                   const std::vector<QueryPair>& queries,
                   const std::vector<std::string>& h_families,
                   const std::vector<std::string>& solvers,
                   const std::vector<size_t>& k_ladder,
                   const std::vector<double>& apex_eps_list,
                   size_t dh_landmarks,
                   size_t dh_active,
                   double dh_eps,
                   size_t dh_kdt_cap,
                   bool dh_mo_landmarks,
                   size_t dh_max_reps,
                   unsigned int search_timeout_s,
                   unsigned int build_timeout_s,
                   const std::string& cache_dir,
                   const std::string& out_csv,
                   const std::string& dump_mvh_dir,
                   bool fail_on_mismatch) {
    const size_t n_states = g.num_states;
    const bool directed = (g.mode == fast_mvh::GraphMode::DIRECTED);

    // Optional offline DH bank built ONCE per map across all queries
    bool want_dh = false;
    for (const auto& hf : h_families) if (hf == "dh" || hf == "dh_lazy") want_dh = true;
    fast_mvh::OfflineDHBank<D> dh_bank;
    if (want_dh) {
        dh_bank = fast_mvh::build_offline_dh_bank<D>(
            g.fwd, g.rev, directed, dh_landmarks, dh_eps, dh_kdt_cap,
            std::max<unsigned int>(5u, static_cast<unsigned int>(build_timeout_s / std::max<size_t>(1, dh_landmarks))),
            dh_mo_landmarks);
    }

    auto has_solver = [&](const std::string& name) {
        return std::find(solvers.begin(), solvers.end(), name) != solvers.end();
    };
    const bool need_bwd_mvh = (D == 2) && (has_solver("BOBA_MVH_1C") || has_solver("BOBA_MVH_2C"));

    for (const auto& q : queries) {
        const auto ti_bp0 = std::chrono::steady_clock::now();
        auto bp_goal = fast_mvh::compute_ideal_and_paths<D>(g.rev, q.goal, 0);
        const double ideal_goal_ms = std::chrono::duration<double, std::milli>(std::chrono::steady_clock::now() - ti_bp0).count();
        const auto& ideal_goal = bp_goal.ideal;

        // M=2 preliminary ideal/UB vectors for BOA_FAST & BOBA_MVH
        std::vector<size_t> h1_f, ub2_f, h2_f, ub1_f;
        std::vector<size_t> h1_b, ub2_b, h2_b, ub1_b;
        std::vector<std::array<size_t, D>> ideal_start;
        double svh_init_ms = 0.0;
        if constexpr (D == 2) {
            const auto ti0 = std::chrono::steady_clock::now();
            fast_mvh::dijkstra_2d_with_ub(g.rev, q.goal, 0, h1_f, ub2_f);
            fast_mvh::dijkstra_2d_with_ub(g.rev, q.goal, 1, h2_f, ub1_f);
            fast_mvh::dijkstra_2d_with_ub(g.fwd, q.start, 0, h1_b, ub2_b);
            fast_mvh::dijkstra_2d_with_ub(g.fwd, q.start, 1, h2_b, ub1_b);
            svh_init_ms = std::chrono::duration<double, std::milli>(std::chrono::steady_clock::now() - ti0).count();
            ideal_start.resize(n_states + 1);
            for (size_t s = 1; s <= n_states; ++s) {
                ideal_start[s][0] = h1_b[s];
                ideal_start[s][1] = h2_b[s];
            }
        }

        std::string oracle_sha;

        // 1. Run pure K=1 SVH baselines once per query (BOA_FAST, BOBA_1C, BOBA_2C)
        if constexpr (D == 2) {
            for (const auto& sv_name : {"BOA_FAST", "BOBA_1C", "BOBA_2C"}) {
                if (!has_solver(sv_name)) continue;
                fast_mvh::SolverStats st;
                if (std::string(sv_name) == "BOA_FAST") {
                    st = fast_mvh::BOAStarFast::solve(g.fwd, q.start, q.goal, h1_f, h2_f, search_timeout_s);
                    st.init_time_ms = svh_init_ms * 0.5;
                } else {
                    st = fast_mvh::BOBAStar::solve(g.fwd, g.rev, q.start, q.goal,
                                                   std::string(sv_name) == "BOBA_1C", search_timeout_s);
                }
                const std::string sha = st.timeout ? "TIMEOUT" : fast_mvh::sha256_solutions(st.solutions);
                std::string bstat = "BIT-OK";
                if (st.timeout) bstat = "TIMEOUT";
                else if (oracle_sha.empty()) oracle_sha = sha;
                else if (sha != oracle_sha) bstat = "MISMATCH";

                append_csv_row(out_csv, map_id, domain, D, q, "svh", 0.0, 1, 1, 1.0, 1.0,
                               sv_name, st, st.init_time_ms, sha, bstat);
                if (fail_on_mismatch && bstat == "MISMATCH") {
                    throw std::runtime_error("Bit-identity mismatch on " + std::string(sv_name));
                }
            }
        }

        // 2. For each MVH family (apex, dh): build/load base MVH ONCE, then climb K ladder
        for (const auto& hf : h_families) {
            MultiValuedHeuristic base_F, base_B;
            double base_build_ms = 0.0;
            double used_eps = 0.0;
            bool base_ok = true;

            if (hf == "apex") {
                std::string cache_F, cache_B;
                bool loaded = false;
                if (!cache_dir.empty()) {
                    fs::create_directories(cache_dir);
                    for (double ep : apex_eps_list) {
                        std::ostringstream fn;
                        fn << cache_dir << "/" << map_id << "_M" << D << "_g" << q.goal << "_s" << q.start
                           << "_apex_e" << std::fixed << std::setprecision(2) << ep << ".bmvh";
                        if (fast_mvh::load_bmvh(fn.str(), base_F, n_states, D)) {
                            used_eps = ep;
                            loaded = true;
                            if (need_bwd_mvh) {
                                std::ostringstream fnb;
                                fnb << cache_dir << "/" << map_id << "_M" << D << "_bwd_s" << q.start << "_g" << q.goal
                                    << "_apex_e" << std::fixed << std::setprecision(2) << ep << ".bmvh";
                                if (!fast_mvh::load_bmvh(fnb.str(), base_B, n_states, D)) loaded = false;
                            }
                            if (loaded) break;
                        }
                    }
                }
                if (!loaded) {
                    bool built = false;
                    for (double ep : apex_eps_list) {
                        auto rf = fast_mvh::build_corridor_apex_mvh<D>(g.rev, g.fwd, q.start, q.goal, ep, build_timeout_s);
                        if (!rf.timeout) {
                            base_F = std::move(rf.mvh);
                            base_build_ms = rf.build_time_ms;
                            used_eps = ep;
                            built = true;
                            if constexpr (D == 2) {
                                if (need_bwd_mvh) {
                                    auto rb = fast_mvh::build_corridor_apex_mvh<D>(g.fwd, g.rev, q.goal, q.start, ep, build_timeout_s);
                                    if (!rb.timeout) {
                                        base_B = std::move(rb.mvh);
                                        base_build_ms += rb.build_time_ms;
                                    } else {
                                        built = false;
                                    }
                                }
                            }
                            if (built) {
                                if (!cache_dir.empty()) {
                                    std::ostringstream fn;
                                    fn << cache_dir << "/" << map_id << "_M" << D << "_g" << q.goal << "_s" << q.start
                                       << "_apex_e" << std::fixed << std::setprecision(2) << ep << ".bmvh";
                                    fast_mvh::save_bmvh(fn.str(), base_F, n_states, D);
                                    if (need_bwd_mvh) {
                                        std::ostringstream fnb;
                                        fnb << cache_dir << "/" << map_id << "_M" << D << "_bwd_s" << q.start << "_g" << q.goal
                                            << "_apex_e" << std::fixed << std::setprecision(2) << ep << ".bmvh";
                                        fast_mvh::save_bmvh(fnb.str(), base_B, n_states, D);
                                    }
                                }
                                break;
                            }
                        }
                    }
                    if (!built) base_ok = false;
                }
            } else if (hf == "dh") {
                used_eps = dh_eps;
                const size_t icap = std::max<size_t>(256, dh_kdt_cap);
                auto rdh = fast_mvh::build_query_dh_mvh<D>(dh_bank, g.fwd, g.rev, q.start, q.goal, dh_active, icap, build_timeout_s, false, dh_max_reps);
                base_F = std::move(rdh.mvh);
                base_build_ms = rdh.online_build_ms + dh_bank.offline_time_ms / static_cast<double>(std::max<size_t>(1, queries.size()));
                if constexpr (D == 2) {
                    if (need_bwd_mvh) {
                        auto rdhb = fast_mvh::build_query_dh_mvh<D>(dh_bank, g.rev, g.fwd, q.goal, q.start, dh_active, icap, build_timeout_s, true, dh_max_reps);
                        base_B = std::move(rdhb.mvh);
                        base_build_ms += rdhb.online_build_ms;
                    }
                }
            } else if (hf == "dh_lazy") {
                const size_t icap = std::max<size_t>(256, dh_kdt_cap);
                const double amort_build_ms = dh_bank.offline_time_ms / static_cast<double>(std::max<size_t>(1, queries.size()));
                for (size_t k_cap : k_ladder) {
                    const size_t effective_cap = (k_cap == 0) ? 0 : k_cap;
                    bool any_capped_this_k = false;
                    for (const auto& sname : solvers) {
                        if (sname == "BOA_FAST" || sname == "BOBA_1C" || sname == "BOBA_2C" || sname == "EAGER_MVH") continue;
                        if constexpr (D > 2) {
                            if (sname == "L_BOA_MVH" || sname == "BOBA_MVH_1C" || sname == "BOBA_MVH_2C") continue;
                        }
                        if constexpr (D == 2) {
                            if (n_states > 100000 && (sname == "FAST3" || sname == "FAST3_HKDT")) continue;
                        }

                        fast_mvh::SolverStats st;
                        const bool use_2d_cache = (D == 2) && (sname == "L_BOA_MVH" || sname == "BOBA_MVH_1C" || sname == "BOBA_MVH_2C");
                        fast_mvh::LazyDHQuery<D> lazy_F(
                            dh_bank, ideal_goal, q.goal, dh_active, effective_cap, icap, dh_max_reps, false, false, use_2d_cache);

                        uint64_t eval_f = 0, eval_b = 0, dh_hits = 0, sum_k = 0;
                        size_t max_k_obs = 1;

                        if constexpr (D == 2) {
                            if (sname == "L_BOA_MVH") {
                                st = fast_mvh::L_BOA_MVH::solve_with(g.fwd, q.start, q.goal, lazy_F, search_timeout_s);
                                st.init_time_ms = svh_init_ms * 0.5;
                                eval_f = lazy_F.states_evaluated;
                                sum_k = lazy_F.sum_k_evaluated;
                                max_k_obs = std::max<size_t>(1, lazy_F.max_k_observed);
                                dh_hits = lazy_F.dh_hits;
                                any_capped_this_k |= lazy_F.any_capped;
                            } else if (sname == "BOBA_MVH_1C" || sname == "BOBA_MVH_2C") {
                                fast_mvh::LazyDHQuery<2> lazy_B(
                                    dh_bank, ideal_start, q.start, dh_active, effective_cap, icap, dh_max_reps, true, true, true);
                                st = fast_mvh::BOBA_MVH::solve_with(
                                    g.fwd, g.rev, q.start, q.goal, lazy_F, lazy_B,
                                    h1_f, ub2_f, ub1_f, h2_b, ub1_b, ub2_b,
                                    sname == "BOBA_MVH_1C", search_timeout_s);
                                st.init_time_ms = svh_init_ms;
                                eval_f = lazy_F.states_evaluated;
                                eval_b = lazy_B.states_evaluated;
                                sum_k = lazy_F.sum_k_evaluated + lazy_B.sum_k_evaluated;
                                max_k_obs = std::max<size_t>({size_t(1), lazy_F.max_k_observed, lazy_B.max_k_observed});
                                dh_hits = lazy_F.dh_hits + lazy_B.dh_hits;
                                any_capped_this_k |= (lazy_F.any_capped || lazy_B.any_capped);
                            }
                        }

                        if (sname == "FAST3" || sname == "FAST3_HKDT" || sname == "FAST3_WIT" || sname == "FAST3_WIT_LHKDT") {
                            const size_t htree_min = (sname == "FAST3_HKDT") ? 16 : ((sname == "FAST3_WIT_LHKDT") ? 64 : std::numeric_limits<size_t>::max());
                            const bool use_wit = (sname == "FAST3_WIT" || sname == "FAST3_WIT_LHKDT");
                            const uint64_t pprobes = (sname == "FAST3_WIT_LHKDT") ? 128 : 0;
                            run_fast3_lazy_wrapped<D>(g.fwd, q.start, q.goal, lazy_F, htree_min, search_timeout_s, st, use_wit, pprobes);
                            st.init_time_ms = ideal_goal_ms;
                            eval_f = lazy_F.states_evaluated;
                            sum_k = lazy_F.sum_k_evaluated;
                            max_k_obs = std::max<size_t>(1, lazy_F.max_k_observed);
                            dh_hits = lazy_F.dh_hits;
                            any_capped_this_k |= lazy_F.any_capped;
                        }

                        const uint64_t states_eval = eval_f + eval_b;
                        const double avg_k_eval = states_eval > 0 ? static_cast<double>(sum_k) / static_cast<double>(states_eval) : 1.0;

                        const std::string sha = st.timeout ? "TIMEOUT" : fast_mvh::sha256_solutions(st.solutions);
                        std::string bstat = "BIT-OK";
                        if (st.timeout) bstat = "TIMEOUT";
                        else if (oracle_sha.empty()) oracle_sha = sha;
                        else if (sha != oracle_sha) bstat = "MISMATCH";

                        append_csv_row(out_csv, map_id, domain, D, q, "dh_lazy", dh_eps, k_cap, max_k_obs,
                                       avg_k_eval, avg_k_eval, sname, st, amort_build_ms, sha, bstat);

                        std::cout << "[DH_LAZY] map=" << map_id << " M=" << D << " q=" << q.qid
                                  << " K=" << k_cap << " solver=" << sname
                                  << " eval=" << states_eval << " V=" << n_states
                                  << " eval_f=" << eval_f << " eval_b=" << eval_b
                                  << " hits=" << dh_hits
                                  << " offline_ms=" << std::fixed << std::setprecision(4) << dh_bank.offline_time_ms
                                  << " init_ms=" << st.init_time_ms
                                  << " search_ms=" << st.search_time_ms << "\n";

                        if (fail_on_mismatch && bstat == "MISMATCH") {
                            throw std::runtime_error("Bit-identity mismatch: map=" + map_id + " q=" + q.qid +
                                                     " hf=dh_lazy K=" + std::to_string(k_cap) + " solver=" + sname +
                                                     " got=" + sha + " expected=" + oracle_sha);
                        }
                    }
                    if (k_cap == 0 || (k_cap > 1 && !any_capped_this_k)) break;
                }
                continue;
            } else {
                continue;
            }

            if (!base_ok) {
                std::cerr << "[WARN] Base MVH build timed out: " << map_id << " " << q.qid << " " << hf << "\n";
                continue;
            }

            size_t base_max_k = 0, base_tot = 0;
            double base_avg_k = 0.0;
            fast_mvh::compute_mvh_stats<D>(base_F, n_states, base_max_k, base_tot, base_avg_k);
            size_t base_bwd_max_k = 0;
            if (need_bwd_mvh) {
                size_t bt = 0; double ba = 0.0;
                fast_mvh::compute_mvh_stats<D>(base_B, n_states, base_bwd_max_k, bt, ba);
            }
            const size_t true_max_k = std::max(base_max_k, base_bwd_max_k);

            bool seen_unbounded = false;
            bool eager_timed_out = false;
            for (size_t k_cap : k_ladder) {
                if (seen_unbounded) break;
                const bool is_unbounded = (k_cap == 0) || (k_cap >= true_max_k && k_cap > 1);
                if (is_unbounded) seen_unbounded = true;
                const size_t effective_cap = (k_cap == 0) ? 0 : k_cap;

                MultiValuedHeuristic HF_k = fast_mvh::cap_mvh_kdt<D>(base_F, ideal_goal, q.goal, effective_cap);
                size_t max_k_actual = 0, tot_k = 0;
                double avg_k_graph = 0.0;
                fast_mvh::compute_mvh_stats<D>(HF_k, n_states, max_k_actual, tot_k, avg_k_graph);

                if (!dump_mvh_dir.empty()) {
                    fs::create_directories(dump_mvh_dir);
                    std::ostringstream mp;
                    mp << dump_mvh_dir << "/" << map_id << "_M" << D << "_" << q.qid << "_" << hf << "_K" << k_cap << ".mvh";
                    fast_mvh::save_text_mvh(mp.str(), HF_k, n_states);
                }

                fast_mvh::FlatMVH2D flat_F, flat_B;
                if constexpr (D == 2) {
                    flat_F = fast_mvh::FlatMVH2D::build(HF_k, n_states, q.goal, h1_f, h2_f, false);
                    if (need_bwd_mvh) {
                        MultiValuedHeuristic HB_k = fast_mvh::cap_mvh_kdt<D>(base_B, ideal_start, q.start, effective_cap);
                        flat_B = fast_mvh::FlatMVH2D::build(HB_k, n_states, q.start, h2_b, h1_b, true);
                    }
                }

                for (const auto& sname : solvers) {
                    if (sname == "BOA_FAST" || sname == "BOBA_1C" || sname == "BOBA_2C") continue;
                    if constexpr (D > 2) {
                        if (sname == "L_BOA_MVH" || sname == "BOBA_MVH_1C" || sname == "BOBA_MVH_2C") continue;
                    }
                    // On large M=2 roadmaps (N > 100000), skip general FAST3 & EAGER (high memory) because L_BOA_MVH is exact bit-identical 2D FAST3
                    if constexpr (D == 2) {
                        if (n_states > 100000 && (sname == "FAST3" || sname == "FAST3_HKDT" || sname == "EAGER_MVH")) continue;
                    }
                    // Eager blows up at huge K; cap if >64 on large graphs or already timed out at smaller K
                    if (sname == "EAGER_MVH" && eager_timed_out) continue;
                    if (sname == "EAGER_MVH" && n_states > 50000 && max_k_actual > 64) continue;

                    fast_mvh::SolverStats st;
                    double avg_k_vis = avg_k_graph;

                    if constexpr (D == 2) {
                        if (sname == "L_BOA_MVH") {
                            st = fast_mvh::L_BOA_MVH::solve(g.fwd, q.start, q.goal, flat_F, search_timeout_s);
                            if (st.visited_states > 0) avg_k_vis = static_cast<double>(st.sum_k_visited) / static_cast<double>(st.visited_states);
                        } else if (sname == "BOBA_MVH_1C" || sname == "BOBA_MVH_2C") {
                            st = fast_mvh::BOBA_MVH::solve(
                                g.fwd, g.rev, q.start, q.goal, flat_F, flat_B,
                                h1_f, ub2_f, ub1_f, h2_b, ub1_b, ub2_b,
                                sname == "BOBA_MVH_1C", search_timeout_s);
                            if (st.visited_states > 0) avg_k_vis = static_cast<double>(st.sum_k_visited) / static_cast<double>(st.visited_states);
                        }
                    }

                    if (sname == "EAGER_MVH") {
                        st = fast_mvh::Eager_NAMOA_DR_MVH_Fast<D>::solve(g.fwd, q.start, q.goal, HF_k, search_timeout_s);
                        if (st.visited_states > 0) avg_k_vis = static_cast<double>(st.sum_k_visited) / static_cast<double>(st.visited_states);
                        if (st.timeout) eager_timed_out = true;
                    } else if (sname == "FAST3") {
                        run_fast3_wrapped<D>(g.fwd, q.start, q.goal, HF_k, std::numeric_limits<size_t>::max(), search_timeout_s, st);
                    } else if (sname == "FAST3_HKDT") {
                        run_fast3_wrapped<D>(g.fwd, q.start, q.goal, HF_k, 16, search_timeout_s, st);
                    } else if (sname == "FAST3_WIT") {
                        run_fast3_wrapped<D>(g.fwd, q.start, q.goal, HF_k, std::numeric_limits<size_t>::max(), search_timeout_s, st, true, 0);
                    } else if (sname == "FAST3_WIT_LHKDT") {
                        run_fast3_wrapped<D>(g.fwd, q.start, q.goal, HF_k, 64, search_timeout_s, st, true, 128);
                    }

                    const std::string sha = st.timeout ? "TIMEOUT" : fast_mvh::sha256_solutions(st.solutions);
                    std::string bstat = "BIT-OK";
                    if (st.timeout) bstat = "TIMEOUT";
                    else if (oracle_sha.empty()) oracle_sha = sha;
                    else if (sha != oracle_sha) bstat = "MISMATCH";

                    append_csv_row(out_csv, map_id, domain, D, q, hf, used_eps, k_cap, max_k_actual,
                                   avg_k_graph, avg_k_vis, sname, st, base_build_ms, sha, bstat);

                    if (fail_on_mismatch && bstat == "MISMATCH") {
                        throw std::runtime_error("Bit-identity mismatch: map=" + map_id + " q=" + q.qid +
                                                 " hf=" + hf + " K=" + std::to_string(k_cap) + " solver=" + sname +
                                                 " got=" + sha + " expected=" + oracle_sha);
                    }
                }
            }
        }
    }
}

}  // namespace

int main(int argc, char** argv) {
    try {
        po::options_description desc("MVH Scaling Survey Runner");
        desc.add_options()
            ("help,h", "Show help")
            ("map,m", po::value<std::string>()->required(), "Map directory with .gr files")
            ("map-id", po::value<std::string>()->default_value(""), "Map label")
            ("domain", po::value<std::string>()->default_value("Grids"), "Domain label")
            ("objectives", po::value<std::vector<int>>()->multitoken()->default_value(std::vector<int>{}, ""), "0-based objective indices")
            ("graph-mode", po::value<std::string>()->default_value("directed"), "directed | undirected | maya")
            ("start,s", po::value<size_t>()->default_value(0), "Single start node")
            ("goal,g", po::value<size_t>()->default_value(0), "Single goal node")
            ("queries-file", po::value<std::string>()->default_value(""), "Batch queries CSV")
            ("max-queries", po::value<size_t>()->default_value(0), "Max evenly spaced queries (0 = all)")
            ("heuristics", po::value<std::string>()->default_value("apex,dh"), "Comma-separated: apex,dh")
            ("solvers", po::value<std::string>()->default_value("BOA_FAST,BOBA_1C,BOBA_2C,L_BOA_MVH,BOBA_MVH_1C,BOBA_MVH_2C,FAST3"), "Comma-separated solvers")
            ("k-ladder", po::value<std::string>()->default_value("1,2,4,8,16,32,64,128,256,512,1024,2048,4096,8192,0"), "K ladder (0 = inf)")
            ("apex-eps", po::value<std::string>()->default_value("0.0,0.01,0.05,0.15,0.30"), "Auto-fallback eps list for APEX")
            ("dh-landmarks", po::value<size_t>()->default_value(12), "Offline FPS landmarks L")
            ("dh-active", po::value<size_t>()->default_value(4), "Active landmarks top-L")
            ("dh-eps", po::value<double>()->default_value(0.05), "Landmark APEX eps")
            ("dh-kdt-cap", po::value<size_t>()->default_value(256), "Offline landmark KDT leaf cap")
            ("dh-landmark-mode", po::value<std::string>()->default_value("mo_fps"), "Landmark mode: mo_fps | fps_sum")
            ("dh-max-reps", po::value<size_t>()->default_value(0), "Max upper reps per landmark (0 = auto max(8, 2*D+2))")
            ("timeout", po::value<unsigned int>()->default_value(120), "Per-search timeout (s)")
            ("build-timeout", po::value<unsigned int>()->default_value(240), "Per-MVH-build timeout (s)")
            ("cache-dir", po::value<std::string>()->default_value(""), "Directory for .bmvh cache")
            ("dump-mvh-dir", po::value<std::string>()->default_value(""), "Optional directory to export .mvh text files")
            ("out-csv", po::value<std::string>()->default_value(""), "Output CSV file (appends atomically)")
            ("fail-on-mismatch", po::bool_switch()->default_value(false), "Abort immediately on SHA-256 mismatch");

        po::variables_map vm;
        po::store(po::parse_command_line(argc, argv, desc), vm);
        if (vm.count("help")) {
            std::cout << desc << "\n";
            return 0;
        }
        po::notify(vm);

        const std::string map_dir = vm["map"].as<std::string>();
        const std::string map_id = vm["map-id"].as<std::string>().empty()
            ? fs::path(map_dir).filename().string()
            : vm["map-id"].as<std::string>();
        const std::string domain = vm["domain"].as<std::string>();
        const std::string gm_str = vm["graph-mode"].as<std::string>();
        fast_mvh::GraphMode gm = fast_mvh::GraphMode::DIRECTED;
        if (gm_str == "undirected") gm = fast_mvh::GraphMode::UNDIRECTED;
        else if (gm_str == "maya") gm = fast_mvh::GraphMode::MAYA_COMPAT;

        std::vector<int> obj_raw = vm["objectives"].as<std::vector<int>>();
        std::vector<size_t> objectives(obj_raw.begin(), obj_raw.end());

        auto graph = fast_mvh::LoadedGraph::load(map_dir, objectives, gm);

        std::vector<QueryPair> queries;
        const std::string qfile = vm["queries-file"].as<std::string>();
        if (!qfile.empty()) {
            queries = load_queries(qfile);
            const size_t max_q = vm["max-queries"].as<size_t>();
            if (max_q > 0 && queries.size() > max_q) {
                std::vector<QueryPair> sub;
                sub.reserve(max_q);
                for (size_t i = 0; i < max_q; ++i) {
                    sub.push_back(queries[(i * queries.size()) / max_q]);
                }
                queries = std::move(sub);
            }
        } else {
            const size_t s = vm["start"].as<size_t>();
            const size_t t = vm["goal"].as<size_t>();
            if (s == 0 || t == 0) throw std::runtime_error("Must supply --queries-file or --start and --goal");
            queries.push_back({"q1", s, t, "default"});
        }

        const auto h_families = split_csv(vm["heuristics"].as<std::string>());
        const auto solvers = split_csv(vm["solvers"].as<std::string>());
        const auto k_ladder = parse_size_list(vm["k-ladder"].as<std::string>());
        const auto apex_eps = parse_double_list(vm["apex-eps"].as<std::string>());
        const size_t dh_L = vm["dh-landmarks"].as<size_t>();
        const size_t dh_act = vm["dh-active"].as<size_t>();
        const double dh_eps = vm["dh-eps"].as<double>();
        const size_t dh_cap = vm["dh-kdt-cap"].as<size_t>();
        const bool dh_mo_lm = (vm["dh-landmark-mode"].as<std::string>() != "fps_sum");
        const size_t dh_reps = vm["dh-max-reps"].as<size_t>();
        const unsigned int timeout_s = vm["timeout"].as<unsigned int>();
        const unsigned int build_timeout_s = vm["build-timeout"].as<unsigned int>();
        const std::string cache_dir = vm["cache-dir"].as<std::string>();
        const std::string dump_dir = vm["dump-mvh-dir"].as<std::string>();
        const std::string out_csv = vm["out-csv"].as<std::string>();
        const bool fail_mismatch = vm["fail-on-mismatch"].as<bool>();

        write_csv_header_if_needed(out_csv);

        switch (graph.num_objectives) {
            case 2: execute_sweep<2>(graph, map_id, domain, queries, h_families, solvers, k_ladder, apex_eps, dh_L, dh_act, dh_eps, dh_cap, dh_mo_lm, dh_reps, timeout_s, build_timeout_s, cache_dir, out_csv, dump_dir, fail_mismatch); break;
            case 3: execute_sweep<3>(graph, map_id, domain, queries, h_families, solvers, k_ladder, apex_eps, dh_L, dh_act, dh_eps, dh_cap, dh_mo_lm, dh_reps, timeout_s, build_timeout_s, cache_dir, out_csv, dump_dir, fail_mismatch); break;
            case 4: execute_sweep<4>(graph, map_id, domain, queries, h_families, solvers, k_ladder, apex_eps, dh_L, dh_act, dh_eps, dh_cap, dh_mo_lm, dh_reps, timeout_s, build_timeout_s, cache_dir, out_csv, dump_dir, fail_mismatch); break;
            case 5: execute_sweep<5>(graph, map_id, domain, queries, h_families, solvers, k_ladder, apex_eps, dh_L, dh_act, dh_eps, dh_cap, dh_mo_lm, dh_reps, timeout_s, build_timeout_s, cache_dir, out_csv, dump_dir, fail_mismatch); break;
            case 6: execute_sweep<6>(graph, map_id, domain, queries, h_families, solvers, k_ladder, apex_eps, dh_L, dh_act, dh_eps, dh_cap, dh_mo_lm, dh_reps, timeout_s, build_timeout_s, cache_dir, out_csv, dump_dir, fail_mismatch); break;
            default: throw std::runtime_error("Unsupported objective count M=" + std::to_string(graph.num_objectives));
        }

        std::cout << "DONE map=" << map_id << " M=" << graph.num_objectives
                  << " V=" << graph.num_states << " queries=" << queries.size() << "\n";
        return 0;
    } catch (const std::exception& ex) {
        std::cerr << "ERROR: " << ex.what() << "\n";
        return 1;
    }
}
