#ifndef FAST_MVH_MVH_BUILDERS_H
#define FAST_MVH_MVH_BUILDERS_H

// Canonical Graph Loader, Upgraded Corridor-Bounded FAST_APEX_MVH,
// Upgraded FAST-MO-DH V3 (HighResSpatialKDT + Pillar A Top-K + Bidirectional DH +
// Sign-Asymmetric M-path subtraction), Universal Admissible K-d comin Cap,
// Fast Binary .bmvh/.bdh Cache I/O, and Self-Contained Solution SHA-256.

#include "data_structures/adjacency_matrix.h"
#include "definitions.h"
#include "fast_mvh/kdtree/hybrid_frontier.h"
#include "fast_mvh/solvers/boa_mvh.h"
#include "parser.h"

#include <algorithm>
#include <array>
#include <chrono>
#include <cmath>
#include <cstdint>
#include <cstdlib>
#include <cstring>
#include <filesystem>
#include <fstream>
#include <iomanip>
#include <iostream>
#include <limits>
#include <queue>
#include <sstream>
#include <stdexcept>
#include <string>
#include <vector>

namespace fast_mvh {

namespace fs = std::filesystem;

enum class GraphMode { DIRECTED, UNDIRECTED, MAYA_COMPAT };

struct LoadedGraph {
    AdjacencyMatrix fwd;
    AdjacencyMatrix rev;
    size_t num_states = 0;
    size_t num_objectives = 0;
    size_t num_edges = 0;
    GraphMode mode = GraphMode::DIRECTED;

