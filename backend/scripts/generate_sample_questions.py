"""Generate 3,000 realistic, distinct synthetic MCQ/MSQ questions across 10 topics and 40 setters."""

import hashlib
import random
from typing import Any, Dict, List

TOPICS = [
    "Applied Cryptography",
    "Network Security",
    "Operating Systems",
    "Database Systems",
    "Algorithms & Complexity",
    "Distributed Systems",
    "Web & API Security",
    "Software Engineering",
    "Computer Architecture",
    "Machine Learning Foundations",
]

TOPIC_CONCEPTS: Dict[str, List[Dict[str, str]]] = {
    "Applied Cryptography": [
        {"term": "AES-256-GCM", "prop": "authenticated encryption with associated data (AEAD)", "wrong1": "unauthenticated ECB block permutation", "wrong2": "asymmetric key exchange over prime fields", "wrong3": "collision-only compression without secret keys"},
        {"term": "Ed25519", "prop": "deterministic Edwards-curve digital signature scheme", "wrong1": "symmetric stream cipher using RC4 state", "wrong2": "password stretching KDF with memory hardness", "wrong3": "block cipher padding oracle protocol"},
        {"term": "HKDF-SHA256", "prop": "extract-and-expand HMAC key derivation function", "wrong1": "public-key RSA modulus factorization routine", "wrong2": "lossy image compression transform", "wrong3": "stateless TCP congestion window estimator"},
        {"term": "Shamir Secret Sharing", "prop": "threshold polynomial interpolation over a finite field", "wrong1": "single-key XOR masking without threshold recovery", "wrong2": "chronological hash chain without secret splitting", "wrong3": "greedy Huffman prefix coding tree"},
        {"term": "Nonce reuse in GCM", "prop": "catastrophic loss of confidentiality and GHASH authentication key recovery", "wrong1": "automatic upgrade from 128-bit to 256-bit security", "wrong2": "harmless repetition requiring only a second pass", "wrong3": "improved throughput with zero cryptographic impact"},
        {"term": "Diffie-Hellman key agreement", "prop": "ephemeral shared secret establishment over an insecure channel", "wrong1": "offline symmetric database indexing", "wrong2": "deterministic file deduplication hash", "wrong3": "symmetric block cipher mode with CBC chaining"},
    ],
    "Network Security": [
        {"term": "TLS 1.3 handshake", "prop": "1-RTT forward-secret key negotiation using ephemeral ECDHE", "wrong1": "unencrypted plaintext credential broadcast", "wrong2": "static RSA key transport without forward secrecy", "wrong3": "3-way UDP broadcast without certificates"},
        {"term": "BGP prefix hijacking", "prop": "unauthorized announcement of IP address blocks via forged AS paths", "wrong1": "local ARP cache poisoning inside a single VLAN", "wrong2": "DNS TTL expiration on recursive resolvers", "wrong3": "TLS cipher suite downgrade inside HTTP/2"},
        {"term": "DNSSEC validation", "prop": "cryptographic verification of DNS resource records via RRSIG chains", "wrong1": "symmetric encryption of every UDP packet payload", "wrong2": "replacing IPv4 routing tables with MAC addresses", "wrong3": "rate-limiting ICMP echo requests at the firewall"},
        {"term": "SYN flood mitigation", "prop": "stateless SYN cookies delaying TCB allocation until ACK receipt", "wrong1": "disabling TCP checksums on ingress interfaces", "wrong2": "increasing MTU size above 9000 bytes", "wrong3": "converting all TCP sockets into ICMP tunnels"},
        {"term": "Mutual TLS (mTLS)", "prop": "bidirectional X.509 certificate authentication for client and server", "wrong1": "server-only password verification over HTTP", "wrong2": "IP-address allowlisting without cryptographic identity", "wrong3": "client-side cookie signing using Base64"},
        {"term": "WireGuard VPN", "prop": "stateless Noise protocol framing using Curve25519 and ChaCha20-Poly1305", "wrong1": "legacy PPTP encapsulation with MS-CHAPv1", "wrong2": "clear-text GRE tunneling without authentication", "wrong3": "token-ring MAC bridging over ATM"},
    ],
    "Operating Systems": [
        {"term": "Copy-on-Write fork", "prop": "deferred physical page duplication until either process mutates a page", "wrong1": "eager copying of the entire swap partition at boot", "wrong2": "disabling virtual memory paging for user processes", "wrong3": "sharing writable stack frames across unrelated users"},
        {"term": "Translation Lookaside Buffer", "prop": "hardware cache accelerating virtual-to-physical page frame translations", "wrong1": "disk controller queue for sequential SATA writes", "wrong2": "kernel scheduler list for blocked network sockets", "wrong3": "BIOS table storing USB device descriptors"},
        {"term": "Priority inversion", "prop": "high-priority task blocked by a medium task preempting a lock-holding low task", "wrong1": "round-robin time slicing with equal quantum lengths", "wrong2": "deadlock-free lockless ring buffer execution", "wrong3": "page fault triggered on read-only executable text"},
        {"term": "Completely Fair Scheduler", "prop": "red-black tree ordering runnable tasks by virtual runtime", "wrong1": "FIFO batch queue running one job until power-off", "wrong2": "random lottery selection ignoring nice values", "wrong3": "static compile-time core pinning for all threads"},
        {"term": "ASLR protection", "prop": "randomizing virtual address space offsets of stack, heap, and libraries", "wrong1": "encrypting CPU registers during every context switch", "wrong2": "removing execute permissions from kernel instructions", "wrong3": "compressing swap pages before writing to NVMe"},
        {"term": "Page fault handler", "prop": "kernel trap loading missing or copy-on-write pages into physical frames", "wrong1": "user-space signal terminating valid malloc calls", "wrong2": "hardware reset clearing L1 instruction caches", "wrong3": "compiler pass unrolling nested loops"},
    ],
    "Database Systems": [
        {"term": "MVCC isolation", "prop": "concurrent snapshot reads without blocking concurrent writers", "wrong1": "global table locks serializing all SELECT statements", "wrong2": "eliminating transaction logs after every insert", "wrong3": "storing indexes exclusively in browser cookies"},
        {"term": "Write-Ahead Logging", "prop": "persisting redo/undo log records before dirty data pages flush to disk", "wrong1": "flushing indexes only on graceful shutdown", "wrong2": "dropping uncommitted rows without rollback segments", "wrong3": "replicating temporary tables before primary commit"},
        {"term": "B+ Tree index", "prop": "balanced multi-way search tree keeping all row pointers in linked leaf nodes", "wrong1": "unordered heap file scanned linearly for range queries", "wrong2": "hash bucket structure supporting only exact equality", "wrong3": "binary trie compressed strictly for 8-bit integers"},
        {"term": "Serializable isolation", "prop": "execution equivalence to some serial transaction ordering", "wrong1": "allowing dirty reads from aborted transactions", "wrong2": "permitting phantom inserts under repeated range scans", "wrong3": "bypassing foreign key checks during batch updates"},
        {"term": "Two-Phase Locking", "prop": "growing phase acquiring locks followed by a shrinking release phase", "wrong1": "optimistic commit without conflict validation", "wrong2": "round-robin partitioning across hash shards", "wrong3": "asynchronous eventual consistency without locks"},
        {"term": "Covering index", "prop": "index containing every column needed by a query without heap table lookups", "wrong1": "full-table scan cached inside temporary swap files", "wrong2": "foreign key constraint without an underlying index", "wrong3": "trigger rewriting row values after commit"},
    ],
    "Algorithms & Complexity": [
        {"term": "Dijkstra shortest path", "prop": "greedy relaxation using a min-priority queue on non-negative edge weights", "wrong1": "depth-first traversal ignoring edge costs", "wrong2": "dynamic programming requiring negative cycles", "wrong3": "randomized spanning tree sampling"},
        {"term": "Merge Sort", "prop": "divide-and-conquer stable sorting in O(n log n) worst-case time", "wrong1": "in-place quadratic exchange sort with O(n^2) worst case", "wrong2": "comparison-free radix pass valid only on booleans", "wrong3": "greedy heap extraction requiring O(n^2) space"},
        {"term": "Dynamic programming", "prop": "memoizing optimal substructure subproblems to avoid exponential recomputation", "wrong1": "blind backtracking without pruning repeated states", "wrong2": "constant-space hashing with zero state transitions", "wrong3": "NP-complete reduction into an undecidable halting oracle"},
        {"term": "Union-Find with path compression", "prop": "near-constant amortized disjoint-set connectivity queries", "wrong1": "quadratic adjacency matrix transitive closure per edge", "wrong2": "topological sorting on undirected cyclic graphs", "wrong3": "cubic matrix multiplication for bipartite matching"},
        {"term": "NP-completeness", "prop": "problems in NP to which every NP problem reduces in polynomial time", "wrong1": "problems solvable strictly in O(log n) deterministic time", "wrong2": "undecidable languages with no Turing machine verifier", "wrong3": "linear-time sorting bounds under comparison models"},
        {"term": "Amortized analysis", "prop": "bounding average cost per operation over any worst-case sequence", "wrong1": "assuming uniform random inputs on hash tables", "wrong2": "measuring best-case execution on pre-sorted arrays", "wrong3": "ignoring reallocation spikes in dynamic arrays"},
    ],
    "Distributed Systems": [
        {"term": "Raft consensus", "prop": "leader-elected replicated log maintaining safety via term numbers", "wrong1": "leaderless gossip allowing conflicting log entries at the same index", "wrong2": "single-node locking without quorum replication", "wrong3": "stateless DNS round-robin load balancing"},
        {"term": "CAP theorem", "prop": "trade-off between linearizable consistency and availability under network partitions", "wrong1": "guaranteeing zero latency across transoceanic links", "wrong2": "eliminating message loss using TCP keepalives", "wrong3": "scaling write throughput linearly without coordination"},
        {"term": "Vector clocks", "prop": "tracking causal happens-before relationships and concurrent conflicts", "wrong1": "synchronizing physical quartz oscillators to microsecond UTC", "wrong2": "compressing JSON payloads before RPC transmission", "wrong3": "assigning global auto-increment IDs without network messages"},
        {"term": "Consistent hashing", "prop": "minimizing key remapping when cluster nodes join or leave the hash ring", "wrong1": "modulo-N hashing requiring full data migration on any resize", "wrong2": "broadcasting every read request to all replicas", "wrong3": "storing shard metadata in local browser storage"},
        {"term": "Two-Phase Commit", "prop": "atomic distributed commit protocol vulnerable to coordinator blocking", "wrong1": "lock-free eventual convergence without prepare voting", "wrong2": "Byzantine fault tolerance tolerating malicious forks with 2 nodes", "wrong3": "UDP multicast without acknowledgment packets"},
        {"term": "Idempotency keys", "prop": "preventing duplicate side effects when clients safely retry timed-out requests", "wrong1": "forcing TCP sockets to bypass congestion control", "wrong2": "encrypting database backups with static passwords", "wrong3": "disabling authentication checks on retry endpoints"},
    ],
    "Web & API Security": [
        {"term": "JWT signature verification", "prop": "validating asymmetric or HMAC signatures and enforcing allowed algorithms", "wrong1": "accepting alg=none headers when payload claims admin role", "wrong2": "trusting Base64-decoded claims without checking signatures", "wrong3": "storing raw user passwords inside JWT headers"},
        {"term": "Content Security Policy", "prop": "restricting script origins and mitigating reflected or stored XSS execution", "wrong1": "encrypting SQL queries inside URL query parameters", "wrong2": "replacing server-side RBAC with client CSS rules", "wrong3": "disabling TLS certificate validation on localhost"},
        {"term": "Parameterized SQL queries", "prop": "separating SQL command syntax from bound user input values", "wrong1": "concatenating escaped quotes after string interpolation", "wrong2": "filtering only uppercase SELECT keywords in JavaScript", "wrong3": "relying on hidden HTML form fields for authorization"},
        {"term": "CSRF protection", "prop": "requiring unpredictable per-session tokens or SameSite cookie protections", "wrong1": "checking only the HTTP User-Agent string", "wrong2": "enabling wildcard Access-Control-Allow-Origin with credentials", "wrong3": "caching POST responses in public proxies"},
        {"term": "Server-Side Request Forgery", "prop": "tricking backend fetchers into accessing internal metadata or private endpoints", "wrong1": "rendering unescaped HTML inside client DOM attributes", "wrong2": "brute-forcing weak bcrypt hashes offline", "wrong3": "downgrading HTTP/2 streams to HTTP/1.0"},
        {"term": "Broken Object Level Authorization", "prop": "failing to verify ownership before returning records referenced by user-supplied IDs", "wrong1": "returning 401 when JWT tokens are expired", "wrong2": "hashing passwords with per-user salts", "wrong3": "rate-limiting login endpoints by IP"},
    ],
    "Software Engineering": [
        {"term": "Dependency inversion", "prop": "decoupling high-level policy modules from concrete infrastructure via abstractions", "wrong1": "embedding raw SQL strings inside UI template components", "wrong2": "duplicating business logic across every HTTP controller", "wrong3": "using global mutable singletons for database transactions"},
        {"term": "Database transaction atomicity", "prop": "ensuring multi-row mutations either all commit together or roll back cleanly", "wrong1": "auto-committing each statement before validation completes", "wrong2": "retrying failed inserts silently inside background timers", "wrong3": "caching uncommitted rows in public API responses"},
        {"term": "Idempotent migration scripts", "prop": "safe repeatable schema transitions with deterministic state verification", "wrong1": "editing production tables manually without version tracking", "wrong2": "dropping foreign keys permanently during deployment", "wrong3": "coupling application startup to full table re-seeding"},
        {"term": "Property-based testing", "prop": "verifying invariants across generated input spaces and boundary conditions", "wrong1": "asserting a single hardcoded happy-path return value", "wrong2": "mocking out the tested function itself in assertions", "wrong3": "skipping error paths to raise line coverage metrics"},
        {"term": "Contract testing", "prop": "verifying API schema and behavioral expectations between producers and consumers", "wrong1": "sharing raw database credentials across microservices", "wrong2": "ignoring HTTP status codes on validation failures", "wrong3": "bundling frontend CSS inside SQL stored procedures"},
        {"term": "Cyclomatic complexity", "prop": "measuring linearly independent execution paths through a module", "wrong1": "counting total bytes of comments in a repository", "wrong2": "estimating memory bandwidth of GPU shaders", "wrong3": "measuring network round-trip latency to CDN edges"},
    ],
    "Computer Architecture": [
        {"term": "Branch prediction", "prop": "speculatively fetching instructions before conditional branch targets resolve", "wrong1": "halting the CPU clock until disk DMA completes", "wrong2": "eliminating all L1 data cache associativity", "wrong3": "converting floating-point registers into page tables"},
        {"term": "MESI cache coherence", "prop": "maintaining consistent shared memory views across multi-core L1/L2 caches", "wrong1": "disabling multi-core execution during user-space syscalls", "wrong2": "flushing DRAM contents to SSD on every store", "wrong3": "routing PCIe interrupts through the ALU"},
        {"term": "SIMD vectorization", "prop": "applying a single instruction across packed data lanes simultaneously", "wrong1": "serializing array loops onto a single scalar bit", "wrong2": "increasing pipeline stalls through random memory jumps", "wrong3": "replacing virtual memory with uncached BIOS calls"},
        {"term": "Out-of-order execution", "prop": "dispatching independent ready instructions around stalled operands", "wrong1": "committing architectural state before exception checks finish", "wrong2": "executing instructions strictly in source-file line order", "wrong3": "removing reorder buffers from superscalar cores"},
        {"term": "Store buffer forwarding", "prop": "supplying recent pending stores directly to subsequent matching loads", "wrong1": "bypassing cache coherence across NUMA sockets permanently", "wrong2": "forcing write-through DRAM flushes on every register move", "wrong3": "disabling instruction decoding during interrupts"},
        {"term": "Spectre side-channel", "prop": "leaking transient speculative data via microarchitectural cache timing", "wrong1": "crashing user programs due to stack pointer underflow", "wrong2": "corrupting SATA sectors during power failure", "wrong3": "overheating voltage regulators via infinite loops"},
    ],
    "Machine Learning Foundations": [
        {"term": "TF-IDF weighting", "prop": "scaling term frequency inversely by document frequency across a corpus", "wrong1": "ranking words solely by raw character count", "wrong2": "ignoring rare discriminative terms in favor of stop words", "wrong3": "encrypting feature vectors with symmetric block ciphers"},
        {"term": "Cosine similarity", "prop": "measuring the normalized angular alignment between two non-zero vectors", "wrong1": "counting exact byte length differences of raw files", "wrong2": "computing the determinant of non-square label matrices", "wrong3": "multiplying unnormalized probabilities without priors"},
        {"term": "Regularization (L2)", "prop": "penalizing large squared weights to reduce model variance and overfitting", "wrong1": "removing validation splits to maximize training accuracy", "wrong2": "increasing polynomial degree until training error hits zero", "wrong3": "shuffling class labels before every gradient step"},
        {"term": "Stratified cross-validation", "prop": "preserving class label proportions across each evaluation fold", "wrong1": "leaking test set normalization statistics into training folds", "wrong2": "evaluating models solely on duplicate training samples", "wrong3": "dropping minority classes before computing precision"},
        {"term": "Precision-Recall trade-off", "prop": "balancing false positive rate against false negative coverage via thresholds", "wrong1": "assuming 99% accuracy guarantees zero false negatives on rare events", "wrong2": "maximizing recall by predicting positive for all inputs with zero precision cost", "wrong3": "measuring training wall-clock time instead of confusion counts"},
        {"term": "Logistic sigmoid function", "prop": "mapping real-valued logits smoothly into probabilities in (0, 1)", "wrong1": "projecting probabilities onto unbounded negative integers", "wrong2": "replacing gradient descent with bubble sort", "wrong3": "computing discrete prime factorizations"},
    ],
}

