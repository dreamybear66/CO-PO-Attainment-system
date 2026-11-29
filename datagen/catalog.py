"""Fixed catalogue of the synthetic demo data: one department (Information Science and
Engineering), its B.E. programme, four faculty members, the courses, their COs and CO-PO maps,
prerequisites, CO dependencies, question papers and the demo state of every class.

Everything here is invented for the demo. No real student, mark or answer sheet is used.

Terms: 2026-27 odd is the current term (5th semester of the students admitted in 2024). The same
5th-semester courses ran in 2024-25 and 2025-26 (students admitted in 2022 and 2023), and every
cohort took the 3rd/4th-semester prerequisite courses one year before its 5th semester.
"""

DEPARTMENT = "Information Science and Engineering"
PROGRAM = {"name": "Information Science and Engineering", "degree": "B.E."}
EMAIL_DOMAIN = "rvce.edu.in"
USN_PREFIX = "1RV"          # USN = 1RV + 2-digit admission year + IS + 3-digit roll number
BRANCH = "IS"

# key, name, designation, email, username. One login per faculty member.
FACULTY = [
    ("kavitha", "Dr. Kavitha Srinivasan", "Professor", f"kavithas@{EMAIL_DOMAIN}", "kavitha"),
    ("rahul", "Dr. Rahul Menon", "Associate Professor", f"rahulm@{EMAIL_DOMAIN}", "rahul"),
    ("sneha", "Prof. Sneha Kulkarni", "Assistant Professor", f"snehak@{EMAIL_DOMAIN}", "sneha"),
    ("arjun", "Prof. Arjun Hegde", "Assistant Professor", f"arjunh@{EMAIL_DOMAIN}", "arjun"),
]

# Programme outcomes (PO1-PO12, the usual engineering graduate outcomes) and the programme's own
# outcomes (PSO1-PSO3).
PROGRAM_OUTCOMES = [
    ("PO1", "PO", "Engineering knowledge: Apply the knowledge of mathematics, science, engineering "
                  "fundamentals and an engineering specialisation to the solution of complex engineering problems."),
    ("PO2", "PO", "Problem analysis: Identify, formulate, review research literature and analyse complex "
                  "engineering problems reaching substantiated conclusions using first principles of mathematics, "
                  "natural sciences and engineering sciences."),
    ("PO3", "PO", "Design and development of solutions: Design solutions for complex engineering problems and "
                  "design system components or processes that meet the specified needs with appropriate "
                  "consideration for public health and safety, and cultural, societal and environmental considerations."),
    ("PO4", "PO", "Conduct investigations of complex problems: Use research-based knowledge and research methods "
                  "including design of experiments, analysis and interpretation of data, and synthesis of the "
                  "information to provide valid conclusions."),
    ("PO5", "PO", "Modern tool usage: Create, select and apply appropriate techniques, resources and modern "
                  "engineering and IT tools, including prediction and modelling, to complex engineering activities "
                  "with an understanding of the limitations."),
    ("PO6", "PO", "The engineer and society: Apply reasoning informed by contextual knowledge to assess societal, "
                  "health, safety, legal and cultural issues and the consequent responsibilities relevant to "
                  "professional engineering practice."),
    ("PO7", "PO", "Environment and sustainability: Understand the impact of professional engineering solutions in "
                  "societal and environmental contexts, and demonstrate the knowledge of, and need for, sustainable "
                  "development."),
    ("PO8", "PO", "Ethics: Apply ethical principles and commit to professional ethics, responsibilities and norms "
                  "of engineering practice."),
    ("PO9", "PO", "Individual and team work: Function effectively as an individual, and as a member or leader in "
                  "diverse teams and in multidisciplinary settings."),
    ("PO10", "PO", "Communication: Communicate effectively on complex engineering activities with the engineering "
                   "community and with society at large, such as writing effective reports and design documentation, "
                   "making effective presentations, and giving and receiving clear instructions."),
    ("PO11", "PO", "Project management and finance: Demonstrate knowledge and understanding of engineering and "
                   "management principles and apply these to one's own work, as a member and leader in a team, to "
                   "manage projects in multidisciplinary environments."),
    ("PO12", "PO", "Life-long learning: Recognise the need for, and have the preparation and ability to engage in, "
                   "independent and life-long learning in the broadest context of technological change."),
    ("PSO1", "PSO", "Apply data structures, algorithms, databases and software engineering practice to design and "
                    "build reliable information systems."),
    ("PSO2", "PSO", "Use computer networks, operating systems and distributed platforms to develop secure and "
                    "scalable computing solutions."),
    ("PSO3", "PSO", "Apply data analytics and machine learning to extract insight from data for real-world problems."),
]