    static LoadedGraph load(const std::string& dir,
                            const std::vector<size_t>& objectives,
                            GraphMode mode) {
        LoadedGraph g;
        g.mode = mode;

        if (mode == GraphMode::MAYA_COMPAT) {
            g.fwd = Parser(dir, objectives).default_graph();
            g.rev = g.fwd;
            g.num_states = g.fwd.size();
            g.num_objectives = g.fwd.num_of_objectives;
            for (size_t u = 1; u <= g.num_states; ++u) g.num_edges += g.fwd[u].size();
            return g;
        }

        std::vector<fs::path> all_files;
        for (const auto& entry : fs::directory_iterator(dir)) {
            if (entry.path().extension() == ".gr") all_files.push_back(entry.path());
        }
        std::sort(all_files.begin(), all_files.end());
        if (all_files.empty()) {
            throw std::runtime_error("No .gr files found in: " + dir);
        }

        std::vector<fs::path> selected;
        if (objectives.empty()) {
            selected = all_files;
        } else {
            for (size_t idx : objectives) {
                if (idx >= all_files.size()) {
                    throw std::runtime_error("Objective index out of range in: " + dir);
                }
                selected.push_back(all_files[idx]);
            }
        }

        const size_t M = selected.size();
        static constexpr size_t BUF_SZ = 1u << 20;
        std::vector<std::vector<char>> bufs(M, std::vector<char>(BUF_SZ));
        std::vector<std::ifstream> streams(M);
        for (size_t i = 0; i < M; ++i) {
            streams[i].rdbuf()->pubsetbuf(bufs[i].data(), BUF_SZ);
            streams[i].open(selected[i]);
            if (!streams[i]) {
                throw std::runtime_error("Cannot open graph file: " + selected[i].string());
            }
        }

        std::vector<Edge> edges;
        std::vector<Edge> rev_edges;
        size_t max_node = 0;
        std::vector<std::string> lines(M);

        auto parse_arc = [](const std::string& ln, size_t& s, size_t& t, size_t& c) -> bool {
            const char* p = ln.c_str();
            while (*p == ' ' || *p == '\t') ++p;
            if (*p != 'a') return false;
            char* end = nullptr;
            s = std::strtoull(p + 1, &end, 10);
            t = std::strtoull(end, &end, 10);
            c = std::strtoull(end, nullptr, 10);
            return true;
        };

        while (true) {
            bool eof = false;
            for (size_t i = 0; i < M; ++i) {
                if (!std::getline(streams[i], lines[i])) {
                    eof = true;
                    break;
                }
            }
            if (eof) break;

            size_t s0 = 0, t0 = 0, c0 = 0;
            if (!parse_arc(lines[0], s0, t0, c0)) continue;

            std::vector<size_t> costs(M);
            costs[0] = c0;
            for (size_t i = 1; i < M; ++i) {
                size_t si = 0, ti = 0, ci = 0;
                while (true) {
                    if (parse_arc(lines[i], si, ti, ci)) break;
                    if (!std::getline(streams[i], lines[i])) {
                        throw std::runtime_error("Graph files out of sync (EOF)");
                    }
                }
                if (si != s0 || ti != t0) {
                    throw std::runtime_error("Graph files out of sync at edge " + std::to_string(s0) + "->" + std::to_string(t0));
                }
                costs[i] = ci;
            }
            max_node = std::max({max_node, s0, t0});
            edges.emplace_back(s0, t0, costs);
            rev_edges.emplace_back(t0, s0, std::move(costs));
        }

        if (edges.empty()) throw std::runtime_error("No edges parsed in: " + dir);

        const bool sym = (mode == GraphMode::UNDIRECTED);
        g.fwd = AdjacencyMatrix(max_node, edges, sym);
        g.rev = sym ? g.fwd : AdjacencyMatrix(max_node, rev_edges, false);
        g.num_states = max_node;
        g.num_objectives = M;
        g.num_edges = edges.size();
        return g;
    }
};

// Self-contained SHA-256 over sorted Pareto solution vectors ("c0,c1,...\n")
inline std::string sha256_solutions(std::vector<std::vector<size_t>> sols) {
    std::sort(sols.begin(), sols.end());
    sols.erase(std::unique(sols.begin(), sols.end()), sols.end());

    std::string payload;
    payload.reserve(sols.size() * 24);
    for (const auto& v : sols) {
        for (size_t i = 0; i < v.size(); ++i) {
            if (i > 0) payload.push_back(',');
            payload += std::to_string(v[i]);
        }
        payload.push_back('\n');
    }

    static constexpr uint32_t K[64] = {
        0x428a2f98u, 0x71374491u, 0xb5c0fbcfu, 0xe9b5dba5u, 0x3956c25bu, 0x59f111f1u, 0x923f82a4u, 0xab1c5ed5u,
        0xd807aa98u, 0x12835b01u, 0x243185beu, 0x550c7dc3u, 0x72be5d74u, 0x80deb1feu, 0x9bdc06a7u, 0xc19bf174u,
        0xe49b69c1u, 0xefbe4786u, 0x0fc19dc6u, 0x240ca1ccu, 0x2de92c6fu, 0x4a7484aau, 0x5cb0a9dcu, 0x76f988dau,
        0x983e5152u, 0xa831c66du, 0xb00327c8u, 0xbf597fc7u, 0xc6e00bf3u, 0xd5a79147u, 0x06ca6351u, 0x14292967u,
        0x27b70a85u, 0x2e1b2138u, 0x4d2c6dfcu, 0x53380d13u, 0x650a7354u, 0x766a0abbu, 0x81c2c92eu, 0x92722c85u,
        0xa2bfe8a1u, 0xa81a664bu, 0xc24b8b70u, 0xc76c51a3u, 0xd192e819u, 0xd6990624u, 0xf40e3585u, 0x106aa070u,
        0x19a4c116u, 0x1e376c08u, 0x2748774cu, 0x34b0bcb5u, 0x391c0cb3u, 0x4ed8aa4au, 0x5b9cca4fu, 0x682e6ff3u,
        0x748f82eeu, 0x78a5636fu, 0x84c87814u, 0x8cc70208u, 0x90befffau, 0xa4506cebu, 0xbef9a3f7u, 0xc67178f2u};

    uint32_t H[8] = {
        0x6a09e667u, 0xbb67ae85u, 0x3c6ef372u, 0xa54ff53au,
        0x510e527fu, 0x9b05688cu, 0x1f83d9abu, 0x5be0cd19u};

    const uint64_t bit_len = static_cast<uint64_t>(payload.size()) * 8ULL;
    std::vector<uint8_t> msg(payload.begin(), payload.end());
    msg.push_back(0x80);
    while ((msg.size() % 64) != 56) msg.push_back(0x00);
    for (int i = 7; i >= 0; --i) msg.push_back(static_cast<uint8_t>((bit_len >> (i * 8)) & 0xFFu));

    auto rotr = [](uint32_t x, uint32_t n) noexcept -> uint32_t { return (x >> n) | (x << (32u - n)); };
    for (size_t off = 0; off < msg.size(); off += 64) {
        uint32_t w[64];
        for (int i = 0; i < 16; ++i) {
            w[i] = (static_cast<uint32_t>(msg[off + i * 4]) << 24) |
                   (static_cast<uint32_t>(msg[off + i * 4 + 1]) << 16) |
                   (static_cast<uint32_t>(msg[off + i * 4 + 2]) << 8) |
                   static_cast<uint32_t>(msg[off + i * 4 + 3]);
        }
        for (int i = 16; i < 64; ++i) {
            const uint32_t s0 = rotr(w[i - 15], 7) ^ rotr(w[i - 15], 18) ^ (w[i - 15] >> 3);
            const uint32_t s1 = rotr(w[i - 2], 17) ^ rotr(w[i - 2], 19) ^ (w[i - 2] >> 10);
            w[i] = w[i - 16] + s0 + w[i - 7] + s1;
        }
        uint32_t a = H[0], b = H[1], c = H[2], d = H[3], e = H[4], f = H[5], g = H[6], h = H[7];
        for (int i = 0; i < 64; ++i) {
            const uint32_t S1 = rotr(e, 6) ^ rotr(e, 11) ^ rotr(e, 25);
            const uint32_t ch = (e & f) ^ ((~e) & g);
            const uint32_t t1 = h + S1 + ch + K[i] + w[i];
            const uint32_t S0 = rotr(a, 2) ^ rotr(a, 13) ^ rotr(a, 22);
            const uint32_t maj = (a & b) ^ (a & c) ^ (b & c);
            const uint32_t t2 = S0 + maj;
            h = g; g = f; f = e; e = d + t1; d = c; c = b; b = a; a = t1 + t2;
        }
        H[0] += a; H[1] += b; H[2] += c; H[3] += d; H[4] += e; H[5] += f; H[6] += g; H[7] += h;
    }

    std::ostringstream oss;
    oss << std::hex << std::setfill('0');
    for (int i = 0; i < 2; ++i) oss << std::setw(8) << H[i];
    return oss.str();  // 16-char canonical SHA-256 prefix
}

// Fast 1D Dijkstra per objective from `root` on `adj`, returning ideal lower-bound vectors
// and M full realizable path costs from `root` to `probe_target`.
template <int D>
struct IdealAndPaths {
    std::vector<std::array<size_t, D>> ideal;
    std::vector<std::array<size_t, D>> extreme_paths_to_probe;
};

template <int D>
inline IdealAndPaths<D> compute_ideal_and_paths(const AdjacencyMatrix& adj,
                                                size_t root,
                                                size_t probe_target = 0) {
    const size_t n_states = adj.size();
    IdealAndPaths<D> res;
    res.ideal.assign(n_states + 1, {});
    for (auto& v : res.ideal) v.fill(INF_COST_2D);
    if (root == 0 || root > n_states) return res;

    struct QNode {
        size_t d;
        uint32_t u;
        bool operator>(const QNode& o) const noexcept { return d > o.d; }
    };
    std::vector<size_t> dist(n_states + 1);
    std::vector<uint32_t> parent(n_states + 1, 0);
    std::vector<std::array<size_t, D>> parent_edge(n_states + 1);

    for (int m = 0; m < D; ++m) {
        std::fill(dist.begin(), dist.end(), INF_COST_2D);
        if (probe_target > 0) std::fill(parent.begin(), parent.end(), 0);
        std::priority_queue<QNode, std::vector<QNode>, std::greater<QNode>> pq;
        dist[root] = 0;
        pq.push({0, static_cast<uint32_t>(root)});

        while (!pq.empty()) {
            const auto [du, u] = pq.top();
            pq.pop();
            if (du > dist[u]) continue;
            for (const auto& e : adj[u]) {
                const uint32_t v = static_cast<uint32_t>(e.target);
                const size_t nd = du + e.cost[m];
                if (nd < dist[v]) {
                    dist[v] = nd;
                    if (probe_target > 0) {
                        parent[v] = u;
                        for (int k = 0; k < D; ++k) parent_edge[v][k] = e.cost[k];
                    }
                    pq.push({nd, v});
                }
            }
        }
        for (size_t s = 1; s <= n_states; ++s) res.ideal[s][m] = dist[s];

        if (probe_target > 0 && probe_target <= n_states && dist[probe_target] < INF_COST_2D) {
            std::array<size_t, D> path_cost{};
            uint32_t cur = static_cast<uint32_t>(probe_target);
            while (cur != root && parent[cur] != 0) {
                for (int k = 0; k < D; ++k) path_cost[k] += parent_edge[cur][k];
                cur = parent[cur];
            }
            if (cur == root) res.extreme_paths_to_probe.push_back(path_cost);
        }
    }
    return res;
}

template <int D>
inline bool vec_weakly_dom(const std::array<size_t, D>& a, const std::array<size_t, D>& b) noexcept {
    for (int k = 0; k < D; ++k) if (a[k] > b[k]) return false;
    return true;
}

template <int D>
inline bool vec_strictly_dom(const std::array<size_t, D>& a, const std::array<size_t, D>& b) noexcept {
    bool lt = false;
    for (int k = 0; k < D; ++k) {
        if (a[k] > b[k]) return false;
        if (a[k] < b[k]) lt = true;
    }
    return lt;
}

template <int D>
inline std::vector<std::array<size_t, D>> pareto_filter_arr(std::vector<std::array<size_t, D>> pts) {
    if (pts.size() <= 1) return pts;
    std::sort(pts.begin(), pts.end());
    pts.erase(std::unique(pts.begin(), pts.end()), pts.end());
    std::vector<std::array<size_t, D>> nd;
    nd.reserve(pts.size());
    if constexpr (D == 2) {
        size_t min_y = std::numeric_limits<size_t>::max();
        for (const auto& p : pts) {
            if (p[1] < min_y) {
                min_y = p[1];
                nd.push_back(p);
            }
        }
        return nd;
    } else {
        for (const auto& p : pts) {
            bool dom = false;
            for (const auto& q : nd) {
                if (vec_weakly_dom<D>(q, p)) {
                    dom = true;
                    break;
                }
            }
            if (!dom) nd.push_back(p);
        }
        return nd;
    }
}

template <int D>
inline std::vector<std::array<size_t, D>> ndcomax_arr(const std::vector<std::array<size_t, D>>& A,
                                                      const std::vector<std::array<size_t, D>>& B) {
    if (A.empty()) return B;
    if (B.empty()) return A;
    if constexpr (D == 2) {
        auto is_strict_pareto_2d = [](const std::vector<std::array<size_t, D>>& v) noexcept {
            for (size_t k = 1; k < v.size(); ++k) {
                if (v[k][0] <= v[k - 1][0] || v[k][1] >= v[k - 1][1]) return false;
            }
            return true;
        };
        std::vector<std::array<size_t, D>> Aa_buf, Bb_buf;
        const auto& Aa = is_strict_pareto_2d(A) ? A : (Aa_buf = pareto_filter_arr<D>(A));
        const auto& Bb = is_strict_pareto_2d(B) ? B : (Bb_buf = pareto_filter_arr<D>(B));
        std::vector<std::array<size_t, D>> raw;
        raw.reserve(Aa.size() + Bb.size());
        size_t j = 0;
        for (size_t i = 0; i < Aa.size(); ++i) {
            while (j < Bb.size() && Bb[j][0] <= Aa[i][0]) ++j;
            if (j > 0) raw.push_back({Aa[i][0], std::max(Aa[i][1], Bb[j - 1][1])});
        }
        size_t i = 0;
        for (size_t jj = 0; jj < Bb.size(); ++jj) {
            while (i < Aa.size() && Aa[i][0] <= Bb[jj][0]) ++i;
            if (i > 0) raw.push_back({Bb[jj][0], std::max(Aa[i - 1][1], Bb[jj][1])});
        }
        return pareto_filter_arr<D>(std::move(raw));
    } else {
        std::vector<std::array<size_t, D>> raw;
        raw.reserve(A.size() * B.size());
        for (const auto& a : A) {
            for (const auto& b : B) {
                std::array<size_t, D> c;
                for (int k = 0; k < D; ++k) c[k] = std::max(a[k], b[k]);
                raw.push_back(c);
            }
        }
        return pareto_filter_arr<D>(std::move(raw));
    }
}

// Upgraded High-Resolution Spatial K-d Tree Compression (from exp_fast_mo_dh_v3.cpp):
// Recursively splits the leaf bucket with largest max normalized spread into <= C buckets,
// returning exact admissible comin (`lower_bounds`) + physically realizable closest `upper_reps`.
template <int D>
struct HighResSpatialKDT {
    std::vector<std::array<size_t, D>> lower_bounds;
    std::vector<std::array<size_t, D>> upper_reps;
    std::array<size_t, D> root_hi_lo{};
    std::array<size_t, D> root_lo_rep{};

    void recompute_root_bounds() {
        if (lower_bounds.empty()) return;
        root_hi_lo = lower_bounds[0];
        root_lo_rep = upper_reps[0];
        for (size_t i = 1; i < lower_bounds.size(); ++i) {
            for (int k = 0; k < D; ++k) {
                root_hi_lo[k] = std::max(root_hi_lo[k], lower_bounds[i][k]);
                root_lo_rep[k] = std::min(root_lo_rep[k], upper_reps[i][k]);
            }
        }
    }

    void compress(const std::vector<std::array<size_t, D>>& pts, size_t max_cap) {
        compress_pairs(pts, pts, max_cap);
    }