SCENARIO_FRAMES = [
    "In an enterprise assessment platform scenario ({code}), how is {term} accurately characterized?",
    "During a security architecture review ({code}), which statement best describes {term}?",
    "When designing resilient examination infrastructure ({code}), what is true about {term}?",
    "Regarding {term} in production systems ({code}), identify the accurate technical property.",
    "In the context of {topic} ({code}), which principle governs {term}?",
]

MSQ_FRAMES = [
    "Select all statements that accurately describe {term} and related safeguards in {topic} ({code}).",
    "Which of the following characteristics hold for {term} in a rigorous system design ({code})?",
    "Identify every valid technical claim regarding {term} ({code}).",
]

SECONDARY_FACTS = {
    "Applied Cryptography": "Secret keys must remain isolated from unauthenticated metadata.",
    "Network Security": "Cryptographic identity verification prevents passive and active spoofing.",
    "Operating Systems": "Hardware privilege rings enforce memory isolation boundaries.",
    "Database Systems": "ACID guarantees depend on durable logging and atomic commits.",
    "Algorithms & Complexity": "Asymptotic bounds characterize worst-case scaling with input size.",
    "Distributed Systems": "Partial failures and message delays require explicit fault tolerance.",
    "Web & API Security": "Server-side validation must never rely solely on client-side controls.",
    "Software Engineering": "Clear module boundaries prevent duplicated validation logic.",
    "Computer Architecture": "Microarchitectural state transitions impact both latency and side channels.",
    "Machine Learning Foundations": "Out-of-sample evaluation prevents overstated confidence metrics.",
}


