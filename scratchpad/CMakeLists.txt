cmake_minimum_required(VERSION 3.28)
project(apex_builder)

set(CMAKE_CXX_STANDARD 20)
set(CMAKE_CXX_STANDARD_REQUIRED ON)

find_package(Boost REQUIRED COMPONENTS program_options log thread filesystem system)

include_directories(${Boost_INCLUDE_DIRS})
include_directories("../baselines/bridging-mvh-dr/include")
include_directories("../baselines/bridging-mvh-dr/src")
include_directories("../src/include")

add_executable(apex_builder 
    apex_builder_main.cpp
    ../baselines/bridging-mvh-dr/src/parser.cpp
    ../baselines/bridging-mvh-dr/src/data_structures/adjacency_matrix.cpp
    ../baselines/bridging-mvh-dr/src/data_structures/map_queue.cpp
    ../baselines/bridging-mvh-dr/src/data_structures/node.cpp
    ../baselines/bridging-mvh-dr/src/multivalued_heuristic/apex_mvh.cpp
    ../baselines/bridging-mvh-dr/src/solvers/apex.cpp
    ../baselines/bridging-mvh-dr/src/data_structures/apex_path_pair.cpp
)
target_link_libraries(apex_builder ${Boost_LIBRARIES})

add_executable(felner_phase2_engine
    felner_phase2_engine.cpp
    ../baselines/bridging-mvh-dr/src/parser.cpp
    ../baselines/bridging-mvh-dr/src/data_structures/adjacency_matrix.cpp
    ../baselines/bridging-mvh-dr/src/data_structures/map_queue.cpp
    ../baselines/bridging-mvh-dr/src/data_structures/node.cpp
    ../baselines/bridging-mvh-dr/src/multivalued_heuristic/apex_mvh.cpp
    ../baselines/bridging-mvh-dr/src/solvers/apex.cpp
    ../baselines/bridging-mvh-dr/src/solvers/shortest_path_heuristic_computer.cpp
    ../baselines/bridging-mvh-dr/src/data_structures/apex_path_pair.cpp
)
target_link_libraries(felner_phase2_engine ${Boost_LIBRARIES})

add_executable(generality_families_runner
    generality_families_runner.cpp
    ../baselines/bridging-mvh-dr/src/parser.cpp
    ../baselines/bridging-mvh-dr/src/parsers/multi_valued_heuristic_parser.cpp
    ../baselines/bridging-mvh-dr/src/data_structures/adjacency_matrix.cpp
    ../baselines/bridging-mvh-dr/src/data_structures/map_queue.cpp
    ../baselines/bridging-mvh-dr/src/data_structures/node.cpp
    ../baselines/bridging-mvh-dr/src/multivalued_heuristic/apex_mvh.cpp
    ../baselines/bridging-mvh-dr/src/solvers/apex.cpp
    ../baselines/bridging-mvh-dr/src/solvers/shortest_path_heuristic_computer.cpp
    ../baselines/bridging-mvh-dr/src/data_structures/apex_path_pair.cpp
)
target_link_libraries(generality_families_runner ${Boost_LIBRARIES})

add_executable(test_epoch_filter
    test_epoch_filter.cpp
    ../baselines/bridging-mvh-dr/src/parser.cpp
    ../baselines/bridging-mvh-dr/src/parsers/multi_valued_heuristic_parser.cpp
    ../baselines/bridging-mvh-dr/src/data_structures/adjacency_matrix.cpp
    ../baselines/bridging-mvh-dr/src/data_structures/map_queue.cpp
    ../baselines/bridging-mvh-dr/src/data_structures/node.cpp
    ../baselines/bridging-mvh-dr/src/multivalued_heuristic/apex_mvh.cpp
    ../baselines/bridging-mvh-dr/src/solvers/apex.cpp
    ../baselines/bridging-mvh-dr/src/solvers/shortest_path_heuristic_computer.cpp
    ../baselines/bridging-mvh-dr/src/data_structures/apex_path_pair.cpp
)
target_link_libraries(test_epoch_filter ${Boost_LIBRARIES})

add_executable(test_fast_mvh_improved_chooseh
    test_fast_mvh_improved_chooseh.cpp
    ../src/src/solvers/l_namoa_dr_mvh_fast3.cpp
    ../baselines/bridging-mvh-dr/src/parser.cpp
    ../baselines/bridging-mvh-dr/src/parsers/multi_valued_heuristic_parser.cpp
    ../baselines/bridging-mvh-dr/src/data_structures/adjacency_matrix.cpp
    ../baselines/bridging-mvh-dr/src/data_structures/map_queue.cpp
    ../baselines/bridging-mvh-dr/src/data_structures/node.cpp
    ../baselines/bridging-mvh-dr/src/multivalued_heuristic/apex_mvh.cpp
    ../baselines/bridging-mvh-dr/src/solvers/apex.cpp
    ../baselines/bridging-mvh-dr/src/solvers/shortest_path_heuristic_computer.cpp
    ../baselines/bridging-mvh-dr/src/data_structures/apex_path_pair.cpp
)
target_link_libraries(test_fast_mvh_improved_chooseh ${Boost_LIBRARIES})