    void compress_pairs(const std::vector<std::array<size_t, D>>& lb_pts,
                        const std::vector<std::array<size_t, D>>& ub_pts,
                        size_t max_cap) {
        lower_bounds.clear();
        upper_reps.clear();
        const size_t n = lb_pts.size();
        if (n == 0 || ub_pts.size() != n) return;
        if (max_cap == 0 || n <= max_cap) {
            lower_bounds = lb_pts;
            upper_reps = ub_pts;
            recompute_root_bounds();
            return;
        }
        if (max_cap == 1) {
            std::array<size_t, D> lo = lb_pts[0];
            size_t best_ub_idx = 0;
            size_t best_sum = 0;
            for (int k = 0; k < D; ++k) best_sum += ub_pts[0][k];
            for (size_t i = 1; i < n; ++i) {
                size_t s = 0;
                for (int k = 0; k < D; ++k) {
                    lo[k] = std::min(lo[k], lb_pts[i][k]);
                    s += ub_pts[i][k];
                }
                if (s < best_sum) {
                    best_sum = s;
                    best_ub_idx = i;
                }
            }
            lower_bounds.push_back(lo);
            upper_reps.push_back(ub_pts[best_ub_idx]);
            recompute_root_bounds();
            return;
        }

        // Compute global spread per coordinate so axis selection is scale-normalized
        std::array<size_t, D> glo = lb_pts[0], ghi = lb_pts[0];
        for (const auto& p : lb_pts) {
            for (int k = 0; k < D; ++k) {
                glo[k] = std::min(glo[k], p[k]);
                ghi[k] = std::max(ghi[k], p[k]);
            }
        }
        std::array<double, D> inv_scale{};
        for (int k = 0; k < D; ++k) {
            const size_t sp = ghi[k] - glo[k];
            inv_scale[k] = sp > 0 ? 1.0 / static_cast<double>(sp) : 0.0;
        }

        struct Item {
            std::array<size_t, D> lb;
            std::array<size_t, D> ub;
        };
        struct Bucket {
            std::vector<Item> items;
            std::array<size_t, D> lo{};
            std::array<size_t, D> hi{};
            int split_dim = 0;
            double norm_spread = -1.0;

            void analyze(const std::array<double, D>& iscale) {
                lo = items[0].lb;
                hi = items[0].lb;
                for (size_t i = 1; i < items.size(); ++i) {
                    for (int k = 0; k < D; ++k) {
                        lo[k] = std::min(lo[k], items[i].lb[k]);
                        hi[k] = std::max(hi[k], items[i].lb[k]);
                    }
                }
                norm_spread = -1.0;
                split_dim = 0;
                for (int k = 0; k < D; ++k) {
                    const double ns = static_cast<double>(hi[k] - lo[k]) * iscale[k];
                    if (ns > norm_spread) {
                        norm_spread = ns;
                        split_dim = k;
                    }
                }
            }
        };
        struct BucketCmp {
            bool operator()(const Bucket& a, const Bucket& b) const noexcept {
                return a.norm_spread < b.norm_spread;
            }
        };

        std::priority_queue<Bucket, std::vector<Bucket>, BucketCmp> pq;
        Bucket root;
        root.items.reserve(n);
        for (size_t i = 0; i < n; ++i) root.items.push_back({lb_pts[i], ub_pts[i]});
        root.analyze(inv_scale);
        pq.push(std::move(root));

        while (pq.size() < max_cap) {
            Bucket top = pq.top();
            if (top.items.size() <= 1 || top.norm_spread <= 0.0) break;
            pq.pop();

            const int d = top.split_dim;
            const size_t mid = top.items.size() / 2;
            std::nth_element(top.items.begin(), top.items.begin() + mid, top.items.end(),
                             [d](const Item& a, const Item& b) {
                                 return a.lb[d] < b.lb[d];
                             });

            Bucket left, right;
            left.items.assign(std::make_move_iterator(top.items.begin()),
                              std::make_move_iterator(top.items.begin() + mid));
            right.items.assign(std::make_move_iterator(top.items.begin() + mid),
                               std::make_move_iterator(top.items.end()));
            left.analyze(inv_scale);
            right.analyze(inv_scale);
            pq.push(std::move(left));
            pq.push(std::move(right));
        }

        while (!pq.empty()) {
            const Bucket& leaf = pq.top();
            lower_bounds.push_back(leaf.lo);
            size_t best_idx = 0;
            double best_d2 = std::numeric_limits<double>::max();
            for (size_t i = 0; i < leaf.items.size(); ++i) {
                double d2 = 0.0;
                for (int k = 0; k < D; ++k) {
                    const double diff = static_cast<double>(leaf.items[i].lb[k] - leaf.lo[k]) * inv_scale[k];
                    d2 += diff * diff;
                }
                if (d2 < best_d2) {
                    best_d2 = d2;
                    best_idx = i;
                }
            }
            upper_reps.push_back(leaf.items[best_idx].ub);
            pq.pop();
        }
        recompute_root_bounds();
    }
};

template <int D>
inline std::vector<std::array<size_t, D>> ndcomax_arr_bounded(
    std::vector<std::array<size_t, D>> A,
    std::vector<std::array<size_t, D>> B,
    const std::array<size_t, D>& floor_vec,
    size_t inter_cap,
    size_t max_prod = 8192) {
    if (A.empty()) return B;
    if (B.empty()) return A;
    auto compress_clamp = [&](std::vector<std::array<size_t, D>>& v, size_t cap) {
        if (cap == 0 || v.size() <= cap) return;
        HighResSpatialKDT<D> kdt;
        kdt.compress(v, cap);
        for (auto& lb : kdt.lower_bounds) {
            for (int k = 0; k < D; ++k) lb[k] = std::max(lb[k], floor_vec[k]);
        }
        v = pareto_filter_arr<D>(std::move(kdt.lower_bounds));
    };
    if constexpr (D > 2) {
        if (A.size() > 0 && B.size() > max_prod / A.size()) {
            size_t side_cap = static_cast<size_t>(std::sqrt(static_cast<double>(max_prod)));
            side_cap = std::max<size_t>(16, side_cap);
            compress_clamp(A, side_cap);
            compress_clamp(B, std::max<size_t>(16, max_prod / std::max<size_t>(1, A.size())));
        }
    }
    auto res = ndcomax_arr<D>(A, B);
    compress_clamp(res, inter_cap);
    return res;
}

// Universal admissible K-d comin capping: derives H_K from any base MultiValuedHeuristic.
// K_cap == 1 -> {ideal[s]}; K_cap == 0 -> unbounded Pareto-filtered lex-sorted; else <= K_cap.
template <int D>
inline MultiValuedHeuristic cap_mvh_kdt(const MultiValuedHeuristic& base,
                                        const std::vector<std::array<size_t, D>>& ideal,
                                        size_t target,
                                        size_t K_cap) {
    const size_t n_states = ideal.size() - 1;
    MultiValuedHeuristic out(n_states + 1);
    std::vector<std::array<size_t, D>> arr;
    HighResSpatialKDT<D> kdt;

    for (size_t s = 1; s <= n_states; ++s) {
        if (s == target) {
            out[s] = {std::vector<size_t>(D, 0)};
            continue;
        }
        if (ideal[s][0] >= INF_COST_2D) continue;
        if (K_cap == 1 || s >= base.size() || base[s].empty()) {
            out[s] = {std::vector<size_t>(ideal[s].begin(), ideal[s].end())};
            continue;
        }

        arr.clear();
        arr.reserve(base[s].size());
        for (const auto& v : base[s]) {
            if (v.size() < static_cast<size_t>(D)) continue;
            std::array<size_t, D> a;
            for (int k = 0; k < D; ++k) a[k] = std::max(v[k], ideal[s][k]);
            arr.push_back(a);
        }
        arr = pareto_filter_arr<D>(std::move(arr));
        if (arr.empty()) {
            out[s] = {std::vector<size_t>(ideal[s].begin(), ideal[s].end())};
            continue;
        }

        if (K_cap > 0 && arr.size() > K_cap) {
            kdt.compress(arr, K_cap);
            for (auto& lb : kdt.lower_bounds) {
                for (int k = 0; k < D; ++k) lb[k] = std::max(lb[k], ideal[s][k]);
            }
            arr = pareto_filter_arr<D>(std::move(kdt.lower_bounds));
        }

        out[s].reserve(arr.size());
        for (const auto& a : arr) out[s].emplace_back(a.begin(), a.end());
    }
    return out;
}

template <int D>
inline void compute_mvh_stats(const MultiValuedHeuristic& mvh,
                              size_t n_states,
                              size_t& out_max_k,
                              size_t& out_total_vecs,
                              double& out_avg_k) {
    out_max_k = 0;
    out_total_vecs = 0;
    size_t non_empty = 0;
    for (size_t s = 1; s <= n_states && s < mvh.size(); ++s) {
        const size_t k = mvh[s].size();
        if (k > 0) {
            ++non_empty;
            out_total_vecs += k;
            if (k > out_max_k) out_max_k = k;
        }
    }
    out_avg_k = non_empty > 0 ? static_cast<double>(out_total_vecs) / static_cast<double>(non_empty) : 0.0;
}

// Upgraded Corridor-Bounded FAST_APEX_MVH<D>:
// Uses O(1) min_g2 at D=2 and HybridFrontier<D> at D>=3 + strict corridor upper-bound pruning.
template <int D>
struct ApexBuildResult {
    MultiValuedHeuristic mvh;
    MultiValuedHeuristic upper_reps;
    double build_time_ms = 0.0;
    size_t max_k = 0;
    size_t total_vecs = 0;
    double avg_k = 0.0;
    bool timeout = false;
};

template <int D>
inline ApexBuildResult<D> build_corridor_apex_mvh(const AdjacencyMatrix& search_adj,
                                                  const AdjacencyMatrix& opp_adj,
                                                  size_t probe_source,
                                                  size_t root_target,
                                                  double eps_val,
                                                  unsigned int timeout_s) {
    ApexBuildResult<D> res;
    const auto t0 = std::chrono::steady_clock::now();
    const size_t n_states = search_adj.size();
    res.mvh.resize(n_states + 1);
    res.upper_reps.resize(n_states + 1);
    if (root_target == 0 || root_target > n_states) return res;

    // 1. Ideal tables + strict corridor upper bounds U
    std::vector<std::array<size_t, D>> opp_ideal;
    std::vector<std::array<size_t, D>> upper_sols;
    if (probe_source > 0 && probe_source <= n_states) {
        auto fp = compute_ideal_and_paths<D>(opp_adj, probe_source, root_target);
        opp_ideal = std::move(fp.ideal);
        upper_sols = pareto_filter_arr<D>(std::move(fp.extreme_paths_to_probe));
    } else {
        opp_ideal.assign(n_states + 1, {});
    }
    auto bp = compute_ideal_and_paths<D>(search_adj, root_target, probe_source);
    const auto& self_ideal = bp.ideal;
    for (const auto& p : bp.extreme_paths_to_probe) upper_sols.push_back(p);
    upper_sols = pareto_filter_arr<D>(std::move(upper_sols));

    auto strictly_pruned_corridor = [&](size_t s, const std::array<size_t, D>& apex) -> bool {
        if (upper_sols.empty()) return false;
        if (opp_ideal[s][0] >= INF_COST_2D) return true;
        std::array<size_t, D> f;
        for (int k = 0; k < D; ++k) f[k] = opp_ideal[s][k] + apex[k];
        for (const auto& u : upper_sols) {
            if (vec_strictly_dom<D>(u, f)) return true;
        }
        return false;
    };

    const bool exact_mode = (eps_val <= 1e-12);
    const double one_plus_eps = 1.0 + eps_val;

    struct ApexPair {
        std::array<size_t, D> apex{};
        std::array<size_t, D> rep{};
        uint32_t id = 0;
        bool active = true;
    };
    struct QItem {
        std::array<size_t, D> apex{};
        uint32_t pair_idx = 0;
        bool operator>(const QItem& o) const noexcept { return apex > o.apex; }
    };

    std::vector<ApexPair> pool;
    pool.reserve(1 << 15);
    std::vector<QItem> qbuf;
    qbuf.reserve(1 << 15);
    std::priority_queue<QItem, std::vector<QItem>, std::greater<QItem>> pq(std::greater<QItem>{}, std::move(qbuf));

    std::vector<std::vector<uint32_t>> open_at(n_states + 1);
    std::vector<std::vector<std::array<size_t, D>>> closed_apex(n_states + 1);
    std::vector<std::vector<std::array<size_t, D>>> closed_rep(n_states + 1);

    // Truncated closed sets for O(1) / KDT dominance checks
    std::vector<size_t> min_g2;
    std::vector<HybridFrontier<D>> frontiers;
    if constexpr (D == 2) {
        min_g2.assign(n_states + 1, INF_COST_2D);
    } else {
        PromotionPolicy pol{8, 64, 1};
        frontiers.assign(n_states + 1, HybridFrontier<D>(pol));
    }

    auto dom_tr_closed = [&](size_t s, const std::array<size_t, D>& a) -> bool {
        if constexpr (D == 2) {
            return a[1] >= min_g2[s];
        } else {
            uint64_t dummy = 0;
            return frontiers[s].dominated_tr(a.data(), dummy);
        }
    };
    auto update_tr_closed = [&](size_t s, const std::array<size_t, D>& a) {
        if constexpr (D == 2) {
            if (a[1] < min_g2[s]) min_g2[s] = a[1];
        } else {
            uint64_t dummy = 0;
            frontiers[s].update(a.data(), dummy);
        }
    };

    auto try_merge_pair = [&](std::array<size_t, D>& dst_apex,
                              std::array<size_t, D>& dst_rep,
                              const std::array<size_t, D>& src_apex,
                              const std::array<size_t, D>& src_rep) -> bool {
        std::array<size_t, D> new_apex;
        for (int k = 0; k < D; ++k) new_apex[k] = std::min(dst_apex[k], src_apex[k]);
        bool d_ok = true, s_ok = true;
        for (int k = 0; k < D; ++k) {
            const double lim = one_plus_eps * static_cast<double>(new_apex[k]);
            if (static_cast<double>(dst_rep[k]) > lim) d_ok = false;
            if (static_cast<double>(src_rep[k]) > lim) s_ok = false;
        }
        if (!d_ok && !s_ok) return false;
        dst_apex = new_apex;
        if (s_ok && !d_ok) dst_rep = src_rep;
        return true;
    };

    {
        ApexPair root_p;
        root_p.id = static_cast<uint32_t>(root_target);
        pool.push_back(root_p);
        pq.push({root_p.apex, 0});
        if (!exact_mode) open_at[root_target].push_back(0);
    }

    size_t iter = 0;
    while (!pq.empty()) {
        if (timeout_s > 0 && (++iter & 2047u) == 0u) {
            if (std::chrono::duration<double>(std::chrono::steady_clock::now() - t0).count() >= static_cast<double>(timeout_s)) {
                res.timeout = true;
                break;
            }
        }
        const QItem top = pq.top();
        pq.pop();
        if (!pool[top.pair_idx].active) continue;

        const uint32_t u = pool[top.pair_idx].id;
        const auto cur_apex = pool[top.pair_idx].apex;
        const auto cur_rep = pool[top.pair_idx].rep;
        pool[top.pair_idx].active = false;

        if (strictly_pruned_corridor(u, cur_apex)) continue;
        if (dom_tr_closed(u, cur_apex)) continue;

        update_tr_closed(u, cur_apex);

        closed_apex[u].push_back(cur_apex);
        if (!exact_mode) closed_rep[u].push_back(cur_rep);

        for (const auto& e : search_adj[u]) {
            const uint32_t v = static_cast<uint32_t>(e.target);
            if (self_ideal[v][0] >= INF_COST_2D) continue;
            std::array<size_t, D> na;
            for (int k = 0; k < D; ++k) na[k] = cur_apex[k] + e.cost[k];
            if (strictly_pruned_corridor(v, na)) continue;
            if (dom_tr_closed(v, na)) continue;

            if (exact_mode) {
                const uint32_t pid = static_cast<uint32_t>(pool.size());
                pool.push_back({na, na, v, true});
                pq.push({na, pid});
            } else {
                std::array<size_t, D> nr;
                for (int k = 0; k < D; ++k) nr[k] = cur_rep[k] + e.cost[k];
                auto& lst = open_at[v];
                bool merged = false;
                for (size_t i = 0; i < lst.size();) {
                    ApexPair& ap = pool[lst[i]];
                    if (!ap.active) {
                        lst[i] = lst.back();
                        lst.pop_back();
                        continue;
                    }
                    std::array<size_t, D> old_a = ap.apex;
                    if (try_merge_pair(ap.apex, ap.rep, na, nr)) {
                        if (ap.apex != old_a) {
                            const auto new_a = ap.apex;
                            const auto new_r = ap.rep;
                            ap.active = false;
                            const uint32_t npid = static_cast<uint32_t>(pool.size());
                            pool.push_back({new_a, new_r, v, true});
                            lst[i] = npid;
                            pq.push({new_a, npid});
                        }
                        merged = true;
                        break;
                    }
                    ++i;
                }
                if (!merged) {
                    const uint32_t pid = static_cast<uint32_t>(pool.size());
                    pool.push_back({na, nr, v, true});
                    lst.push_back(pid);
                    pq.push({na, pid});
                }
            }
        }
    }

    // Materialize MVH + paired realizable upper_reps:
    // Clamp apex to self_ideal, Pareto-filter keeping lowest-sum realizable rep on duplicates,
    // fallback to {self_ideal[s]} (with empty upper_reps) outside corridor.
    for (size_t s = 1; s <= n_states; ++s) {
        if (s == root_target) {
            res.mvh[s] = {std::vector<size_t>(D, 0)};
            res.upper_reps[s] = {std::vector<size_t>(D, 0)};
            continue;
        }
        if (self_ideal[s][0] >= INF_COST_2D) continue;
        if (closed_apex[s].empty()) {
            res.mvh[s] = {std::vector<size_t>(self_ideal[s].begin(), self_ideal[s].end())};
            continue;
        }
        struct ARPair {
            std::array<size_t, D> a;
            std::array<size_t, D> r;
            size_t r_sum;
        };
        std::vector<ARPair> pairs;
        pairs.reserve(closed_apex[s].size());
        for (size_t i = 0; i < closed_apex[s].size(); ++i) {
            auto a = closed_apex[s][i];
            for (int k = 0; k < D; ++k) a[k] = std::max(a[k], self_ideal[s][k]);
            const auto& r = (!exact_mode && i < closed_rep[s].size()) ? closed_rep[s][i] : closed_apex[s][i];
            size_t rs = 0;
            for (int k = 0; k < D; ++k) rs += r[k];
            pairs.push_back({a, r, rs});
        }
        std::sort(pairs.begin(), pairs.end(), [](const ARPair& x, const ARPair& y) {
            if (x.a != y.a) return x.a < y.a;
            return x.r_sum < y.r_sum;
        });
        std::vector<ARPair> nd;
        nd.reserve(pairs.size());
        if constexpr (D == 2) {
            size_t min_y = std::numeric_limits<size_t>::max();
            size_t prev_x = std::numeric_limits<size_t>::max();
            for (const auto& p : pairs) {
                if (p.a[0] == prev_x) continue;  // lowest r_sum duplicate already kept by sort
                prev_x = p.a[0];
                if (p.a[1] < min_y) {
                    min_y = p.a[1];
                    nd.push_back(p);
                }
            }
        } else {
            for (const auto& p : pairs) {
                bool dom = false;
                for (const auto& q : nd) {
                    if (vec_weakly_dom<D>(q.a, p.a)) {
                        dom = true;
                        break;
                    }
                }
                if (!dom) nd.push_back(p);
            }
        }
        res.mvh[s].reserve(nd.size());
        res.upper_reps[s].reserve(nd.size());
        for (const auto& p : nd) {
            res.mvh[s].emplace_back(p.a.begin(), p.a.end());
            res.upper_reps[s].emplace_back(p.r.begin(), p.r.end());
        }
    }

    compute_mvh_stats<D>(res.mvh, n_states, res.max_k, res.total_vecs, res.avg_k);
    res.build_time_ms = std::chrono::duration<double, std::milli>(std::chrono::steady_clock::now() - t0).count();
    return res;
}

// Upgraded FAST-MO-DH V3 (Query-Agnostic Multi-Landmark Differential MVH):
// - Offline: Farthest-Point Sampling (FPS) selects L landmarks; for each landmark l,
//   stores fast eps_L-APEX lower-bound tables compressed with HighResSpatialKDT<D>
//   plus exact M-objective shortest path upper-bound vectors.
// - Online: Pillar A Top-K active landmark selection via fixed SIGNED root-box surplus,
//   corridor-restricted bidirectional subtraction clamped to ideal, ndcomax, and K-cap.
template <int D>
struct OfflineDHBank {
    struct LandmarkTable {
        size_t landmark = 0;
        std::vector<HighResSpatialKDT<D>> to_L;    // compressed lower/upper fronts u -> L
        std::vector<HighResSpatialKDT<D>> from_L;  // used only when directed
        bool same_dir = true;
    };
    size_t n_states = 0;
    size_t kdt_cap = 128;
    double eps_L = 0.05;
    std::vector<LandmarkTable> tables;
    double offline_time_ms = 0.0;
};

template <int D>
inline OfflineDHBank<D> build_offline_dh_bank(const AdjacencyMatrix& fwd_adj,
                                              const AdjacencyMatrix& rev_adj,
                                              bool directed,
                                              size_t num_landmarks,
                                              double eps_L,
                                              size_t kdt_cap,
                                              unsigned int timeout_per_landmark_s,
                                              bool mo_landmarks = true) {
    OfflineDHBank<D> bank;
    const auto t0 = std::chrono::steady_clock::now();
    const size_t n_states = fwd_adj.size();
    bank.n_states = n_states;
    bank.kdt_cap = kdt_cap;
    bank.eps_L = eps_L;
    if (n_states == 0 || num_landmarks == 0) return bank;

    // Auto-detect graph symmetry so undirected grids/maps skip duplicate from_L landmark builds
    bool is_symmetric = true;
    if (directed) {
        struct Sig {
            size_t tgt;
            std::array<size_t, D> c;
            bool operator<(const Sig& o) const noexcept {
                if (tgt != o.tgt) return tgt < o.tgt;
                return c < o.c;
            }
            bool operator==(const Sig& o) const noexcept {
                return tgt == o.tgt && c == o.c;
            }
        };
        std::vector<Sig> fa, fb;
        for (size_t s = 1; s <= n_states; ++s) {
            if (fwd_adj[s].size() != rev_adj[s].size()) {
                is_symmetric = false;
                break;
            }
            if (fwd_adj[s].empty()) continue;
            fa.clear();
            fb.clear();
            for (const auto& e : fwd_adj[s]) {
                Sig sg{e.target, {}};
                for (int k = 0; k < D; ++k) sg.c[k] = e.cost[k];
                fa.push_back(sg);
            }
            for (const auto& e : rev_adj[s]) {
                Sig sg{e.target, {}};
                for (int k = 0; k < D; ++k) sg.c[k] = e.cost[k];
                fb.push_back(sg);
            }
            if (fa.size() > 1) {
                std::sort(fa.begin(), fa.end());
                std::sort(fb.begin(), fb.end());
            }
            if (fa != fb) {
                is_symmetric = false;
                break;
            }
        }
    }
    const bool eff_directed = directed && !is_symmetric;

    num_landmarks = std::min(num_landmarks, n_states);
    std::vector<size_t> landmarks;
    landmarks.reserve(num_landmarks);
    std::vector<uint8_t> chosen(n_states + 1, 0);

    size_t cur = 1;
    // Ensure starting landmark has outgoing/incoming edges
    for (size_t s = 1; s <= n_states; ++s) {
        if (!fwd_adj[s].empty() && !rev_adj[s].empty()) {
            cur = s;
            break;
        }
    }

    if (!mo_landmarks) {
        std::vector<size_t> min_dist(n_states + 1, INF_COST_2D);
        for (size_t l_idx = 0; l_idx < num_landmarks; ++l_idx) {
            landmarks.push_back(cur);
            chosen[cur] = 1;
            min_dist[cur] = 0;
            auto ip = compute_ideal_and_paths<D>(rev_adj, cur, 0);
            size_t best_u = cur;
            size_t best_d = 0;
            for (size_t u = 1; u <= n_states; ++u) {
                if (ip.ideal[u][0] < INF_COST_2D) {
                    size_t dsum = 0;
                    for (int k = 0; k < D; ++k) dsum += ip.ideal[u][k];
                    if (dsum < min_dist[u]) min_dist[u] = dsum;
                }
                if (!chosen[u] && min_dist[u] < INF_COST_2D && min_dist[u] > best_d) {
                    best_d = min_dist[u];
                    best_u = u;
                }
            }
            cur = best_u;
            if (chosen[cur]) {
                for (size_t u = 1; u <= n_states; ++u) {
                    if (!chosen[u] && !fwd_adj[u].empty()) {
                        cur = u;
                        break;
                    }
                }
            }
        }
    } else {
        // V4 Multi-Objective Scale-Normalized + Conflict-Aware FPS with 1-step periphery burn-in
        auto norm_scales = [&](const std::vector<std::array<size_t, D>>& ideal) {
            std::array<double, D> inv{};
            for (int k = 0; k < D; ++k) {
                size_t mx = 0;
                for (size_t u = 1; u <= n_states; ++u) {
                    if (ideal[u][k] < INF_COST_2D && ideal[u][k] > mx) mx = ideal[u][k];
                }
                inv[k] = (mx > 0) ? (1.0 / static_cast<double>(mx)) : 0.0;
            }
            return inv;
        };
        {
            auto ip0 = compute_ideal_and_paths<D>(rev_adj, cur, 0);
            auto inv0 = norm_scales(ip0.ideal);
            double best_s = -1.0;
            size_t best_u = cur;
            for (size_t u = 1; u <= n_states; ++u) {
                if (ip0.ideal[u][0] >= INF_COST_2D || fwd_adj[u].empty()) continue;
                double s = 0.0;
                for (int k = 0; k < D; ++k) s += static_cast<double>(ip0.ideal[u][k]) * inv0[k];
                if (s > best_s) {
                    best_s = s;
                    best_u = u;
                }
            }
            cur = best_u;
        }
        constexpr double INF_D = 1e30;
        std::array<std::vector<double>, D> min_obj;
        for (int k = 0; k < D; ++k) min_obj[k].assign(n_states + 1, INF_D);
        std::vector<double> min_sum(n_states + 1, INF_D);
        std::vector<double> max_spread(n_states + 1, 0.0);

        for (size_t l_idx = 0; l_idx < num_landmarks; ++l_idx) {
            landmarks.push_back(cur);
            chosen[cur] = 1;
            min_sum[cur] = 0.0;
            for (int k = 0; k < D; ++k) min_obj[k][cur] = 0.0;
            if (l_idx + 1 == num_landmarks) break;

            auto ip = compute_ideal_and_paths<D>(rev_adj, cur, 0);
            auto inv = norm_scales(ip.ideal);
            for (size_t u = 1; u <= n_states; ++u) {
                if (ip.ideal[u][0] >= INF_COST_2D) continue;
                double ssum = 0.0, lo_n = INF_D, hi_n = -1.0;
                for (int k = 0; k < D; ++k) {
                    const double nk = static_cast<double>(ip.ideal[u][k]) * inv[k];
                    if (nk < min_obj[k][u]) min_obj[k][u] = nk;
                    ssum += nk;
                    if (nk < lo_n) lo_n = nk;
                    if (nk > hi_n) hi_n = nk;
                }
                if (ssum < min_sum[u]) min_sum[u] = ssum;
                const double sp = (hi_n > lo_n) ? (hi_n - lo_n) : 0.0;
                if (sp > max_spread[u]) max_spread[u] = sp;
            }

            const size_t phase = l_idx % static_cast<size_t>(D + 2);
            double best_score = -1.0;
            size_t best_u = cur;
            for (size_t u = 1; u <= n_states; ++u) {
                if (chosen[u] || min_sum[u] >= INF_D * 0.5 || fwd_adj[u].empty()) continue;
                double sc = 0.0;
                if (phase < static_cast<size_t>(D)) sc = min_obj[phase][u];
                else if (phase == static_cast<size_t>(D)) sc = min_sum[u];
                else sc = min_sum[u] * (0.25 + max_spread[u]);
                if (sc > best_score) {
                    best_score = sc;
                    best_u = u;
                }
            }
            cur = best_u;
            if (chosen[cur]) {
                for (size_t u = 1; u <= n_states; ++u) {
                    if (!chosen[u] && !fwd_adj[u].empty()) {
                        cur = u;
                        break;
                    }
                }
            }
        }
    }

    bank.tables.resize(landmarks.size());
    std::vector<std::array<size_t, D>> arr, rep_arr;
    auto fill_table = [&](const ApexBuildResult<D>& r, std::vector<HighResSpatialKDT<D>>& dst) {
        dst.resize(n_states + 1);
        for (size_t s = 1; s <= n_states; ++s) {
            arr.clear();
            rep_arr.clear();
            const size_t cnt = std::min(r.mvh[s].size(), r.upper_reps[s].size());
            for (size_t j = 0; j < cnt; ++j) {
                if (r.mvh[s][j].size() >= static_cast<size_t>(D) &&
                    r.upper_reps[s][j].size() >= static_cast<size_t>(D)) {
                    std::array<size_t, D> a, rep;
                    for (int k = 0; k < D; ++k) {
                        a[k] = r.mvh[s][j][k];
                        rep[k] = r.upper_reps[s][j][k];
                    }
                    arr.push_back(a);
                    rep_arr.push_back(rep);
                }
            }
            dst[s].compress_pairs(arr, rep_arr, kdt_cap);
        }
    };
    auto build_landmark_dir = [&](const AdjacencyMatrix& sadj,
                                  const AdjacencyMatrix& oadj,
                                  size_t lm,
                                  std::vector<HighResSpatialKDT<D>>& dst) {
        auto r = build_corridor_apex_mvh<D>(sadj, oadj, 0, lm, eps_L, timeout_per_landmark_s);
        const unsigned int fb_to = std::max<unsigned int>(3u, timeout_per_landmark_s / 2u);
        const double fb_ladder[3] = {0.02, 0.10, std::max(0.35, eps_L * 3.0)};
        for (double fe : fb_ladder) {
            if (!r.timeout) break;
            if (fe <= eps_L + 1e-9) continue;
            r = build_corridor_apex_mvh<D>(sadj, oadj, 0, lm, fe, fb_to);
        }
        if (!r.timeout) {
            fill_table(r, dst);
        } else {
            dst.assign(n_states + 1, HighResSpatialKDT<D>{});
        }
    };
    for (size_t i = 0; i < landmarks.size(); ++i) {
        auto& tbl = bank.tables[i];
        tbl.landmark = landmarks[i];
        tbl.same_dir = !eff_directed;

        build_landmark_dir(rev_adj, fwd_adj, landmarks[i], tbl.to_L);
        if (eff_directed) {
            build_landmark_dir(fwd_adj, rev_adj, landmarks[i], tbl.from_L);
        }
    }

    bank.offline_time_ms = std::chrono::duration<double, std::milli>(std::chrono::steady_clock::now() - t0).count();
    return bank;
}

template <int D>
inline std::vector<std::array<size_t, D>> subtract_ideal_pruned(
    const std::vector<std::array<size_t, D>>& P_under,
    const std::vector<std::array<size_t, D>>& P_prime_over,
    const std::array<size_t, D>& h_ideal_s,
    size_t max_reps = 0,
    size_t inter_cap = 512) {
    if (P_under.empty() || P_prime_over.empty()) return {};
    if (max_reps == 0) max_reps = std::max<size_t>(8, static_cast<size_t>(2 * D + 2));

    std::vector<std::array<size_t, D>> reps;
    if (P_prime_over.size() <= max_reps) {
        reps = P_prime_over;
    } else {
        std::vector<size_t> order(P_prime_over.size());
        for (size_t i = 0; i < order.size(); ++i) order[i] = i;
        std::sort(order.begin(), order.end(), [&](size_t a, size_t b) {
            return P_prime_over[a] < P_prime_over[b];
        });
        std::vector<uint8_t> used(P_prime_over.size(), 0);
        for (int d = 0; d < D && reps.size() < max_reps; ++d) {
            size_t best_idx = 0;
            for (size_t i = 1; i < P_prime_over.size(); ++i) {
                if (P_prime_over[i][d] < P_prime_over[best_idx][d]) best_idx = i;
            }
            if (!used[best_idx]) {
                reps.push_back(P_prime_over[best_idx]);
                used[best_idx] = 1;
            }
        }
        const size_t rem = max_reps - reps.size();
        for (size_t j = 1; j <= rem && reps.size() < max_reps; ++j) {
            const size_t pos = (j * order.size()) / (rem + 1);
            const size_t idx = order[std::min(pos, order.size() - 1)];
            if (!used[idx]) {
                reps.push_back(P_prime_over[idx]);
                used[idx] = 1;
            }
        }
    }

    std::vector<std::array<size_t, D>> result;
    bool first = true;
    for (const auto& pp : reps) {
        std::vector<std::array<size_t, D>> S;
        S.reserve(P_under.size());
        for (const auto& p : P_under) {
            std::array<size_t, D> h;
            for (int k = 0; k < D; ++k) {
                const size_t diff = (p[k] > pp[k]) ? (p[k] - pp[k]) : 0;
                h[k] = std::max(diff, h_ideal_s[k]);
            }
            S.push_back(h);
        }
        S = pareto_filter_arr<D>(std::move(S));
        if (first) {
            result = std::move(S);
            first = false;
        } else {
            result = ndcomax_arr_bounded<D>(std::move(result), std::move(S), h_ideal_s, inter_cap);
        }
    }
    return result;
}

template <int D>
struct DHQueryBuildResult {
    MultiValuedHeuristic mvh;
    double online_build_ms = 0.0;
    size_t max_k = 0;
    size_t total_vecs = 0;
    double avg_k = 0.0;
};

template <int D>
inline DHQueryBuildResult<D> build_query_dh_mvh(const OfflineDHBank<D>& bank,
                                                const AdjacencyMatrix& fwd_adj,
                                                const AdjacencyMatrix& rev_adj,
                                                size_t source,
                                                size_t target,
                                                size_t top_L_active,
                                                size_t inter_cap = 1024,
                                                unsigned int timeout_s = 0,
                                                bool reversed_query = false,
                                                size_t max_reps = 0) {
    DHQueryBuildResult<D> res;
    const auto t0 = std::chrono::steady_clock::now();
    const size_t n_states = bank.n_states;
    res.mvh.resize(n_states + 1);
    if (source == 0 || target == 0 || source > n_states || target > n_states) return res;

    auto fp = compute_ideal_and_paths<D>(fwd_adj, source, target);
    auto bp = compute_ideal_and_paths<D>(rev_adj, target, source);
    const auto& g_fwd_ideal = fp.ideal;
    const auto& h_ideal = bp.ideal;

    auto upper_sols = std::move(fp.extreme_paths_to_probe);
    for (const auto& p : bp.extreme_paths_to_probe) upper_sols.push_back(p);
    upper_sols = pareto_filter_arr<D>(std::move(upper_sols));

    auto in_corridor = [&](size_t s) -> bool {
        if (h_ideal[s][0] >= INF_COST_2D || g_fwd_ideal[s][0] >= INF_COST_2D) return false;
        if (upper_sols.empty()) return true;
        std::array<size_t, D> f;
        for (int k = 0; k < D; ++k) f[k] = g_fwd_ideal[s][k] + h_ideal[s][k];
        for (const auto& u : upper_sols) {
            if (vec_strictly_dom<D>(u, f)) return false;
        }
        return true;
    };

    // Pillar A: Top-K active landmark selection via fixed SIGNED root-box surplus at source
    struct LScore {
        size_t idx;
        int64_t surplus;
    };
    std::vector<LScore> scored;
    for (size_t li = 0; li < bank.tables.size(); ++li) {
        const auto& tbl = bank.tables[li];
        const auto& to_tbl = (reversed_query && !tbl.same_dir) ? tbl.from_L : tbl.to_L;
        const auto& from_tbl = tbl.same_dir ? tbl.to_L : (reversed_query ? tbl.to_L : tbl.from_L);
        const auto& to_L_s = to_tbl[source];
        const auto& to_L_t = to_tbl[target];
        const auto& fr_L_t = from_tbl[target];
        const auto& fr_L_s = from_tbl[source];

        int64_t best_surplus = 0;
        if (!to_L_s.lower_bounds.empty() && !to_L_t.upper_reps.empty()) {
            for (int k = 0; k < D; ++k) {
                const int64_t lb_diff = static_cast<int64_t>(to_L_s.root_hi_lo[k]) -
                                        static_cast<int64_t>(to_L_t.root_lo_rep[k]);
                const int64_t sur = lb_diff - static_cast<int64_t>(h_ideal[source][k]);
                if (sur > best_surplus) best_surplus = sur;
            }
        }
        if (!fr_L_t.lower_bounds.empty() && !fr_L_s.upper_reps.empty()) {
            for (int k = 0; k < D; ++k) {
                const int64_t lb_diff = static_cast<int64_t>(fr_L_t.root_hi_lo[k]) -
                                        static_cast<int64_t>(fr_L_s.root_lo_rep[k]);
                const int64_t sur = lb_diff - static_cast<int64_t>(h_ideal[source][k]);
                if (sur > best_surplus) best_surplus = sur;
            }
        }
        if (best_surplus > 0) scored.push_back({li, best_surplus});
    }
    std::sort(scored.begin(), scored.end(), [](const LScore& a, const LScore& b) {
        return a.surplus > b.surplus;
    });
    std::vector<size_t> active;
    const size_t k_use = std::min(top_L_active, scored.size());
    for (size_t i = 0; i < k_use; ++i) active.push_back(scored[i].idx);
    if (active.empty() && !bank.tables.empty()) {
        for (size_t i = 0; i < std::min(top_L_active, bank.tables.size()); ++i) active.push_back(i);
    }

    for (size_t s = 1; s <= n_states; ++s) {
        if (timeout_s > 0 && (s & 255u) == 0u) {
            if (std::chrono::duration<double>(std::chrono::steady_clock::now() - t0).count() >= static_cast<double>(timeout_s)) {
                for (size_t r = s; r <= n_states; ++r) {
                    if (r == target) {
                        res.mvh[r] = {std::vector<size_t>(D, 0)};
                    } else if (h_ideal[r][0] < INF_COST_2D) {
                        res.mvh[r] = {std::vector<size_t>(h_ideal[r].begin(), h_ideal[r].end())};
                    }
                }
                break;
            }
        }
        if (s == target) {
            res.mvh[s] = {std::vector<size_t>(D, 0)};
            continue;
        }
        if (h_ideal[s][0] >= INF_COST_2D) continue;
        if (!in_corridor(s)) {
            res.mvh[s] = {std::vector<size_t>(h_ideal[s].begin(), h_ideal[s].end())};
            continue;
        }

        std::vector<std::array<size_t, D>> H_comb;
        for (size_t li : active) {
            const auto& tbl = bank.tables[li];
            const auto& to_tbl = (reversed_query && !tbl.same_dir) ? tbl.from_L : tbl.to_L;
            const auto& from_tbl = tbl.same_dir ? tbl.to_L : (reversed_query ? tbl.to_L : tbl.from_L);
            const auto& to_L_s = to_tbl[s];
            const auto& to_L_t = to_tbl[target];
            const auto& fr_L_t = from_tbl[target];
            const auto& fr_L_s = from_tbl[s];

            bool can_fwd = false;
            if (!to_L_s.lower_bounds.empty() && !to_L_t.upper_reps.empty()) {
                for (int k = 0; k < D; ++k) {
                    const int64_t diff = static_cast<int64_t>(to_L_s.root_hi_lo[k]) -
                                         static_cast<int64_t>(to_L_t.root_lo_rep[k]);
                    if (diff > static_cast<int64_t>(h_ideal[s][k])) {
                        can_fwd = true;
                        break;
                    }
                }
            }
            bool can_bwd = false;
            if (!fr_L_t.lower_bounds.empty() && !fr_L_s.upper_reps.empty()) {
                for (int k = 0; k < D; ++k) {
                    const int64_t diff = static_cast<int64_t>(fr_L_t.root_hi_lo[k]) -
                                         static_cast<int64_t>(fr_L_s.root_lo_rep[k]);
                    if (diff > static_cast<int64_t>(h_ideal[s][k])) {
                        can_bwd = true;
                        break;
                    }
                }
            }
            if (!can_fwd && !can_bwd) continue;

            std::vector<std::array<size_t, D>> H_f, H_b;
            if (can_fwd) {
                H_f = subtract_ideal_pruned<D>(to_L_s.lower_bounds, to_L_t.upper_reps, h_ideal[s], max_reps, inter_cap);
            }
            if (can_bwd) {
                H_b = subtract_ideal_pruned<D>(fr_L_t.lower_bounds, fr_L_s.upper_reps, h_ideal[s], max_reps, inter_cap);
            }

            std::vector<std::array<size_t, D>> H_l;
            if (!H_f.empty() && !H_b.empty()) {
                H_l = ndcomax_arr_bounded<D>(std::move(H_f), std::move(H_b), h_ideal[s], inter_cap);
            } else if (!H_f.empty()) {
                H_l = std::move(H_f);
            } else {
                H_l = std::move(H_b);
            }

            if (!H_l.empty()) {
                if (H_comb.empty()) {
                    H_comb = std::move(H_l);
                } else {
                    H_comb = ndcomax_arr_bounded<D>(std::move(H_comb), std::move(H_l), h_ideal[s], inter_cap);
                }
            }
        }

        if (H_comb.empty()) H_comb.push_back(h_ideal[s]);
        H_comb = pareto_filter_arr<D>(std::move(H_comb));
        res.mvh[s].reserve(H_comb.size());
        for (const auto& a : H_comb) res.mvh[s].emplace_back(a.begin(), a.end());
    }

    compute_mvh_stats<D>(res.mvh, n_states, res.max_k, res.total_vecs, res.avg_k);
    res.online_build_ms = std::chrono::duration<double, std::milli>(std::chrono::steady_clock::now() - t0).count();
    return res;
}

// Lazy On-Demand Per-State DH Query Provider (FAST-MO-DH V4):
// Computes H(s) ONLY when state s is first touched during search, dynamically selecting
// the top `top_L_active` landmarks with highest signed root-box surplus AT STATE s.
// Immutable once cached; strictly read-only on `bank` (lock-free across BOBA threads).
template <int D>
struct LazyDHQuery {
    const OfflineDHBank<D>& bank;
    const std::vector<std::array<size_t, D>>& h_ideal;
    size_t n_states = 0;
    size_t target = 0;
    size_t top_L_active = 4;
    size_t k_cap = 0;
    size_t inter_cap = 512;
    size_t max_reps = 0;
    bool reversed_query = false;
    bool swap_2d = false;

