## Submodular Function Maximization for Group Elevator Scheduling

Srikumar Ramalingam School of Computing, University of Utah, USA srikumar@cs.utah.com

Arvind U. Raghunathan, Daniel Nikovski Mitsubishi Electric Research Laboratories (MERL), Cambridge, MA, USA {raghunathan,nikovski}@merl.com

Abstract

We propose a novel approach for group elevator scheduling by formulating it as the maximization of submodular function under a matroid constraint. In particular, we propose to model the total waiting time of passengers using a quadratic Boolean function. The unary and pairwise terms in the function denote the waiting time for single and pairwise allocation of passengers to elevators, respectively. We show that this objective function is submodular. The matroid constraints ensure that every passenger is allocated to exactly one elevator. We use a greedy algorithm to maximize the submodular objective function, and derive provable guarantees on the optimality of the solution. We tested our algorithm using Elevate 8, a commercial-grade elevator simulator that allows simulation with a wide range of elevator settings. We achieve significant improvement over the existing algorithms.

Introduction Group elevator scheduling refers to the problem of assigning passenger requests to specific elevators. We exemplify this using a specific example below. Consider a building with F = 8 floors and C = 3 elevator cars as shown in Figure 1. Passengers requesting elevator service press the call buttons on their respective floors to signal the direction of their rides. We refer to these as hall calls. For example, there are two hall calls on the floors 2 and 7 requesting service to higher and lower floors respectively. From the standpoint of the elevators, the direction of travel of the hall calls are known. However, the number of passengers behind a hall call and their destinations are typically not available in most elevator systems. The waiting passengers are unaware of the locations of individual cars, their moving directions, or the cars assigned to service them. For example in Figure 1, the first elevator car C1 is at the floor 3 and moving upward to service a passenger in the car going to floor 5. This information is only available after the passenger enters the car and presses the particular floor button in the elevator car. We refer to such requests from passengers in the cars as car calls. The elevator cars C2 and C3 are moving downwards and upwards to service their respective passenger requests. At each floor, we have hall call buttons in upward and downward

Copyright c© 2017, Association for the Advancement of Artificial Intelligence (www.aaai.org). All rights reserved.

Figure 1: A typical elevator system with 3 elevator cars and 8 floors. The three elevator cars C1, C2, and C3 are moving to serve the requests of the passengers that are in their cars. Passengers indicate the preference for their rides by pressing the upward or downward buttons.

directions. In a building with F floors we can have a maximum of 2F − 2 hall calls (there can be hall calls in only one direction at the lobby and the top floors) at any time. With C elevator cars, we can have a maximum of C 2F−2 assignments of hall calls to elevators. Given this incomplete information of the waiting passengers and the huge search space, the scheduler in an elevator system has the responsibility of assigning a particular elevator to service each of the hall calls. In general, the schedulers assign the hall calls to elevator cars to optimize some criteria such as the average waiting time, total travel time of the passengers, energy consumption, etc. In addition, the potential human-system interactions only serve to complicate the decision-making as even a gentle gesture of keeping the elevator door open for arriving passengers can render a particular assignment suboptimal. As a result, the schedulers must constantly improvise and potentially change the assignments of hall calls to elevators as new information is revealed over time. In fact, such reassignments are completely oblivious to the waiting passengers. Consequently, the problem of group elevator scheduling is a hard problem and continues to be researched due to its practical significance. In this paper, we address the problem of assigning the hall calls to elevator cars so as to minimize the average waiting

Proceedings of the Twenty-Seventh International Conference on Automated Planning and Scheduling (ICAPS 2017)

233

time (AWT) of the passengers. The waiting time of a single passenger is the time taken from the moment the passenger presses the hall call button at a floor to the instant at which the passenger is picked up. We address the more prevalent elevator systems wherein:

- Hall calls do not provide information on destination

floors.

- Number of passengers behind a hall call is not known.

- No prediction of future passengers is available.

- Reassignment of hall calls is allowed.

In this setting, it is not possible to compute the exact waiting time. Consequently, we use information on the current car calls and the motion of the elevator car to compute an estimate of the waiting times. Reassignment of hall calls to elevators, wherein the scheduler can modify the previous assignments as long as the hall call has not been serviced, helps to mitigate the effect of the uncertainty in the hall calls. We propose an approximation algorithm to determine the assignments that minimize the estimated average waiting times.

### Prior Work

Most of the existing methods address one or more of the following scenarios:

- Sensing and User Inputs: Algorithms that rely on addi-

tional user-interface devices that allow the users to enter their destination floors, or the use of sensors to detect the number of passengers waiting at each floor.

- Traffic-patterns: Algorithms that are tailor-made for spe-

cific traffic patterns.

- Design Criteria: Algorithms that are motivated by differ-