# ---------------------------------------------------------------- courses
#
# code -> title, credits, semester, CIE test maxima (Part B of each CIE paper), COs.
# A CO is (statement, Bloom level, {PO code: strength 1-3}, ease). ease shifts how well a typical
# class scores on the CO (logit units; 0 = typical, negative = harder unit).

COURSES = {
    # ---- 5th semester, taught this term (2026-27 odd) and in 2024-25 and 2025-26
    "IS353IA": ("Computer Networks", 4, 5, [10, 10, 10, 10, 10], [
        ("Explain the layered architecture of computer networks and the functions of the physical layer",
         2, {"PO1": 3, "PO2": 1}, 0.3),
        ("Apply error control, flow control and medium access protocols at the data link layer",
         3, {"PO1": 3, "PO2": 2, "PO3": 1}, 0.0),
        ("Apply IP addressing, subnetting and routing algorithms to design networks",
         3, {"PO1": 2, "PO2": 3, "PO3": 2, "PSO2": 3}, -0.2),
        ("Analyse transport layer protocols for reliable data transfer and congestion control",
         4, {"PO2": 3, "PO4": 2, "PSO2": 2}, -0.3),
        ("Describe application layer protocols such as DNS, HTTP and SMTP and basic network security",
         2, {"PO1": 2, "PO5": 2, "PO12": 1, "PSO2": 2}, 0.2),
    ]),
    "IS352IA": ("Database Management Systems", 4, 5, [10, 10, 10, 10, 10], [
        ("Describe database system concepts and model data with entity-relationship diagrams",
         2, {"PO1": 3, "PO3": 2, "PSO1": 2}, 0.3),
        ("Write relational algebra expressions and SQL queries to retrieve and manipulate data",
         3, {"PO1": 2, "PO2": 2, "PO5": 3, "PO10": 1, "PSO1": 3}, 0.1),
        ("Apply functional dependencies and normal forms to design relational schemas",
         3, {"PO2": 3, "PO3": 3, "PSO1": 3}, -0.1),
        ("Analyse file organisation, B+ tree and hash indexing, and query processing",
         4, {"PO2": 2, "PO4": 2, "PSO1": 2}, -0.2),
        ("Explain transaction processing, concurrency control and recovery techniques",
         2, {"PO1": 2, "PO3": 1, "PO8": 1, "PSO2": 2}, 0.1),
    ]),
    "IS356IA": ("Operating Systems", 4, 5, [10, 10, 10, 10, 10], [
        ("Explain operating system structures, system calls and process concepts",
         2, {"PO1": 3, "PO2": 1}, 0.3),
        ("Apply CPU scheduling algorithms and evaluate their performance",
         3, {"PO1": 2, "PO2": 3, "PO4": 1}, 0.1),
        ("Apply synchronisation tools to solve process coordination and deadlock problems",
         3, {"PO2": 3, "PO3": 2, "PSO2": 2}, -0.3),
        ("Analyse memory management techniques including paging, segmentation and virtual memory",
         4, {"PO2": 3, "PO4": 2, "PSO2": 2}, -0.2),
        ("Describe file systems, mass storage structure and protection mechanisms",
         2, {"PO1": 2, "PO5": 1, "PO6": 1, "PSO2": 2}, 0.2),
    ]),
    "IS351TA": ("Theory of Computation", 3, 5, [10, 10, 10, 10, 10], [
        ("Design deterministic and non-deterministic finite automata for regular languages",
         3, {"PO1": 3, "PO2": 2}, 0.2),
        ("Apply regular expressions and the pumping lemma to characterise regular languages",
         3, {"PO1": 2, "PO2": 3}, -0.1),
        ("Construct context-free grammars and pushdown automata for context-free languages",
         3, {"PO2": 3, "PO3": 2}, -0.2),
        ("Design Turing machines and explain decidability and undecidability",
         4, {"PO2": 2, "PO4": 2, "PO12": 1}, -0.4),
    ]),
    "IS355IA": ("Artificial Intelligence and Machine Learning", 4, 5, [10, 10, 10, 10, 10], [
        ("Explain intelligent agents and formulate problems as state-space search",
         2, {"PO1": 3, "PO2": 2}, 0.3),
        ("Apply uninformed and heuristic search algorithms to solve problems",
         3, {"PO1": 2, "PO2": 3, "PO3": 2}, 0.0),
        ("Represent knowledge in propositional and first-order logic and perform inference",
         3, {"PO1": 2, "PO2": 2}, -0.2),
        ("Apply probability and Bayesian reasoning to decide under uncertainty",
         3, {"PO2": 3, "PO4": 2, "PSO3": 2}, -0.3),
        ("Build supervised learning models such as decision trees, regression and k-NN",
         3, {"PO3": 2, "PO5": 3, "PSO3": 3}, 0.1),
        ("Evaluate machine learning models with suitable metrics and validation methods",
         5, {"PO4": 3, "PO5": 2, "PO7": 1, "PSO3": 3}, 0.0),
    ]),
    "IS354TA": ("Software Engineering", 3, 5, [10, 10, 10, 10, 10], [
        ("Compare software process models and apply agile practices to a project",
         2, {"PO1": 2, "PO9": 2, "PO11": 2, "PO12": 1}, 0.4),
        ("Elicit, analyse and specify software requirements with use cases and UML models",
         3, {"PO2": 2, "PO3": 2, "PO10": 2, "PSO1": 2}, 0.2),
        ("Apply design principles and architectural patterns to design software systems",
         3, {"PO3": 3, "PO5": 2, "PO6": 1, "PSO1": 3}, 0.0),
        ("Apply testing strategies, estimation and scheduling to manage a software project",
         3, {"PO5": 2, "PO8": 1, "PO9": 2, "PO11": 3, "PSO1": 2}, -0.1),
    ]),
    # ---- prerequisites: 3rd semester (odd term) and 4th semester (even term)
    "IS232IA": ("Data Structures and Applications", 4, 3, [10, 10, 10, 10, 10], [
        ("Implement stacks and queues and apply them to expression evaluation and scheduling",
         3, {"PO1": 3, "PO2": 2, "PSO1": 2}, 0.3),
        ("Implement singly, doubly and circular linked lists for dynamic data",
         3, {"PO1": 2, "PO3": 2, "PSO1": 2}, 0.1),
        ("Apply binary trees, binary search trees and heaps to search and priority problems",
         3, {"PO2": 3, "PO3": 2, "PSO1": 3}, -0.1),
        ("Apply hashing and collision resolution techniques for fast lookup",
         3, {"PO2": 2, "PO3": 2, "PSO1": 2}, 0.0),
        ("Implement graph representations and traversal algorithms",
         3, {"PO2": 2, "PO3": 2, "PO5": 1, "PSO1": 2}, -0.2),
    ]),
    "MA231TC": ("Discrete Mathematics and Graph Theory", 3, 3, [10, 10, 10, 10, 10], [
        ("Apply propositional and predicate logic to test the validity of arguments",
         3, {"PO1": 3, "PO2": 2}, 0.2),
        ("Apply set theory, relations and functions to model discrete structures",
         3, {"PO1": 3, "PO2": 2}, 0.0),
        ("Use mathematical induction and recurrence relations to prove results",
         3, {"PO1": 2, "PO2": 3}, -0.2),
        ("Solve counting problems with permutations, combinations and the pigeonhole principle",
         3, {"PO1": 2, "PO2": 2}, 0.0),
        ("Model problems with graphs, trees, paths and graph colouring",
         3, {"PO1": 2, "PO2": 2, "PO3": 1}, 0.1),
    ]),
    "IS233TA": ("Computer Organisation and Architecture", 3, 3, [10, 10, 10, 10, 10], [
        ("Explain the basic structure of computers, instruction formats and addressing modes",
         2, {"PO1": 3, "PO2": 1}, 0.3),
        ("Analyse arithmetic circuits and the design of the processing unit",
         4, {"PO1": 2, "PO2": 3}, -0.2),
        ("Explain the memory hierarchy, cache mapping and support for virtual memory",
         2, {"PO1": 3, "PO2": 2, "PSO2": 1}, 0.0),
        ("Describe input-output organisation, interrupts, DMA and pipelining",
         2, {"PO1": 2, "PO3": 1, "PSO2": 1}, 0.1),
    ]),
    "IS242IA": ("Design and Analysis of Algorithms", 4, 4, [10, 10, 10, 10, 10], [
        ("Analyse the time and space complexity of algorithms using asymptotic notation",
         4, {"PO1": 3, "PO2": 3}, 0.0),
        ("Apply divide-and-conquer and decrease-and-conquer techniques",
         3, {"PO1": 2, "PO2": 2, "PO3": 2}, 0.2),
        ("Apply greedy techniques and graph algorithms such as shortest paths and spanning trees",
         3, {"PO2": 3, "PO3": 2, "PSO1": 2}, 0.0),
        ("Apply dynamic programming to optimisation problems",
         3, {"PO2": 3, "PO3": 2, "PO4": 1}, -0.3),
        ("Explain backtracking, branch-and-bound and the classes P and NP",
         2, {"PO1": 2, "PO2": 2, "PO12": 1}, 0.1),
    ]),
}