def generate_synthetic_questions(
    num_setters: int = 40, questions_per_setter: int = 75, seed: int = 2026
) -> List[Dict[str, Any]]:
    """Generate 3,000 deterministic, varied MCQ & MSQ questions across 10 topics and 40 setters."""
    rng = random.Random(seed)
    questions: List[Dict[str, Any]] = []
    global_idx = 0

    for setter_idx in range(num_setters):
        for local_idx in range(questions_per_setter):
            topic_idx = (setter_idx * questions_per_setter + local_idx) % len(TOPICS)
            topic = TOPICS[topic_idx]
            concepts = TOPIC_CONCEPTS[topic]
            concept = concepts[(setter_idx + local_idx * 3) % len(concepts)]
            term = concept["term"]
            code = f"GP-{topic_idx + 1:02d}-S{setter_idx + 1:02d}-{local_idx + 1:02d}"

            # Smooth difficulty spectrum across 0.08..0.92 with slight jitter per item
            base_diff = 0.08 + 0.84 * ((local_idx % 25) / 24.0)
            difficulty = round(min(0.95, max(0.05, base_diff + rng.uniform(-0.04, 0.04))), 3)

            # ~25% MSQ, ~75% MCQ
            is_msq = (global_idx % 4 == 3)
            q_type = "MSQ" if is_msq else "MCQ"

            if not is_msq:
                frame = SCENARIO_FRAMES[(global_idx + setter_idx) % len(SCENARIO_FRAMES)]
                q_text = frame.format(code=code, term=term, topic=topic)
                choices = [
                    (concept["prop"].capitalize() + ".", True),
                    (concept["wrong1"].capitalize() + ".", False),
                    (concept["wrong2"].capitalize() + ".", False),
                    (concept["wrong3"].capitalize() + ".", False),
                ]
                rng.shuffle(choices)
                letters = ["A", "B", "C", "D"]
                correct_answers = [
                    letters[i] for i, (_, is_ok) in enumerate(choices) if is_ok
                ]
                explanation = (
                    f"{term} is characterized by {concept['prop']}. "
                    f"{SECONDARY_FACTS[topic]}"
                )
            else:
                frame = MSQ_FRAMES[(global_idx + local_idx) % len(MSQ_FRAMES)]
                q_text = frame.format(code=code, term=term, topic=topic)
                choices = [
                    (concept["prop"].capitalize() + ".", True),
                    (SECONDARY_FACTS[topic], True),
                    (concept["wrong1"].capitalize() + ".", False),
                    (concept["wrong2"].capitalize() + ".", False),
                ]
                rng.shuffle(choices)
                letters = ["A", "B", "C", "D"]
                correct_answers = sorted(
                    letters[i] for i, (_, is_ok) in enumerate(choices) if is_ok
                )
                explanation = (
                    f"Both {concept['prop']} and the core {topic} principle apply: "
                    f"{SECONDARY_FACTS[topic]}"
                )

            ext_id = f"SEED-{global_idx + 1:04d}"
            questions.append(
                {
                    "external_id": ext_id,
                    "question_text": q_text,
                    "option_a": choices[0][0],
                    "option_b": choices[1][0],
                    "option_c": choices[2][0],
                    "option_d": choices[3][0],
                    "question_type": q_type,
                    "correct_answers": correct_answers,
                    "explanation": explanation,
                    "topic": topic,
                    "difficulty": difficulty,
                    "setter_index": setter_idx,
                    "fingerprint": hashlib.sha256(q_text.encode("utf-8")).hexdigest()[:12],
                }
            )
            global_idx += 1

    return questions