ent design criteria such as estimated time of arrival, average waiting time, etc.

Sensing and User Inputs In a destination control elevator system, the passengers provide the destination information to the scheduler before they board the cars. Several AI techniques (Koehler and Ottiger

2002. have been used to address the scheduling of desti-

nation control systems, and this problem has been shown to be NP-hard even in the simplest settings (Seckinger and Koehler 1999). In the case of full destination control scenario, the problem of group elevator scheduling can be formulated using planning domain definition language (PDDL) (Koehler and Schuster 2000; Koehler and Ottiger

2002. .

In the presence of complete information, elevator scheduling problem has been addressed using mixed integer linear programming (MILP) (Ruokokoski, Ehtamo, and Pardalos 2015; Xu and Feng 2016). Genetic algorithms have also been proposed to generate control policy for elevator scheduling (Dai et al. 2010). In studies dating back to 1995, computer vision algorithms have been proposed to automatically count the number of passengers waiting at each floor, but they are not commonly used due to the cost of retro-fitting existing instal-

lations (Schofield, Stonham, and Mehta 1995). The availability of complete information may become feasible in the case of new and high-rise buildings, but the market for such buildings is much smaller than existing installations. Hence, improving the performance of schedulers with incomplete information continues to be a very relevant and challenging problem to date.

Traffic-patterns Elevator traffic patterns can broadly be classified into three types: up-peak, down-peak, and inter-floor. In the up-peak case, passengers always enter the elevator system at the lobby and request upward rides. In the case of down-peak, the passengers request downward rides from all floors to the lobby. In the case of inter-floor the passengers request upward or downward rides between different floors, but not to or from the lobby. For up-peak traffic case, special purpose algorithms are developed based on queuing theory (Pepyne and Cassandras 1997). In the down-peak case, efficient algorithms have been developed using Finite Intervisit Minimization (FIM) and Empty the System Algorithm (ESA) (Bao et al. 1994). The intensity of each traffic pattern can be represented using fuzzy variables and fuzzy logic can be used for the assignment of cars to hall calls (Ujihara and Tsuji 1988; Ujihara and Amano 1994). In particular, the fuzzy rules can be used to identify the specific pattern and this can allocate a specific control algorithm for scheduling. Most of the time, the traffic patterns can be seen as the combination of these three basic patterns, e.g., at lunch time it could be 45 % down-peak, 45 % up-peak, and 10 % interfloor. One of the biggest challenges in exploiting this traffic pattern is the difficulty in accurate detection and the high frequency at which these patterns change. Neural networks and reinforcement learning methods have also been used for elevator scheduling problems (Crites and Barto 1996; Markon, Kita, and Nishikawa 1994). In particular, Crites and Barto combined neural networks and Q-learning to demonstrate improved performance over FIM and ESA for one specific down-peak scenario (Crites and Barto 1996). However, it took about 60,000 hours of training time and thereby impractical for real elevator systems. On the other hand, with the recent progress in deep learning methods with the use of GPUs, this might be an interesting future direction. There have been algorithms that use dynamic programming to compute the exact minimization of average waiting time (AWT) (Nikovski and Brand 2003). Their approach was to model it as Markov decision process (MDP). However, they assume that the number of passengers waiting behind a hall call is known.

Design Criteria One of the popular elevator scheduling policy is collective control, where the cars stop at the nearest call in the running direction (Strakosch 1998). In particular, the system computes the travel distances between hall calls and elevators. The scheduler assigns the hall call to the ”nearest” car in terms of the distance. This strategy is not optimal and usu-

234

ally results in bunching, where several cars arrive at the same floor at the same time. We can also allocate hall calls by minimizing the estimated time of arrival (ETA) instead of the distance. To avoid the problem of bunching, we can use other approaches such as zoning or sectoring, where we partition the building into zones and each car can serve only one zone. In other words, we consider the same number of zones as the number of elevators. This strategy improves performance when the traffic is downwards towards the lobby. It has been shown that this strategy is also suboptimal when too many passengers arrive in the same zone (Barney and dos Santos 1985; Strakosch 1998). Relative system response (RSR) is a scheduling strategy used by Otis Elevator company to optimize a heuristic criterion based on a weighted sum of penalties and bonuses computed for every car, without any explicit relation to the actual AWT (Bittar 1982). Another criteria used by Otis that is well correlated with AWT is remaining response time (RRT), which is the time required by a car to reach the floor of the hall call (Powell and Williams 1992). Approximate methods have been used to compute the average waiting time (AWT) by predicting the number of stops for passenger pickups and the most likely floor at which the car reverses its direction (Siikonen 1997; Cho, Gagov, and Kwon 1999; Barney and dos Santos 1985).

Our Contributions

- To the best of our knowledge, we are not aware of any

group elevator scheduling algorithm that is based on submodularity. In this work, we show that the problem of group elevator scheduling can be formulated as the maximization of submodular functions under a matroid constraint. Submodularity is one of the key concepts in machine learning, computer vision, economics, and game theory. Recently it has found application in such diverse domains as: sensor placement (Guestrin, Krause, and Singh 2008), outbreak detection (Leskovec et al. 2007), word alignment (Lin and Bilmes 2011), clustering (Liu et al. 2013), viral marketing (Kempe, Kleinberg, and Tardos 2003), and finding diverse subsets in structured item sets (Prasad, Jegelka, and Batra 2014).

- Our formulation enables the use of a simple greedy algo-

rithm with guarantees on the optimality of the solution.

- We use as objective a quadratic Boolean function that ap-

proximates the average waiting times of passengers.

- Existing efforts in the literature demonstrate their ad-

vantages using customized simulation data, which makes it harder to evaluate and understand their usefulness. We evaluate using Elevate 8 and show consistent and significant improvement over the implemented standard scheduling algorithms in Elevate 8 over a wide variety of elevator settings.

### Background

In this section, we briefly define useful entities such as set functions, submodularity, and matroids.

Notations: Let B denote the Boolean set {0,1} and R the set of reals. We use x to denote vectors. Definition 1. A set function F: 2 E → R, where E is a finite set, maps a set to a real number. A set function can also be seen as a pseudo-Boolean function (Boros and Hammer

2002. that takes a Boolean vector as argument and returns

a real number. Definition 2. A set function F: 2 E → R is submodular if for all A, B ⊆ E with B ⊆ A and e ∈ E\A, we have:

F(A ∪ {e}) − F(A) ≤ F(B ∪ {e}) − F(B). (1)

This property is also referred to as diminishing return since the gain from adding an element to a small set B is never smaller than adding it to a superset A ⊃ B (Nemhauser, Wolsey, and Fisher 1978). Definition 3. A set function F is monotonically increasing if for all A, B ⊆ E and B ⊆ A, we have:

F(B) ≤ F(A). (2)

Definition 4. A matroid is an ordered pair M = (E,I) consisting of a finite set E and a collection I of subsets of E satisfying the following three conditions:

1. ∅ ∈ I.

2. If I ∈ I and I

′ ⊆ I, then I ′ ∈ I.

3. If I1 and I2 are in I and |I1| < |I2|, then there is an

element e ∈ I2 − I1 such that I1 ∪ {e} ∈ I. The members of I are the independent sets of M. Note that there exist several other definitions for matroids that are equivalent. For more details, one can refer to (Oxley 1992). Definition 5. Let E1, . . . , En be the partition of the finite set E and let k1, . . . , kn be positive integers. The ordered pair M = (E,I) is a partition matroid if:

I = {I: I ⊆ E, |I ∩ Ei| ≤ ki,1 ≤ i ≤ n}. (3)

### Problem Formulation

In this section, we formulate group elevator scheduling as a quadratic Boolean optimization problem. The qualifier “quadratic” is due to our choice of model for the waiting times of passengers. To set the stage, suppose there are N hall calls that need to be assigned to elevators. Note that these N hall calls include previously assigned calls that are considered for reassignment and new hall calls that have just requested service. We do not allow reassignment when the assigned car is already close to servicing the assigned hall call. The decision variables in the problem are denoted by x c i. The variable x c i is a Boolean variable to denote the assignment of the hall call i to elevator car c:

x c i =

{ 1 if the hall call i is assigned to car c, 0 otherwise. (4)

Let x ∈ {0,1} N·C denote the vector storing all the assignments {x 1 1, x 1 2, . . . , x 1 N, . . . , x C N}. In any feasible assignment of hall calls to elevator cars, each hall call must be

235

assigned to exactly one elevator car. This can be imposed through the constraint, ∑C

c=1 x c i = 1, ∀i ∈ {1, ..., N}. (5)

The number of feasible assignments is C N . If we denote the waiting time associated with a feasible assignment x as w true (x) then the group elevator scheduling problem can be posed as minimizing w true (x) over all feasible assignments x. Clearly, computing the terms in the objective of such an optimization problem is an onerous task and is infeasible for real elevator systems in which decisions are typically made every second or fractions of a second. To alleviate this bottleneck we propose the following approximation for the total waiting time to serve the hall calls,

g(x) = ∑N

i=1

∑C

c=1 w c i x c i + ∑N

i=1

∑N

j=i+1

∑C

c=1 w c ijx c ix c j (6)

where w c i, w c ij are computed based on the current state of the elevator car c as explained next. The term w c i is the waiting time for car c to pick up the passenger(s) for hall call i given the current set of car calls for the car c. Consider the assignment of the hall calls to car C1 in Figure 1. We first consider the assignment of hall call on floor 3 to car C1 as shown in Figure 2(a). Since C1 already has a car call to floor 5 the waiting time for the hall call can be computed as w c i = t3→5 + tdoor + t5→2 where ti→j represents the time to travel from floor i to floor j and tdoor includes the sum of door opening, dwell and closing times. Car C1 moves from a state of rest to state of rest when it travels from floor 5 to floor 2. On other hand, for the journey from floor 3 to 5 the car may already be in motion or at rest. Hence, the time required needs to be computed according to the kinematic state of the elevator car. Such kinematic formulas have been derived in (Peters 1993) as a function of the velocity, acceleration and jerk of the car and the maximum limits for the same. Note that the other hall calls are completely ignored in performing this computation. We refer to this as unary term since the influence of other hall calls are completely ignored in the computation. In a similar manner, we can compute the waiting time w c j for picking the passenger requesting hall call from floor 7 (refer Figure 2(b)). The term w c ij represents the excess over the w c i + w c j that is incurred when both hall calls i and j are assigned to the same car c. We refer to this term as pairwise term. In other words, (w c i + w c j + w c ij) is the total waiting time to pick up passengers for hall calls on floors i and j given the current set of car calls for car c and can be obtained as w c ij =t3→5 + tdoor + t5→7 + tdoor + t7→f + tdoor + tf→2 − w c i − w c j where f represents the unknown destination floor of the passenger on floor 7. In the computation of w c ij we have chosen to serve the hall call at floor 7 before serving the hall call at floor 2. This choice is dictated by typical elevator movement rules. Once a car is empty,

- The car maintains its upward (downward) direction of

motion if there are up (down) hall calls at floors above (below) the current floor of the elevator car.

- If not, the car moves to the highest (lowest) floor at which

downward (upward) hall call exists.

- If not, then the car moves downward (upward) until the

lowest (highest) floor with hall call in the upward (downward) direction exists.

Unlike in the computation of the unary terms, notice that we require knowledge of the destination floor f for the first hall call that is serviced. Since this information is not available we instead compute the pairwise term as an expectation over all possible destination floors for that hall call,

w c ij = ∑

f∈{1,...,6} ωf · ( t3→5 + tdoor + t5→7 + tdoor +t7→f + tdoor + tf→2

)

− w c i − w c j

where ωf is the probability of floor f being the destination. If there exists additional information on the probabilities these can be easily incorporated in the computation for the pairwise term. However, in the absence of such information we assume that destination floors are equally likely. Observe that the set of destination floors is only {1, . . . ,6} since the hall call requests downward service from floor 7. As in the computation of the unary terms, the remaining hall calls are ignored in performing this computation. We can state the following result on the pairwise term.

Lemma 1. w c ij ≥ 0.

Proof. Suppose two hall calls i, j are assigned to the same car and that hall call i is serviced first. The waiting time for hall call i is exactly w c i. If the second hall call is also on the same floor then the total waiting time is w c i + w c j. If not the waiting time for hall call j is greater than w c j since the car makes an intermediate stop and there is also time associated with door operation to pick up the passenger for hall call i. Hence, the pairwise term is always nonnegative.

Clearly, g(x) is exact when no more than 2 hall calls are assigned to each elevator car. For higher number of assignments to a car this is only a proxy for the actual waiting times of the passengers. However, our choice of this quadratic form for g(x) is motivated by:

- nice properties that (we prove in the next section) that al-

low us to derive simple algorithms with provable guarantees

- reduced computational effort in computing the objective -

O(N · C + N(N − 1) · C).

Let w denote the vector storing all the weights {w 1 1, . . . , w C 1, w 1 2, . . . , w C N, w 1 12, . . . , w C N−1N}. We write the group elevator scheduling problem to minimize the waiting time as the following quadratic Boolean

236

(a) w c i (b) w c j (c) w c ij

Figure 2: Computation of unary and pairwise terms.

optimization problem: min x g(x)

s.t ∑C

c=1 x c i = 1, ∀i ∈ {1, ..., N},

x ∈ {0,1} N·C .

(7)

### Submodular Maximization & Matroid

In the section we show that the quadratic Boolean optimization in Equation (7) can be posed as a submodular maximization problem over a matroid. To begin with, we pose the problem in Equation (7) as a maximization using negations in the objective function: max x − g(x)

s.t ∑C

c=1 x c i = 1, ∀i ∈ {1, ..., N},

x ∈ {0,1} N·C .

(8)

We introduce some related notation on set functions that will allow us to formulate the problem over sets and matroid constraints. Let us consider a finite set E comprising the assignments: E = {1 → 1, . . . , N → 1, . . . ,1 → C, . . . , N → C} where i → c denotes that hall call i is assigned to car c. The objective function g(x) can be equivalently defined over the subsets of E as follows. Let h: 2 E → R be a set function defined for for any set A ⊂ E as: h(A) = −g(x), (9)

where x c i =

{ 1 i → c ∈ A, 0 otherwise ,∀ { c ∈ {1, . . . , C}, i ∈ {1, . . . , N} .

(10) . Lemma 2. The function h(A) is submodular.

Proof. Consider two sets A and B where B ⊆ A and A, B ⊆ E. Let i → c ∈ E\A. We can observe that:

h(A ∪ {i → c}) − h(A) = −w c i − ∑

(j,c):j→c∈A w c ij

h(B ∪ {i → c}) − h(B) = −w c i − ∑

(j,c):j→c∈B w c ij

Since unary and pairwise terms are non-negative (refer Lemma 1) and B ⊆ A,

h(A ∪ {i → c}) − h(A) ≤ h(B ∪ {i → c}) − h(B)

which proves the claim.

Now we consider the constraint in Equation (5) modeling the assignment of a hall call to exactly one elevator car. We show that this can be formulated using partition matroid constraint. In order to do that, let us consider N disjoint subsets of the ground set E as shown below:

E1 = {1 → 1, . . . ,1 → C} . . . EN = {N → 1, . . . , N → C}.

Let M = (E,I) denote a partition matroid such that each independent set shares no more than one element with each of the disjoint subsets as shown below:

|I ∩ Ei| ≤ 1, I ∈ I,∀i ∈ {1, . . . , N}. (11)

Let us consider the following submodular function maximization under a partition matroid constraint:

max A⊆E h(A)

s.t. A ∈ I, M = {E,I}. (SFM-1)

Note that the above optimization is different from the maximization problem given in Equation 8 because the constraints are different. The partition matroid only enforces that each hall call is assigned to no more than one elevator car (i.e., |A∩Ei| ≤ 1). However, it does not enforce that each hall call is assigned to at least one elevator car (i.e., |A ∩ Ei| ≥ 1 is not enforced). In order to do that, we add a penalty term such that an assignment that violates equation (5) (i.e. |A ∩ Ei| < 1) has a lower objective than any feasible assignment. This will ensure that each hall call is assigned to at least one elevator car. We consider the following additional term h1(A) in the objective function:

h1(A) = − ∑N

i=1 pi · (C − |A ∩ Ei|)

where, pi = max c∈{1,...,C}

⎛

⎝wc i + ∑N

j=1,j=i w c ij

⎞

⎠. (12)

The term h1(A) reduces the objective function by C ∑ N i=1 pi if there is no assignment, i.e., A = ∅. Since pi ≥ 0, we increase the objective function for every assignment of hall call to a car (i → c) included in the set A. Further, the function h1(A) satisfies the following property for any i → c /∈ A,

h1(A ∪ {i → c}) − h1(A) = pi. (13)

The following lemma shows that the combined objective function is submodular. Lemma 3. The function h(A) + h1(A) is submodular.

237

Proof. Consider two sets A, B ⊂ E with B ⊂ A. Let i → c ∈ E \ A. Then, by Equation (13) we have that

h1(A∪{i → c})−h1(A) = h1(B∪{i → c})−h1(B) = pi.

In other words, h1(A) satisfies the condition for submodularity (Equation (1)) in Definition 2 as an equality. The sum of two submodular functions is submodular and thus h(A) + h1(A) is submodular.

We consider the following submodular function maximization problem that is equivalent to the quadratic Boolean optimization problem in Equation 8.

max A⊆E h(A) + h1(A)

s.t. A ∈ I, M = {E,I}. (SFM-2)

In this work, we use a greedy algorithm to solve the maximization of the submodular function under the matroid constraint. The use of greedy algorithm is motivated by the following theorem:

Theorem 1. (Nemhauser, Wolsey, and Fisher 1978) For maximizing monotonically non-decreasing submodular functions under a matroid constraint, the optimality of the greedy algorithm is characterized by the following equation:

f(Agreedy) ≥ 1 2 f(AOP T), (14)

where f(∅) = 0.

In the submodular optimization problem given in Equation (SFM-2), the objective function is not equal to zero when A = ∅. The optimality bound given in Theorem 1 applies for submodular function maximization where the function is equal to zero when the solution is an empty set. From Equation (12), h(∅) + h1(∅) = −C ∑ N i=1 pi. By adding a constant term (C ∑ N i=1 pi) we can ensure that the requirement of Theorem 1 can be satisfied. Further, the addition of a constant to a submodular function (h(A) + h1(A)), also ensures submodularity of the resulting function h(A) + h1(A)+C ∑ N i=1 pi (refer Definition 2). We consider the following optimization problem which is equivalent to SFM-2:

max A⊆E h(A) + h1(A) + C ∑N

i=1 pi

s.t. A ∈ I, M = {E,I}.

(SFM-3)

In order to apply Theorem 1 to the above optimization problem, we also have to show that the objective function is monotonically non-decreasing.

Lemma 4. The function h(B) + h1(B) + C ∑ N i=1 pi is monotonically non-decreasing.

Proof. The constant term C ∑ N i=1 pi does not affect the monotonicity of a function. Thus we need to only show that h(B) +h1(B) is monotonically non-decreasing for any

B ⊂ E. Suppose that i → c /∈ B is added to the set B. From Equations (11) and (13),

h(B ∪ {i → c}) + h1(B ∪ {i → c}) − h(B) − h1(B)

= − w c i − ∑

(j,c):j→c∈B w c ij + pi

Since the unary and pairwise terms are non-negative (refer Lemma 1), it can be readily seen that:

pi = max c∈{1,...,C}

⎛

⎝wc i + ∑N

j=1,j=i w c ij

⎞

⎠

≥w c i + ∑

(j,c):j→c∈B w c ij

=⇒ − w c i − ∑

(j,c):j→c∈B w c ij + pi ≥ 0.

Hence

h(B∪{i → c})+h1(B∪{i → c}) ≥ h(B)+h1(B). (15)

Further any set A with B ⊆ A ⊆ E can be obtained by incrementally adding to set B the elements in A \ B. Thus, iterative application of Equation (15) yields

h(B) + h1(B) ≤ h(A) + h1(A)

proving the claim.

For the sake of completeness, we list the steps of the greedy algorithm used in maximization of submodular function under a matroid constraint (Nemhauser, Wolsey, and Fisher 1978). Let the objective function in Equation (SFM-3) be denoted by f(A) = h(A) + h1(A) + C ∑ N i=1 pi.

Greedy Algorithm:

1. Initialize S = ∅.

2. Let s = arg maxs′∈E f(S ∪ {s

′ }) − f(S) such that S ∪ {s ′ } ∈ I.

3. If s = ∅ then S = S ∪ {s} and go to step 2.

4. S is the required solution.

Note that the objective function used in Equation (SFM-3) is not just the average waiting time. We also add a penalty h1(A) and a constant term C ∑ N i=1 pi. Thus the actual bound on the optimality using greedy algorithm is

h(Agreedy) + ∑N

i=1 pi ≥ 1 2

(

h(AOP T) + ∑N

i=1 pi

)

(16)

Note the penalty term evaluates to h1(A) = −(C − 1) ∑ N i=1 pi for valid assignments where every hall call is assigned to one elevator car. Taking into account the constant term C ∑ n i=1 pi yields the offset in Equation (16). We can also consider higher order terms to impose penalty on non-balanced assignment of passengers to elevator cars,

238

i.e., assigning most of the passengers to single elevator cars. For example, we can impose a penalty whenever three passengers are assigned to a single elevator car. This penalty can be imposed using a third degree term, i.e., x c ix c jx c l. By adding a higher order term of order k with negative coefficients to the function h(A) the resulting function is known to be submodular (Boros and Hammer 2002; Kolmogorov and Zabih 2004).

### Experiments

We implemented our submodular maximization based greedy algorithm within the elevator simulator Elevate 8 1 . This is a commercial-grade simulator that allows the selection of the number of floors, the number of elevator cars, the speed/acceleration of cars, height of the floors, etc. It allows the user to choose different traffic patterns such as up-peak, down-peak, and inter-floor. In particular, the simulator provides several industry-standard methods such as group collective control, estimated time of arrival (ETA), destination control, etc. In addition to the details described earlier, we outline a few other enhancements to our algorithm:

- We considered only non-destination control scenarios.

Since we do not know the destination floors, we consider all possible destinations and use their average to compute the pairwise term.

- For the elevator cars that are close to capacity, we use

a penalty term to avoid assigning additional passengers. This is achieved by using a high unary cost for assigning additional passengers to these elevator cars. This ensures that these calls are assigned by the greedy algorithm in the later stage. After the greedy assignment, we remove these assignments from the respective elevators.

- Door status determines the amount of time that elapses

before the elevator can move away from a floor. This is important for correct assignment in low traffic conditions. The simulator provides information on the door status and we appropriately include the additional time due to door operation.

- We give a bonus to hall calls assigned to a car with exist-

ing car calls for the hall call floor. The bonus is provided in the form of reduction of the unary term associated with the particular assignment. The reduction is specified as, w c i = w c i − min(0.2 · w c i,10). (17)

- We penalize assignments of too many hall calls

to the same elevator car. This is achieved using higher order terms. For example, by adding the term w c i1i2...ik x c 1x c

2. ..x

c k in the objective function we increase the waiting time by w c i1i2...ik if k passengers board the same elevator car c. It is important to note that the above changes to the cost function still preserve submodularity. We used the following experimental setup to evaluate the different scheduling algorithms. We studied: 1 https://www.peters-research.com/index.php/8-elevate/58elevate-8

Figure 3: We show the percentage decrease in the average waiting time using pairwise terms.

- three different buildings with 8, 10, and 12 floors

- for each building we consider a 1-hour period of inter-

floor traffic scenario with 5 different arrival rates specified as percentage of passengers in 5 minutes - 10%, 15%, 20%, 25% and 30%

- for each building we considered 2, 3, 4, 5, and 6 elevator

cars. For each specific building, arrival rate of passengers and fixed number of elevator cars, we measure the average waiting time achieved by the scheduling algorithm as the average over 10 different instances of the traffic scenario. We compare our methods with group collective control and estimated time of arrival (ETA) methods. The said methods are known to work well under different traffic conditions and elevator settings. The implementation in Elevate 8 employs several heuristics for improved performance: accounting for future demands, priority for coincident calls, not stopping an elevator car when it is full, intelligent decisions about keeping the door open before getting the hall call, detecting up-peak or down-peak scenarios automatically, etc. However, such heuristics are not included in an explicit objective function and it is hard to determine the impact of some of these improvements. In all our experiments, we consistently outperform these methods in a wide variety of elevator settings. We begin by describing an ablation study on our algorithm. Figure 3 plots the percentage savings in average waiting time when using both unary and pairwise terms in the objective function as opposed to using only the unary term in the objective. For the latter case we simply set w c ij = 0. The plot provides the savings at different number of cars and arrival rates of traffic. In this study, we did not include the bonus specified in Equation (17). Figure 3 clearly shows that pairwise term is critical to obtaining higher savings in average waiting time across all buildings. The average reduction over all scenarios is about 10.9%. Figure 4 considers the effect of including the bonus in Equation (17). The plot shows the reduction in average waiting times for the objective using unary and pairwise terms with the bonus from Equation (17) over the case where the

239

Figure 4: We show the percentage decrease in the average waiting time using coincident call bonus.

Figure 5: We show the percentage decrease in the average waiting time of our submodular approach with respect to the group collective control.

bonus is not included. The average reduction over all scenarios is about 1.6%. We now compare our scheduling algorithms against the ones in Elevate. Figure 5 plots the reduction in average waiting time over group collective control for different arrival rates and elevators for three different buildings. For the case of 8-floors we obtain an average reduction of 8.6 %, 5.3 % for 10-floors and 3.9 % for 12-floors. Figure 6 plots the reduction in average waiting time over ETA for different arrival rates and elevators for three different buildings. For the case of 8-floors we obtain an average reduction of 4.4 %, 3.9 % for 10-floors and 4.2 % for 12floors. To illustrate the utility of higher-order terms, we use a small penalty for discouraging the assignment of 4 or 5 passengers to the same car and obtain further reduction in waiting time. For the case of 8-floors we obtain an average reduction of 4.6 % over ETA as shown in Figure 7.

### Discussion

We show a novel method for solving the group elevator scheduling problem by formulating it as the maximization of submodular functions under a matroid constraint. Our

Figure 6: We show the percentage decrease in the average waiting time of our submodular approach with respect to ETA.

Figure 7: We show the percentage decrease in the average waiting time using higher order submodular function with respect to ETA.

method consistently outperforms other industry-standard methods in a wide variety of elevator settings. In the future, we plan to investigate alternative methods that could directly maximize non-monotonous submodular functions (Feige, Mirrokni, and Vondrak 2007). This will allow us to derive improved guarantees on the optimality of the solution. The use of explicit objective function to model several design criteria also opens up the possibility of other integer programming methods for finding globally optimal solutions.

### References

Bao, G.; Cassandras, C. G.; Djaferis, T. E.; Gandhi, A. D.; and Looze, D. P. 1994. Elevator dispatchers for down-peak traffic. Technical report, University of Massachusetts, Department of Electrical and Computer Engineering, Amherst, Massachusetts. Barney, G., and dos Santos, S. 1985. Elevator traffic analysis, design and control. England: IEE, Peter Peregrinus Ltd.

240

Bittar, J. 1982. Relative system response elevator call assignments. US Patent. 4,363,381. Boros, E., and Hammer, P. L. 2002. Pseudo-boolean optimization. Discrete Appl. Math. 123(1-3):155–225. Cho, Y.; Gagov, Z.; and Kwon, W. 1999. Elevator group control with accurate estimation of hall call waiting times. In In Proceedings of the 1999 International Conference on Robotics and Automation, 447–452. Crites, R. H., and Barto, A. G. 1996. Improving elevator performance using reinforcement learning. In Advances in Neural Information Processing Systems, 1017–1023. Dai, D.; Zhang, J.; Xie, W.; Yin, Z.; and Zhang, Y. 2010. Elevator groupcontrol policy with destination registration based on hybrid genetic algorithms. In International Conference on Computer Application and System Modeling. Feige, U.; Mirrokni, V. S.; and Vondrak, J. 2007. Maximizing non-monotone submodular functions. In Foundations of Computer Science (FOCS). Guestrin, C.; Krause, A.; and Singh, A. P. 2008. Nearoptimal sensor placements in gaussian processes: Theory, efficient algorithms and empirical studies. Journal of Machine Learning Research 235–284. Kempe, D.; Kleinberg, J.; and Tardos, E. 2003. Maximizing the spread of influence through a social network. In KDD. Koehler, J., and Ottiger, D. 2002. An ai-based approach to destination control in elevators. AI Magazine 23(3):59–79. Koehler, J., and Schuster, K. 2000. Elevator control as a planning problem. In AI Planning and Scheduling (AIPS). Kolmogorov, V., and Zabih, R. 2004. What energy functions can be minimized via graph cuts? PAMI 26(2). Leskovec, J.; Krause, A.; Guestrin, C.; Faloutsos, C.; Van- Briesen, J.; and Glance, N. 2007. Cost-effective outbreak detection in networks. In The ACM SIGKDD Conference on Knowledge Discovery and Data Mining, 420–429. Lin, H., and Bilmes, J. 2011. Word alignment via submodular maximization over matroids. In The 49th Annual Meeting of the Association for Computational Linguistics: Human Language Technologies - Short Papers, 170–175. Liu, M. Y.; Tuzel, O.; Ramalingam, S.; and Chellappa, R.

2013. Entropy rate clustering: Cluster analysis via maximiz-

ing a submodular function subject to a matroid constraint. IEEE Transaction on Pattern Analysis and Machine Intelligence (TPAMI). Markon, S.; Kita, H.; and Nishikawa, Y. 1994. Adaptive optimal elevator group control by use of neural networks. Trans. Inst. Syst. Contr. Inform. Eng. 7:487–497. Nemhauser, G. L.; Wolsey, L. A.; and Fisher, M. L. 1978. An analysis of the approximations for maximizing submodular set functions. Mathematical Programming 265–294. Nikovski, D., and Brand, M. 2003. Decision-theoretic group elevator scheduling. In International Conference on Automated Planning and Scheduling (ICAPS). Oxley, J. 1992. Matroid Theory. Oxford University Press.

Pepyne, D., and Cassandras, C. 1997. Optimal dispatching control for elevator systems during uppeak traffic. IEEE transactions on control systems technology 5(6):629–643. Peters, R. 1993. Ideal lift kinematics: Formulae for the equations of motion of a lift. Technical report, Internal Brunel University/Arup Research and Development paper. Powell, B. A., and Williams, J. N. 1992. Elevator dispatching based on remaining response time. US Patent 5,146,053. Prasad, A.; Jegelka, S.; and Batra, D. 2014. Submodular meets structured: Finding diverse subsets in exponentiallylarge structured item sets. In Neural Information Processing Systems (NIPS). Ruokokoski, M.; Ehtamo, H.; and Pardalos, P. M. 2015. Elevator dispatching problem: a mixed integer linear programming formulation and polyhedral results. Journal of Combinatorial Optimization 29(4). Schofield, A.; Stonham, T.; and Mehta, P. 1995. A machine vision system for counting people. In In New Methods and Technologies in Planning and Construction of Intelligent Buildings, ed. A. Lustig, 5059. Haifa, Israel: IB/IC Intelligent Building Congress. Seckinger, B., and Koehler, J. 1999. Online synthesis of elevator controls as a planning problem. In Thirteenth Workshop on Planning and Configuration, Technical Report, Department of Computer Science, University of Wuerzburg. Siikonen, M. 1997. Elevator group control with artificial intelligence. Technical Report A67, Helsinki University of Technology, Systems Analysis Laboratory, Helsinki, Finland. Strakosch, G. R. 1998. Vertical transportation: elevators and escalators. New York, NY: John Wiley & Sons, Inc. Ujihara, H., and Amano, M. 1994. The latest elevator groupcontrol system. Mitsubishi Electric Advance 67:10–12. Ujihara, H., and Tsuji, S. 1988. The revolutionary ai-2000 elevator group-control system and the new intelligent option series. Mitsubishi Electric Advance 45:58. Xu, J., and Feng, T. 2016. Single elevator scheduling problem with complete information: An exact model using mixed integer linear programming. In American control conference (ACC).

241