QUIZ_MAXIMA = [2, 2, 2, 2, 2]          # Part A of every CIE paper: five short questions, 10 marks
SEE_SHORT = [2] * 10                   # SEE Q1-Q10: short answers, 20 marks
SEE_LONG = [16] * 5                    # SEE Q11-Q15: long answers, 80 marks (paper out of 100)
EL_MAX = 20

# Assessment names, as docs/api.md names them (CIE n = Quiz n + Test n, scanned together).
QUIZ_NAME = "Quiz {n}"
TEST_NAME = "Test {n}"
SEE_NAME = "SEE"

# course -> its prerequisite courses
PREREQUISITES = {
    "IS352IA": ["IS232IA", "MA231TC"],
    "IS353IA": ["IS242IA"],
    "IS356IA": ["IS233TA", "IS232IA"],
    "IS351TA": ["MA231TC"],
    "IS355IA": ["IS242IA", "MA231TC"],
    "IS242IA": ["IS232IA", "MA231TC"],
}

# (course, CO) depends on (prerequisite course, CO), strength 1-3: the graph root-cause analysis
# walks. CN CO3 -> DAA CO3 -> DS CO5 gives a two-level path.
CO_DEPENDENCIES = [
    (("IS352IA", 3), ("MA231TC", 2), 3),    # normalisation <- relations and functions (planted cause)
    (("IS352IA", 3), ("MA231TC", 1), 2),    # normalisation <- logic (declared, no real link: decoy)
    (("IS352IA", 4), ("IS232IA", 3), 3),    # indexing <- trees
    (("IS352IA", 4), ("IS232IA", 4), 2),    # indexing <- hashing
    (("IS352IA", 2), ("MA231TC", 2), 2),    # relational algebra <- sets and relations
    (("IS353IA", 3), ("IS242IA", 3), 2),    # routing <- graph algorithms
    (("IS242IA", 3), ("IS232IA", 5), 3),    # graph algorithms <- graph traversal
    (("IS242IA", 1), ("MA231TC", 3), 2),    # complexity <- recurrences
    (("IS356IA", 4), ("IS233TA", 3), 3),    # virtual memory <- memory hierarchy
    (("IS356IA", 2), ("IS232IA", 1), 1),    # scheduling <- queues
    (("IS351TA", 1), ("MA231TC", 1), 2),    # automata <- logic
    (("IS351TA", 2), ("MA231TC", 3), 2),    # pumping lemma <- induction
    (("IS355IA", 2), ("IS242IA", 3), 3),    # search <- graph algorithms
    (("IS355IA", 3), ("MA231TC", 1), 3),    # logic in AI <- logic
    (("IS355IA", 4), ("MA231TC", 4), 2),    # probability <- counting
]