    std::vector<uint8_t> computed;
    MultiValuedHeuristic cache;
    std::vector<std::vector<std::pair<size_t, size_t>>> cache_2d;

    uint64_t states_evaluated = 0;
    uint64_t dh_hits = 0;
    uint64_t sum_k_evaluated = 0;
    size_t max_k_observed = 0;
    bool any_capped = false;

    LazyDHQuery(const OfflineDHBank<D>& b,
                const std::vector<std::array<size_t, D>>& ideal,
                size_t tgt,
                size_t top_L,
                size_t cap_k,
                size_t icap,
                size_t reps = 0,
                bool rev = false,
                bool sw2d = false,
                bool use_2d_cache = false)
        : bank(b), h_ideal(ideal), n_states(b.n_states), target(tgt),
          top_L_active(top_L), k_cap(cap_k), inter_cap(icap),
          max_reps(reps == 0 ? std::max<size_t>(8, static_cast<size_t>(2 * D + 2)) : reps),
          reversed_query(rev), swap_2d(sw2d),
          computed(n_states + 1, 0) {
        if (use_2d_cache) cache_2d.resize(n_states + 1);
        else cache.resize(n_states + 1);
    }

    bool is_reachable(size_t s) const noexcept {
        if (s == 0 || s > n_states) return false;
        if (s == target) return true;
        return h_ideal[s][0] < INF_COST_2D;
    }
    bool may_have_multi() const noexcept { return k_cap != 1; }