add_executable(experiment_roi_guards
    experiment_roi_guards.cpp
    ../src/src/solvers/l_namoa_dr_mvh_fast3.cpp
    ../baselines/bridging-mvh-dr/src/parser.cpp
    ../baselines/bridging-mvh-dr/src/parsers/multi_valued_heuristic_parser.cpp
    ../baselines/bridging-mvh-dr/src/data_structures/adjacency_matrix.cpp
    ../baselines/bridging-mvh-dr/src/data_structures/map_queue.cpp
    ../baselines/bridging-mvh-dr/src/data_structures/node.cpp
    ../baselines/bridging-mvh-dr/src/multivalued_heuristic/apex_mvh.cpp
    ../baselines/bridging-mvh-dr/src/solvers/apex.cpp
    ../baselines/bridging-mvh-dr/src/solvers/shortest_path_heuristic_computer.cpp
    ../baselines/bridging-mvh-dr/src/data_structures/apex_path_pair.cpp
)
target_link_libraries(experiment_roi_guards ${Boost_LIBRARIES})

add_executable(experiment_nonlex_sidequest
    experiment_nonlex_sidequest.cpp
    ../src/src/solvers/l_namoa_dr_mvh_fast3.cpp
    ../baselines/bridging-mvh-dr/src/parser.cpp
    ../baselines/bridging-mvh-dr/src/parsers/multi_valued_heuristic_parser.cpp
    ../baselines/bridging-mvh-dr/src/data_structures/adjacency_matrix.cpp
    ../baselines/bridging-mvh-dr/src/data_structures/map_queue.cpp
    ../baselines/bridging-mvh-dr/src/data_structures/node.cpp
    ../baselines/bridging-mvh-dr/src/multivalued_heuristic/apex_mvh.cpp
    ../baselines/bridging-mvh-dr/src/solvers/apex.cpp
    ../baselines/bridging-mvh-dr/src/solvers/shortest_path_heuristic_computer.cpp
    ../baselines/bridging-mvh-dr/src/data_structures/apex_path_pair.cpp
)
target_link_libraries(experiment_nonlex_sidequest ${Boost_LIBRARIES})

add_executable(experiment_nonlex_v2
    experiment_nonlex_v2.cpp
    ../src/src/solvers/l_namoa_dr_mvh_fast3.cpp
    ../baselines/bridging-mvh-dr/src/parser.cpp
    ../baselines/bridging-mvh-dr/src/parsers/multi_valued_heuristic_parser.cpp
    ../baselines/bridging-mvh-dr/src/data_structures/adjacency_matrix.cpp
    ../baselines/bridging-mvh-dr/src/data_structures/map_queue.cpp
    ../baselines/bridging-mvh-dr/src/data_structures/node.cpp
    ../baselines/bridging-mvh-dr/src/multivalued_heuristic/apex_mvh.cpp
    ../baselines/bridging-mvh-dr/src/solvers/apex.cpp
    ../baselines/bridging-mvh-dr/src/solvers/shortest_path_heuristic_computer.cpp
    ../baselines/bridging-mvh-dr/src/data_structures/apex_path_pair.cpp
)
target_link_libraries(experiment_nonlex_v2 ${Boost_LIBRARIES})

add_executable(experiment_nonlex_v3
    experiment_nonlex_v3.cpp
    ../src/src/solvers/l_namoa_dr_mvh_fast3.cpp
    ../baselines/bridging-mvh-dr/src/parser.cpp
    ../baselines/bridging-mvh-dr/src/parsers/multi_valued_heuristic_parser.cpp
    ../baselines/bridging-mvh-dr/src/data_structures/adjacency_matrix.cpp
    ../baselines/bridging-mvh-dr/src/data_structures/map_queue.cpp
    ../baselines/bridging-mvh-dr/src/data_structures/node.cpp
    ../baselines/bridging-mvh-dr/src/multivalued_heuristic/apex_mvh.cpp
    ../baselines/bridging-mvh-dr/src/solvers/apex.cpp
    ../baselines/bridging-mvh-dr/src/solvers/shortest_path_heuristic_computer.cpp
    ../baselines/bridging-mvh-dr/src/data_structures/apex_path_pair.cpp
)
target_link_libraries(experiment_nonlex_v3 ${Boost_LIBRARIES})

add_executable(proto_large_k
    proto_large_k.cpp
    ../src/src/solvers/l_namoa_dr_mvh_fast3.cpp
    ../baselines/bridging-mvh-dr/src/parser.cpp
    ../baselines/bridging-mvh-dr/src/parsers/multi_valued_heuristic_parser.cpp
    ../baselines/bridging-mvh-dr/src/data_structures/adjacency_matrix.cpp
    ../baselines/bridging-mvh-dr/src/data_structures/map_queue.cpp
    ../baselines/bridging-mvh-dr/src/data_structures/node.cpp
    ../baselines/bridging-mvh-dr/src/multivalued_heuristic/apex_mvh.cpp
    ../baselines/bridging-mvh-dr/src/solvers/apex.cpp
    ../baselines/bridging-mvh-dr/src/solvers/shortest_path_heuristic_computer.cpp
    ../baselines/bridging-mvh-dr/src/data_structures/apex_path_pair.cpp
)
target_link_libraries(proto_large_k ${Boost_LIBRARIES})