# ---------------------------------------------------------------- rules

# Two rule versions: classes keep the version of their term (2023-24 used target 55 %).
CONFIGS = [
    {"valid_from": "2021-08-01", "valid_to": "2024-08-01", "target_pct": 55},
    {"valid_from": "2024-08-01", "valid_to": None, "target_pct": 60},
]
CONFIG_COMMON = {"l3_pct": 70, "l2_pct": 60, "l1_pct": 50, "co_target_level": 2.0, "po_target_level": 2.0,
                 "cie_best_of": 2, "total_cie_weight": 30, "total_el_weight": 20, "total_see_weight": 50,
                 "rc_min_n": 20, "rc_min_r": 0.40}
COMPONENT_WEIGHTS = {"QUIZ": 20, "TEST": 30, "SEE": 50}

# ---------------------------------------------------------------- cohorts and classes

COHORTS = [2022, 2023, 2024]           # admission years; 2024 is in its 5th semester now
CURRENT = (2026, "odd")                # 2026-27 odd
SECTIONS = {"A": 60, "B": 59}          # section -> students

# Who teaches what. Prerequisite courses: one teacher for both sections, every year.
PREREQ_TEACHER = {"IS232IA": "sneha", "MA231TC": "arjun", "IS233TA": "rahul", "IS242IA": "kavitha"}