    std::vector<std::array<size_t, D>> eval_arr(size_t s) {
        if (s == target) {
            std::array<size_t, D> z{};
            return {z};
        }
        if (s == 0 || s > n_states || h_ideal[s][0] >= INF_COST_2D) return {};
        if (k_cap == 1 || bank.tables.empty()) return {h_ideal[s]};

        struct Cand {
            size_t li;
            int64_t surplus;
            bool can_fwd;
            bool can_bwd;
        };
        std::vector<Cand> cands;
        cands.reserve(bank.tables.size());
        for (size_t li = 0; li < bank.tables.size(); ++li) {
            const auto& tbl = bank.tables[li];
            const auto& to_tbl = (reversed_query && !tbl.same_dir) ? tbl.from_L : tbl.to_L;
            const auto& from_tbl = tbl.same_dir ? tbl.to_L : (reversed_query ? tbl.to_L : tbl.from_L);
            const auto& to_L_s = to_tbl[s];
            const auto& to_L_t = to_tbl[target];
            const auto& fr_L_t = from_tbl[target];
            const auto& fr_L_s = from_tbl[s];

            int64_t best_sur = 0;
            bool cf = false, cb = false;
            if (!to_L_s.lower_bounds.empty() && !to_L_t.upper_reps.empty()) {
                for (int k = 0; k < D; ++k) {
                    const int64_t sur = static_cast<int64_t>(to_L_s.root_hi_lo[k]) -
                                        static_cast<int64_t>(to_L_t.root_lo_rep[k]) -
                                        static_cast<int64_t>(h_ideal[s][k]);
                    if (sur > 0) {
                        cf = true;
                        if (sur > best_sur) best_sur = sur;
                    }
                }
            }
            if (!fr_L_t.lower_bounds.empty() && !fr_L_s.upper_reps.empty()) {
                for (int k = 0; k < D; ++k) {
                    const int64_t sur = static_cast<int64_t>(fr_L_t.root_hi_lo[k]) -
                                        static_cast<int64_t>(fr_L_s.root_lo_rep[k]) -
                                        static_cast<int64_t>(h_ideal[s][k]);
                    if (sur > 0) {
                        cb = true;
                        if (sur > best_sur) best_sur = sur;
                    }
                }
            }
            if (cf || cb) cands.push_back({li, best_sur, cf, cb});
        }
        if (cands.empty()) return {h_ideal[s]};

        const size_t k_use = std::min(top_L_active, cands.size());
        if (cands.size() > k_use) {
            std::partial_sort(cands.begin(), cands.begin() + static_cast<std::ptrdiff_t>(k_use), cands.end(),
                              [](const Cand& a, const Cand& b) {
                                  return a.surplus != b.surplus ? a.surplus > b.surplus : a.li < b.li;
                              });
        }

        std::vector<std::array<size_t, D>> H_comb;
        for (size_t i = 0; i < k_use; ++i) {
            const auto& c = cands[i];
            const auto& tbl = bank.tables[c.li];
            const auto& to_tbl = (reversed_query && !tbl.same_dir) ? tbl.from_L : tbl.to_L;
            const auto& from_tbl = tbl.same_dir ? tbl.to_L : (reversed_query ? tbl.to_L : tbl.from_L);
            std::vector<std::array<size_t, D>> H_f, H_b;
            if (c.can_fwd) H_f = subtract_ideal_pruned<D>(to_tbl[s].lower_bounds, to_tbl[target].upper_reps, h_ideal[s], max_reps, inter_cap);
            if (c.can_bwd) H_b = subtract_ideal_pruned<D>(from_tbl[target].lower_bounds, from_tbl[s].upper_reps, h_ideal[s], max_reps, inter_cap);
            std::vector<std::array<size_t, D>> H_l;
            if (!H_f.empty() && !H_b.empty()) H_l = ndcomax_arr_bounded<D>(std::move(H_f), std::move(H_b), h_ideal[s], inter_cap);
            else if (!H_f.empty()) H_l = std::move(H_f);
            else H_l = std::move(H_b);
            if (!H_l.empty()) {
                if (H_comb.empty()) H_comb = std::move(H_l);
                else H_comb = ndcomax_arr_bounded<D>(std::move(H_comb), std::move(H_l), h_ideal[s], inter_cap);
            }
        }
        if (H_comb.empty()) return {h_ideal[s]};
        H_comb = pareto_filter_arr<D>(std::move(H_comb));
        if (H_comb.empty()) return {h_ideal[s]};
        ++dh_hits;
        if (k_cap > 0 && H_comb.size() > k_cap) {
            any_capped = true;
            HighResSpatialKDT<D> kdt;
            kdt.compress(H_comb, k_cap);
            for (auto& lb : kdt.lower_bounds) {
                for (int k = 0; k < D; ++k) lb[k] = std::max(lb[k], h_ideal[s][k]);
            }
            H_comb = pareto_filter_arr<D>(std::move(kdt.lower_bounds));
            if (H_comb.empty()) H_comb.push_back(h_ideal[s]);
        }
        return H_comb;
    }

