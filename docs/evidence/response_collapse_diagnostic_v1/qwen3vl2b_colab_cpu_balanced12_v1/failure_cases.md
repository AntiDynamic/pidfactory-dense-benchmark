# Representative semantic failures

These cases are selected mechanically from locally scored model responses. They describe observable outputs only and do not establish internal reasoning causes. Each task is one graph-family observation despite having four correlated evidence encodings.

## direct_connectivity — `d-75b299c299c44c`

Question: Are IN-3685 and E-9072 joined directly by a process pipe?

Reference: **True**

Image: [view PNG](../images/d-75b299c299c44c.png)

| Evidence | Prediction | Correct | Raw response |
|---|---:|---:|---|
| adjacency_list | False | False | `{"answer": false}` |
| directed_edge_list | False | False | `{"answer": false}` |
| image | False | False | ````json<br>{"answer": false}<br>```` |
| typed_graph_json | False | False | `{"answer": false}` |

## two_hop_connectivity — `d-ff7df2da2f3749`

Question: Following process-pipe arrows, can IN-9060 reach OUT-5418?

Reference: **True**

Image: [view PNG](../images/d-ff7df2da2f3749.png)

| Evidence | Prediction | Correct | Raw response |
|---|---:|---:|---|
| adjacency_list | False | False | `{"answer": false}` |
| directed_edge_list | True | True | `{"answer": true}` |
| image | True | True | ````json<br>{"answer": true}<br>```` |
| typed_graph_json | True | True | `{"answer": true}` |

## four_hop_connectivity — `d-c655478b11e748`

Question: Following process-pipe arrows, can IN-9584 reach OUT-6664?

Reference: **True**

Image: [view PNG](../images/d-c655478b11e748.png)

| Evidence | Prediction | Correct | Raw response |
|---|---:|---:|---|
| adjacency_list | False | False | `{"answer": false}` |
| directed_edge_list | True | True | `{"answer": true}` |
| image | True | True | ````json<br>{"answer": true}<br>```` |
| typed_graph_json | True | True | `{"answer": true}` |

## alternative_route_connectivity — `d-d422e63fef4f46`

Question: Is there a directed process route from IN-4032 to OUT-9648 that avoids P-8890?

Reference: **True**

Image: [view PNG](../images/d-d422e63fef4f46.png)

| Evidence | Prediction | Correct | Raw response |
|---|---:|---:|---|
| adjacency_list | False | False | `{"answer": false}` |
| directed_edge_list | False | False | `{"answer": false}` |
| image | False | False | ````json<br>{"answer": false}<br>```` |
| typed_graph_json | True | True | `{"answer": true}` |

## interacting_route_constraints — `d-4e52e441276947`

Question: Does a directed process route from IN-9689 to OUT-4584 pass through E-8411 while avoiding both XV-6407 and XV-7246?

Reference: **True**

Image: [view PNG](../images/d-4e52e441276947.png)

| Evidence | Prediction | Correct | Raw response |
|---|---:|---:|---|
| adjacency_list | False | False | `{"answer": false}` |
| directed_edge_list | False | False | `{"answer": false}` |
| image | False | False | ````json<br>{"answer": false}<br>```` |
| typed_graph_json | False | False | `{"answer": false}` |