# The 12 classes of the current term: (course, section) -> (faculty, demo state). States:
#   done        CIE 1-3, SEE and EL marks in and locked; results computed
#   cie2        CIE 1 and CIE 2 locked; CIE 3 and SEE not yet written
#   cie2_saved  CIE 1 locked; CIE 2 marks saved but not locked yet
#   cie1        CIE 1 locked
#   setup       class list and COs ready, no marks yet (scan from the start)
CURRENT_CLASSES = {
    ("IS352IA", "A"): ("kavitha", "done"),
    ("IS352IA", "B"): ("kavitha", "cie2"),
    ("IS354TA", "A"): ("kavitha", "setup"),
    ("IS353IA", "A"): ("rahul", "cie2"),
    ("IS353IA", "B"): ("rahul", "cie2_saved"),
    ("IS354TA", "B"): ("rahul", "setup"),
    ("IS355IA", "A"): ("sneha", "done"),
    ("IS355IA", "B"): ("sneha", "cie2"),
    ("IS356IA", "A"): ("sneha", "cie2_saved"),
    ("IS351TA", "A"): ("arjun", "cie2"),
    ("IS351TA", "B"): ("arjun", "cie1"),
    ("IS356IA", "B"): ("arjun", "done"),
}
# Earlier years of the 5th-semester courses: same teachers, sections swapped in alternate years.
STATE_SITTINGS = {"done": ["CIE1", "CIE2", "CIE3", "SEE"], "cie2": ["CIE1", "CIE2"],
                  "cie2_saved": ["CIE1", "CIE2"], "cie1": ["CIE1"], "setup": []}
STATE_LOCKED = {"done": ["CIE1", "CIE2", "CIE3", "SEE"], "cie2": ["CIE1", "CIE2"],
                "cie2_saved": ["CIE1"], "cie1": ["CIE1"], "setup": []}