    const std::vector<std::vector<size_t>>& get(size_t s) {
        if (!computed[s]) {
            computed[s] = 1;
            auto arr = eval_arr(s);
            cache[s].reserve(arr.size());
            for (const auto& a : arr) cache[s].emplace_back(a.begin(), a.end());
            ++states_evaluated;
            sum_k_evaluated += cache[s].size();
            if (cache[s].size() > max_k_observed) max_k_observed = cache[s].size();
        }
        return cache[s];
    }

    void ensure([[maybe_unused]] size_t s) {
        if constexpr (D == 2) {
            if (computed[s]) return;
            computed[s] = 1;
            auto arr = eval_arr(s);
            auto& dst = cache_2d[s];
            dst.reserve(arr.size());
            if (!swap_2d) {
                for (const auto& a : arr) dst.emplace_back(a[0], a[1]);
            } else {
                for (auto it = arr.rbegin(); it != arr.rend(); ++it) dst.emplace_back((*it)[1], (*it)[0]);
            }
            ++states_evaluated;
            sum_k_evaluated += dst.size();
            if (dst.size() > max_k_observed) max_k_observed = dst.size();
        }
    }
    size_t count(size_t s) const noexcept { return cache_2d[s].size(); }
    size_t h1_at(size_t s, size_t i) const noexcept { return cache_2d[s][i].first; }
    size_t h2_at(size_t s, size_t i) const noexcept { return cache_2d[s][i].second; }
};

// Fast Binary MVH Cache (.bmvh) and standard text (.mvh) I/O
inline void save_bmvh(const std::string& path, const MultiValuedHeuristic& mvh, size_t n_states, size_t D) {
    std::ofstream out(path, std::ios::binary);
    if (!out) throw std::runtime_error("Cannot write bmvh: " + path);
    const char magic[8] = {'B', 'M', 'V', 'H', '0', '0', '0', '1'};
    uint64_t hdr[2] = {static_cast<uint64_t>(n_states), static_cast<uint64_t>(D)};
    out.write(magic, 8);
    out.write(reinterpret_cast<const char*>(hdr), sizeof(hdr));
    std::vector<uint64_t> offsets(n_states + 2, 0);
    std::vector<uint64_t> data;
    for (size_t s = 0; s <= n_states; ++s) {
        offsets[s] = data.size() / D;
        if (s > 0 && s < mvh.size()) {
            for (const auto& v : mvh[s]) {
                for (size_t k = 0; k < D; ++k) data.push_back(static_cast<uint64_t>(v[k]));
            }
        }
    }
    offsets[n_states + 1] = data.size() / D;
    out.write(reinterpret_cast<const char*>(offsets.data()), static_cast<std::streamsize>(offsets.size() * sizeof(uint64_t)));
    if (!data.empty()) {
        out.write(reinterpret_cast<const char*>(data.data()), static_cast<std::streamsize>(data.size() * sizeof(uint64_t)));
    }
}

inline bool load_bmvh(const std::string& path, MultiValuedHeuristic& mvh, size_t expected_n, size_t expected_D) {
    std::ifstream in(path, std::ios::binary);
    if (!in) return false;
    char magic[8];
    uint64_t hdr[2];
    if (!in.read(magic, 8) || std::memcmp(magic, "BMVH0001", 8) != 0) return false;
    if (!in.read(reinterpret_cast<char*>(hdr), sizeof(hdr))) return false;
    if (hdr[0] != expected_n || hdr[1] != expected_D) return false;
    std::vector<uint64_t> offsets(expected_n + 2);
    if (!in.read(reinterpret_cast<char*>(offsets.data()), static_cast<std::streamsize>(offsets.size() * sizeof(uint64_t)))) return false;
    const uint64_t total_vecs = offsets[expected_n + 1];
    std::vector<uint64_t> data(total_vecs * expected_D);
    if (total_vecs > 0 && !in.read(reinterpret_cast<char*>(data.data()), static_cast<std::streamsize>(data.size() * sizeof(uint64_t)))) return false;
    mvh.assign(expected_n + 1, {});
    for (size_t s = 1; s <= expected_n; ++s) {
        const size_t cnt = static_cast<size_t>(offsets[s + 1] - offsets[s]);
        mvh[s].reserve(cnt);
        for (size_t i = 0; i < cnt; ++i) {
            const size_t base_off = static_cast<size_t>(offsets[s] + i) * expected_D;
            std::vector<size_t> v(expected_D);
            for (size_t k = 0; k < expected_D; ++k) v[k] = static_cast<size_t>(data[base_off + k]);
            mvh[s].push_back(std::move(v));
        }
    }
    return true;
}

inline void save_text_mvh(const std::string& path, const MultiValuedHeuristic& mvh, size_t n_states) {
    std::ofstream out(path);
    if (!out) throw std::runtime_error("Cannot write mvh: " + path);
    for (size_t s = 1; s <= n_states && s < mvh.size(); ++s) {
        for (const auto& v : mvh[s]) {
            out << s;
            for (size_t x : v) out << "\t" << x;
            out << "\n";
        }
    }
}

}  // namespace fast_mvh

#endif  // FAST_MVH_MVH_BUILDERS_H