SITTINGS = ["CIE1", "CIE2", "CIE3", "SEE"]

# The presenter: logs in as this faculty member. Their classes show every step: a finished class
# with a CO below target (root cause), a class part-way through the term (scan CIE 3, then the
# SEE) and a new class with no marks (scan CIE 1). Sample scans are made for every sitting of the
# presenter's classes that has no marks yet.
PRESENTER = "kavitha"
PRESENTER_CLASS = ("IS352IA", "B")     # part-way: the live scan of CIE 3

# ---------------------------------------------------------------- planted root-cause case
#
# The 2024 cohort found relations and functions (Discrete Mathematics CO2, 2025-26) hard: about
# half of them carry a gap there. DBMS CO3 (normalisation, 2026-27) builds on it, so the same
# students fall short there and DBMS section A ends below target on CO3. Discrete Mathematics CO1
# (logic) is also declared as a prerequisite of DBMS CO3 but has no real link: the analysis has to
# tell the two apart from the marks.
PLANT = {
    "cohort": 2024,
    "weak": ("IS352IA", 3),
    "cause": ("MA231TC", 2),
    "decoy": ("MA231TC", 1),
    "gap_share": 0.5,          # share of the cohort with the gap
    "gap": 1.6,                # how far below their usual level (latent sd units)
    "link": 0.85,              # how closely the weak CO follows the cause CO
}
PLANT_CLASS = ("IS352IA", "A")

# ---------------------------------------------------------------- question text for the sample scans
#
# By course and CO, so a scanned paper's questions read like the unit they test. No digits at the
# end of a line: the paper reader takes the last numbers on a line as marks.

QUESTION_STEMS = {
    "IS353IA": {
        1: ["Define bandwidth and throughput", "Compare the OSI and TCP/IP models",
            "Explain circuit and packet switching", "List the guided transmission media",
            "Describe line coding with an example", "Explain the layered network architecture"],
        2: ["Explain framing with byte stuffing", "Compute the CRC for the given data",
            "Explain sliding window protocols", "Compare pure and slotted ALOHA",
            "Explain CSMA/CD with a flowchart", "Describe the Ethernet frame format"],
        3: ["Explain IPv4 addressing and subnetting", "Apply the distance vector algorithm",
            "Explain link state routing", "Compare the IPv4 and IPv6 headers",
            "Explain how ARP resolves an address", "Subnet the given network address"],
        4: ["Explain the TCP three-way handshake", "Compare TCP and UDP",
            "Explain TCP congestion control", "Describe flow control in TCP",
            "Explain the TCP segment header", "Discuss slow start and fast retransmit"],
        5: ["Explain how DNS resolves a name", "Describe an HTTP request and response",
            "Explain SMTP and POP for email", "Compare persistent and non-persistent HTTP",
            "Explain the role of web caching", "Describe symmetric key encryption"],
    },
    "IS352IA": {
        1: ["Define a candidate key", "Give an example of a weak entity",
            "Explain the three-schema architecture", "Draw the ER diagram for the case",
            "Map the ER diagram to relations", "Explain data independence"],
        2: ["Write SQL for the given queries", "Express the query in relational algebra",
            "Explain the outer join with an example", "Write a nested query with EXISTS",
            "Create a view and a trigger for the rule", "Explain GROUP BY and HAVING"],
        3: ["State the closure of an attribute set", "Find the candidate keys of R",
            "Normalise the relation to BCNF", "Check the decomposition is lossless",
            "Find a minimal cover of the FDs", "Explain 3NF with an example"],
        4: ["Compare B+ tree and hash indexes", "Insert the keys into a B+ tree",
            "Explain extendible hashing", "Estimate the cost of the join",
            "Explain primary and secondary indexes", "Describe query optimisation steps"],
        5: ["What does ACID stand for", "Name two isolation levels",
            "Explain two-phase locking", "Trace the recovery log",
            "Test the schedule for serialisability", "Explain deadlock prevention in a DBMS"],
    },
    "IS356IA": {
        1: ["Define a system call", "Explain the process control block",
            "Draw the process state diagram", "Compare monolithic and microkernels",
            "Explain fork and exec", "Describe interprocess communication"],
        2: ["Define turnaround time", "Draw the Gantt chart for round robin",
            "Compare SJF and priority scheduling", "Find the average waiting time",
            "Explain multilevel feedback queues", "Explain real-time scheduling"],
        3: ["Define a critical section", "Solve producer-consumer with semaphores",
            "Explain Peterson's solution", "Apply the banker's algorithm",
            "State the conditions for deadlock", "Explain monitors with an example"],
        4: ["Define internal fragmentation", "Translate the logical address",
            "Compare paging and segmentation", "Simulate LRU page replacement",
            "Explain thrashing and working sets", "Explain the TLB with an example"],
        5: ["List the file access methods", "Compare contiguous and linked allocation",
            "Apply the SCAN disk scheduling algorithm", "Explain RAID levels",
            "Explain the access matrix", "Describe directory structures"],
    },
    "IS351TA": {
        1: ["Define a DFA", "Design a DFA for the language",
            "Convert the NFA to a DFA", "Minimise the given DFA",
            "Explain epsilon-NFA with an example", "Compare DFA and NFA"],
        2: ["Write a regular expression for the language", "Convert the regular expression to an NFA",
            "Prove the language is not regular", "State the closure properties of regular languages",
            "Apply Arden's theorem", "Explain the pumping lemma"],
        3: ["Define a context-free grammar", "Show the grammar is ambiguous",
            "Convert the grammar to Chomsky normal form", "Design a PDA for the language",
            "Write a leftmost derivation", "Convert the CFG to a PDA"],
        4: ["Define a Turing machine", "Design a Turing machine for the language",
            "Explain the halting problem", "Explain Post's correspondence problem",
            "Compare decidable and recognisable languages", "Explain multitape Turing machines"],
    },
    "IS355IA": {
        1: ["Define a rational agent", "Formulate the puzzle as a search problem",
            "Describe the PEAS of the agent", "Compare agent types",
            "Explain the properties of environments", "Explain problem formulation"],
        2: ["Trace breadth-first search on the graph", "Apply A-star search to the map",
            "Compare BFS and DFS", "Explain admissible heuristics",
            "Apply minimax with alpha-beta pruning", "Explain hill climbing"],
        3: ["Convert the sentence to CNF", "Prove the goal by resolution",
            "Write the facts in first-order logic", "Apply forward chaining",
            "Explain unification with an example", "Explain backward chaining"],
        4: ["State Bayes' rule", "Compute the posterior probability",
            "Draw the Bayesian network", "Apply naive Bayes to the data",
            "Explain conditional independence", "Explain inference by enumeration"],
        5: ["Build the decision tree for the data", "Fit linear regression to the points",
            "Classify the point with k-NN", "Explain overfitting",
            "Compute the information gain", "Explain logistic regression"],
        6: ["Define precision and recall", "Explain k-fold cross-validation",
            "Draw the confusion matrix", "Compare the two models",
            "Explain the bias-variance trade-off", "Explain the ROC curve"],
    },
    "IS354TA": {
        1: ["Define software engineering", "Compare waterfall and spiral models",
            "Explain the Scrum framework", "List the agile principles",
            "Explain incremental delivery", "Describe extreme programming practices"],
        2: ["Define a functional requirement", "Draw the use case diagram",
            "Write the requirements specification", "Draw the class diagram",
            "Draw the sequence diagram for the case", "Explain requirements validation"],
        3: ["Define cohesion and coupling", "Explain the MVC pattern",
            "Apply the observer pattern", "Compare layered and client-server styles",
            "Design the architecture for the system", "Explain design principles"],
        4: ["Define a test case", "Design black-box tests for the module",
            "Compute the cyclomatic complexity", "Estimate effort with COCOMO",
            "Draw the project schedule network", "Explain risk management"],
    },
}
