                                            Socially Aware Motion Planning with Deep Reinforcement Learning
                                                                       Yu Fan Chen, Michael Everett, Miao Liu† , and Jonathan P. How


                                           Abstract— For robotic vehicles to navigate safely and effi-
                                        ciently in pedestrian-rich environments, it is important to model
                                        subtle human behaviors and navigation rules (e.g., passing
                                        on the right). However, while instinctive to humans, socially
                                        compliant navigation is still difficult to quantify due to the
                                        stochasticity in people’s behaviors. Existing works are mostly
arXiv:1703.08862v2 [cs.RO] 4 May 2018




                                        focused on using feature-matching techniques to describe and
                                        imitate human paths, but often do not generalize well since the
                                        feature values can vary from person to person, and even run
                                        to run. This work notes that while it is challenging to directly
                                        specify the details of what to do (precise mechanisms of human
                                        navigation), it is straightforward to specify what not to do (vio-
                                        lations of social norms). Specifically, using deep reinforcement
                                        learning, this work develops a time-efficient navigation policy              Fig. 1: A robotic vehicle navigating autonomously in a pedestrian-
                                        that respects common social norms. The proposed method                       rich environment. Accounting for social interactions is important
                                        is shown to enable fully autonomous navigation of a robotic                  for operating such vehicles safely and smoothly.
                                        vehicle moving at human walking speed in an environment
                                        with many pedestrians.

                                                                 I. I NTRODUCTION                                    that is, to model/anticipate the impact of the robot’s motion
                                           Recent advances in sensing and computing technologies                     on the nearby pedestrians.
                                        have spurred greater interest in various applications of                        Existing work on cooperative, socially compliant naviga-
                                        autonomous ground vehicles. In particular, researchers have                  tion can be broadly classified into two categories, namely
                                        explored using robots to provide personal mobility services                  model-based and learning-based. Model-based approaches
                                        and luggage carrying support in complex, pedestrian-rich                     are typically extensions of multiagent collision avoidance
                                        environments (e.g., airports and shopping malls) [1]. These                  algorithms, with additional parameters introduced to account
                                        tasks often require the robots to be capable of navigating                   for social interactions [7], [10]–[13]. For instance, to distin-
                                        efficiently and safely in close proximity of people, which is                guish between human–human and human–robot interactions,
                                        challenging because pedestrians tend to follow subtle social                 the extended social forces model [11], [12] augments the
                                        norms that are difficult to quantify, and pedestrians’ intents               potential field algorithm with additional terms that specify
                                        (i.e., goals) are usually not known [2].                                     the repulsive forces (e.g., strength and range) governing each
                                           A common approach treats pedestrians as dynamic obsta-                    type of interaction. Model-based methods are designed to be
                                        cles with simple kinematics, and employs specific reactive                   computationally efficient as they often correspond to intuitive
                                        rules for avoiding collision [3]–[6]. Since these methods                    geometric relations; yet, it is unclear whether humans do
                                        do not capture human behaviors, they sometimes generate                      follow such precise geometric rules. In particular, the force
                                        unsafe/unnatural movements, particularly when the robot                      parameters often need to be tuned individually, and can vary
                                        operates near human walking speed [2]. To address this issue,                significantly for different pedestrians [12]. Also, it has been
                                        more sophisticated motion models have been proposed, which                   observed that model-based methods can lead to oscillatory
                                        would reason about the nearby pedestrians’ hidden intents                    paths [2], [14].
                                        to generate a set of predicted paths [7], [8]. Subsequently,                    In comparison, learning-based approaches aim to develop
                                        classical path planning algorithms would be employed to                      a policy that emulates human behaviors by matching fea-
                                        generate a collision-free path for the robot. Yet, separating                ture statistics, such as the minimum separation distance to
                                        the navigation problem into disjoint prediction and planning                 pedestrians. In particular, Inverse Reinforcement Learning
                                        steps can lead to the freezing robot problem, in which the                   (IRL) [15] has been applied to learn a cost function from
                                        robot fails to find any feasible action because the predicted                human demonstration (teleoperation) [16], and a probability
                                        paths could mark a large portion of the space untraversable [9].             distribution over the set of joint trajectories with nearby
                                        A key to resolving this problem is to account for cooperation,               pedestrians [2], [17]. Compared with model-based approaches,
                                                                                                                     learning-based methods have been shown to produce paths
                                           Laboratory of Information and Decision Systems, Massachusetts Institute   that more closely resemble human behaviors, but often at
                                        of Technology, 77 Massachusetts Ave., Cambridge, MA, USA                     a much higher computational cost. This is because comput-
                                        {chenyuf2, mfe, jhow}@mit.edu
                                           † IBM Thomas J. Watson Research Center, Yorktown Heights, NY 10598,       ing/matching trajectory features often requires anticipating
                                        USA miao.liu1@ibm.com                                                        the joint paths of all nearby pedestrians [2], and might depend
on some unobservable information (e.g., pedestrians’ goals).
More importantly, since human behaviors are inherently
stochastic, the feature statistics calculated on pedestrians’
paths can vary significantly from person to person, and even
run to run for the same scenario [2], [16]. This raises concerns
over whether such feature-matching methods are generalizable
to different environments [13].
   In short, existing works are mostly focused on modeling                   passing              crossing            overtaking
and replicating the detailed mechanisms of social compliance,        Fig. 2: Symmetries in multiagent collision avoidance. Left to right
which remains difficult to quantify due to the stochasticity         show two equally time-efficient ways for the red agent to pass,
in people’s behaviors. In comparison, humans can intuitively         cross and overtake the blue agent. The top row is often called the
evaluate whether a behavior is acceptable. In particular, human      left-handed rules, and bottom row the right-handed rules.
navigation (or teleoperation) is time-efficient and generally
respects a set of simple social norms (e.g., “passing on
the right”) [2], [16], [18]. Building on a recent paper [14],        in (1) is with respect to the other agent’s unobservable states
we characterize these properties in a reinforcement learning         (intents) and policy.
framework, and show that human-like navigation conventions              This problem can be formulated in a reinforcement learning
emerge from solving a cooperative collision avoidance                (RL) framework by considering an agent’s joint configuration
problem.                                                             with its neighbor, sjn = [s, s̃o ]. In particular, a reward
   The main contributions of this work are (i) introducing           function, Rcol (sjn , u), can be specified to reward the agent
socially aware collision avoidance with deep reinforcement           for reaching its goal and penalize the agent for colliding with
learning (SA-CADRL) for explaining/inducing socially aware           others. The unknown state-transition model, P (sjn        jn
                                                                                                                        t+1 , st | ut ),
behaviors in a RL framework, (ii) generalizing to multiagent         takes into account the uncertainty in the other agent’s motion
(n > 2) scenarios through developing a symmetrical neural            due to its hidden intents (s̃h ). Solving the RL problem
network structure, and (iii) demonstrating on robotic hard-          amounts to finding the optimal value function that encodes
ware autonomous navigation at human walking speed in a               an estimate of the expected time to goal,
pedestrian-rich environment.                                                          " T
                                                                                       X
                                                                                                                                #
                                                                         ∗ jn                 t·vpref        jn   ∗ jn       jn
                                                                       V (s0 ) = E          γ         Rcol (st , π (st )) | s0 , (5)
                         II. BACKGROUND                                                 t=0

A. Collision Avoidance with Deep Reinforcement Learning              where γ ∈ [0, 1) is a discount factor. The optimal policy can
                                                                     be retrieved from the value function, that is
   A multiagent collision avoidance problem can be for-
mulated as a sequential decision making problem in a                   π ∗ (sjn
                                                                             t+1 ) = argmax Rcol (st , u)+
reinforcement learning framework [14]. Let st , ut denote an                             u
                                                                                           Z
agent’s state and action at time t, and let s˜t denote the state                γ ∆t·vpref
                                                                                             P (sjn     jn     ∗ jn      jn
                                                                                                  t , st+1 |u)V (st+1 )dst+1 . (6)
of a nearby agent. To capture the uncertainty in nearby agents’                            sjn
                                                                                            t+1

intents, the state vector is partitioned into observable and            A major challenge in finding the optimal value function
unobservable parts, that is st = [sot , sht ]. Let the observable    is that the joint state sjn is a continuous, high-dimensional
states be the agent’s position, velocity, and radius (size),         vector, making it impractical to discretize and enumerate the
so = [px , py , vx , vy , r] ∈ R5 ; let the unobservable states      state space. Recent advances in reinforcement learning address
be the agent’s intended goal position, preferred speed, and          this issue by using deep neural networks to represent value
orientation, sh = [pgx , pgy , vpref , ψ] ∈ R4 ; and let the         functions in high-dimensional spaces, and have demonstrated
action be the agent’s velocity, ut = vt . It will be explained in    human-level performance on various complex tasks [19]–
Section IV that the observable states can be readily obtained        [21]. While several recent works have applied deep RL to
from sensor measurements. The objective is to develop a              motion planning [22], [23], they are mainly focused on single
policy, π : (st , s˜t o ) 7→ ut , that minimizes the expected time   agent navigation in unknown static environments, and with
to goal E[tg ] while avoiding collision with nearby agents,          an emphasis on computing control inputs directly from raw
         argmin E [tg |s0 , s̃o0 , π]                          (1)   sensor data (e.g., camera images). In contrast, this work
          π(s, s̃o )                                                 extends the collision avoidance with deep reinforcement
               s.t. ||pt − p̃t ||2 ≥ r + r̃        ∀t          (2)   learning framework (CADRL) [14] to characterize and induce
                                                                     socially aware behaviors in multiagent systems.
                       ptg = pg                                (3)
                       pt = pt−1 + ∆t · π(st−1 , s̃ot−1 )            B. Characterization of Social Norms
                       p̃t = p̃t−1 + ∆t · π(s̃t−1 , sot−1 ),   (4)     It has been widely observed that humans tend to follow
                                                                     simple navigation norms to avoid colliding with each other,
where (2) is the collision avoidance constraint, (3) is the goal     such as passing on the right and overtaking on the left [18].
constraint, (4) is the agents’ kinematics, and the expectation       Albeit intuitive, it remains difficult to quantify the precise
                                                                        each other, showing signs of conforming to mutually agreed
                                                                        rules. More importantly, this preference in passing direction is
                                                                        robust to small deviations in the initial condition, as shown in
                                                                        Fig. 3b. As the offset increases, the CADRL agents eventually
                                                                        change passing direction in favor of shorter, smoother paths
                                                                        (Fig. 3c). Recall no communication took place and each
         (a) nominal case               (b) with 0.2m offset
                                                                        agent’s intent (e.g., goal) is not known to the other.
                                                                           However, the cooperative behaviors emerging from a
                                                                        CADRL solution are not consistent with human interpretation.
                                                                        For instance, two CADRL agents with different sizes and
                                                                        preferred speeds show a preference to pass on the left of each
                                                                        other (Fig. 3d). This is because an agent’s state s is defined
                                                                        to be the concatenation of its position, velocity, size and goal,
       (c) with 0.4m offset       (d) with diff. radii and speeds
                                                                        so it is unlikely that an emerging tie breaking navigation
Fig. 3: Indications of a navigation convention from the CADRL           convention would solely depend on the relative position (as
policy. Circles show each agent’s position at the labeled time, and
                                                                        human social norms). Moreover, the cooperative behaviors of
stars mark the goals. (a) CADRL shows a preference to the right
as two agents pass each other in a symmetrical test case (swapping      CADRL cannot be controlled – they are largely dependent
position). (b) This passing direction is robust to a small offset in    on the initialization of the value network and set of randomly
the initial condition. (c) The passing direction changes at a larger    generated training test cases. The next section will address
offset (balancing with time to reach the goal). (d) The convention is   this issue and present a method to induce behaviors that
not consistent with human social norms, as two agents of different
                                                                        respect human social norms.
sizes and velocities exhibit a preference to the left.
                                                                                                   III. A PPROACH
                                                                           The following presents the socially aware multiagent
mechanisms of social norms, such as when to turn and                    collision avoidance with deep reinforcement learning algo-
how much to turn when passing another pedestrian; and                   rithm (SA-CADRL). We first describe a strategy for shaping
the problem exacerbates as the number of nearby pedestrians             normative behaviors for a two-agent system in the RL
increases. This is largely due to the stochasticity in people’s         framework, and then generalize the method to multiagent
motion (e.g., speed, smoothness), which can vary significantly          scenarios.
among different individuals [2].
                                                                        A. Inducing Social Norms
   Rather than trying to quantify human behaviors directly, this
work notes that the complex normative motion patterns can                  Recall the RL training process seeks to find the optimal
be a consequence of simple local interactions. For instance,            value function (5), which maps from an agent’s joint state with
an intuitive pairwise collision avoidance rule [10] can cause           its neighbor, sjn = [s, s̃o ], to a scalar value that encodes the
simulated agents moving in the same direction to form lanes             expected time to goal. To reduce redundancy (up to a rotation
in long corridors. Thus, we conjecture that rather than a set           and translation), this work uses a local coordinate frame with
of precisely defined procedural rules, social norms are the             the x-axis pointing towards an agent’s goal, as shown in
emergent behaviors from a time-efficient, reciprocal collision          Fig. 4. Specifically, each agent’s state is parametrized as
avoidance mechanism. Reciprocity implicitly encodes a model                           s = [dg , vpref , vx , vy , ψ, r]                     (7)
of the other agents’ behavior, which is the key for enabling
                                                                                    s̃o = [p̃x , p̃y , ṽx , ṽy , r̃, d˜a , φ̃, b̃on ] ,   (8)
cooperation without explicit communication. Also, note that
reciprocity does not require a unique set of navigation rules,          where dg = ||pg − p||2 is the agent’s distance to goal, d˜a =
since both the left-handed and the right-handed rules can               ||p−p̃||2 is the distance to the other agent, φ̃ = tan−1 (ṽy /ṽx )
resolve path conflicts as shown in Fig. 2. Similarly, human             is the other agent’s heading direction, and b̃on is a binary flag
navigation conventions are not unique, as the strength (e.g.,           indicating whether the other agent is real or virtual (details
separation distance) and passing direction vary in different            will be provided in Section III-B).
countries [24].                                                            This work notes that social norms are one of the many
   Existing works have reported that human navigation (or               ways to resolve a symmetrical collision avoidance scenario,
teleoperation of a robot) tends to be cooperative and time-             as illustrated in Fig. 2. To induce a particular norm, a
efficient [2], [16]. This work notes that these two properties          small bias can be introduced in the RL training process
are encoded in the CADRL formulation through using the                  in favor of one set of behaviors over others. For instance, to
min-time reward function and the reciprocity assumption                 encourage passing on the right, states (configurations) with
(π̃ = π). Furthermore, it was interesting to observe that while         another agent approaching from the undesirable side can be
no behavioral rules (e.g., function forms) were imposed in              penalized (green region in Figure 4). The advantage of this
the problem formulation, CADRL policy exhibits certain                  approach is that violations of a particular social norm are
navigation conventions, as illustrated in Fig. 3. In particular,        usually easy to specify; and this specification need not be
Fig. 3a illustrates two CADRL agents passing on the right of            precise. This is because the addition of a penalty breaks
                                                                                              1250 episodes. Larger penalty sets, however, could lead to
                                                                                              instability or divergence. Also, as long as training converges,
                                                                                              the penalty sets’ size does not have a major effect on the
                                                                                              learned policy. This is expected because the desired behaviors
                                                                                              are not in the penalty set. Similarly, (9)-(12) can be modified
                                                                                              to induce left-handed rules. We trained two SA-CADRL
                                                                                              policies to learn left-handed and right-handed norms starting
Fig. 4: Norm inducing reward function (depiction of (10)-(12)). The
red agent is penalized if there is another agent in the blue, green                           from the same initialization, the results of which are shown
or gray shaded regions, corresponding to overtaking, passing and                              in Fig. 6. The learned policies exhibited similar qualitative
crossing, respectively. This induces the right-handed rules as shown                          behaviors as shown in Fig. 2. Also note that training is
in Fig. 2.                                                                                    performed on randomly generated test cases, and not on the
                                                                                              validation test cases.
                                                      max
                                              max
                                                                 fc        fc                 B. Training a Multiagent Value Network
                                                      fc    fc
                                     75      75      75
                             75
                             6       75      75
                        6                                                                        The CADRL work [14] trained a two-agent network with
                                                                                              three fully connected hidden layers, and used a minimax
                                                                                   1
                                                                                              scheme for scaling up to multiagent (n > 2) scenarios. Since
                                                                      1
                                                           25             25                  training was solely performed on a two-agent system, it was
                                                    75          75
                                                                                              difficult to encode/induce higher order behaviors, such as
                                             50       50
                        7    7                                                                accounting for the relations between nearby agents. This
                             50      50      50
                                                                                              work addresses this problem by developing a method that
    (a) weight matrix             (b) symmetric multiagent net                                allows for training on multiagent scenarios directly.
                                                                                                 To capture the multiagent system’s symmetrical structure,
Fig. 5: Network structure for multiagent scenarios. (a) illustrates the                       a neural network with weight-sharing and max-pooling layers
weight matrix used in the first layer, where block partitions with the
same color are constrained to be the same. (b) shows the overall                              is employed, as shown in Fig. 5. For a four-agent network
network structure, with two symmetric layers, one max-pooling                                 shown in Fig. 5b, the three nearby agents’ observed states can
layer, and two fully connected layers. The colored connections in                             be swapped (blue input blocks) without affecting the output
the first layer correspond to (a), where red are the weights associated                       value. This condition is enforced through weight-sharing, as
with the agent itself, and blue are that of the nearby agents.                                shown in Fig. 5a. Two of such symmetrical layers are used,
                                                                                              followed by a max-pooling layer for aggregating features and
                                                                                              two fully-connected layers for computing a scalar value. This
the symmetry in the collision avoidance problem, thereby                                      work uses the rectified linear unit (ReLU) as the activation
favoring behaviors respecting the desired social norm. This                                   function in the hidden layers.
work uses the following specification of a reward function                                       The input to the n-agent network is a generalization
Rnorm for inducing the right-handed rules (Fig. 4),                                           of (7)-(8), that is, sjn = [s, s̃o,1 , . . . s̃o,n−1 ], where the
Rnorm (sjn , u) = qn I(sjn ∈ Snorm )                                                    (9)   superscripts enumerate the nearby agents. The norm-inducing
                                                                                              reward function is defined similarly as (9), where a penalty is
   s.t. Snorm = Spass ∪ Sovtk ∪ Scross
                                                                                              given if an agent’s joint configuration with the closest nearby
           Spass = { sjn | dg > 3,                1 < p˜x < 4,                                agent belongs to the penalty set Snorm . The overall reward
                     − 2 < p˜y < 0,           |φ̃ − ψ| > 3π/4 } (10)                          function is the sum of the original CADRL reward and the
           Sovtk = { s      jn
                                 | dg > 3,        0 < p˜x < 3,                 |v| > |ṽ|     norm-inducing reward, that is, R(·) = Rcol (·) + Rnorm (·).
                                                                                                 The procedure for training a multiagent SA-CADRL policy
                     0 < p˜y < 1,        |φ̃ − ψ| < π/4 }    (11)                             is outlined in Algorithm 1, which follows similarly as
          Scross = { s      jn                ˜
                                 | dg > 3, da < 2, φ̃rot > 0,                                 in [14], [19]. A value network is first initialized by training
                     − 3π/4 < φ̃ − ψ < −π/4 } ,                                        (12)   on an n-agent trajectory dataset through neural network
                                                                                              regression (line 1). Using this value network (6) and following
where qn is a scalar penalty, I(·) is the indicator function,                                 an -greedy policy, a set of trajectories can be generated on
φ̃rot = tan−1 ((ṽx − vx )/(ṽy − vy )) is the relative rotation                              random test cases (line 5-7). The trajectories are then turned
angle between the two agents, and the angle difference φ̃ − ψ                                 into state-value pairs and assimilated into the experience sets
is wrapped between [−π, π]. An illustration of these three                                    E, Eb (line 10-11). A subset of state-value pairs is sampled
penalty sets is provided in Fig. 4.                                                           from the experience sets, and subsequently used to update the
   The parameters defining the penalty set Snorm affect                                       value network through back-propagation (line 12-13). The
the rate of convergence. With (10)-(12), the SA-CADRL                                         process repeats for a pre-specified number of episodes (line 3-
policy converged within 700 episodes (exhibiting the desired                                  4).
behaviors such as passing on the right on all validation                                         Compared with CADRL [14], two important modifications
test cases). With a 30% smaller penalty set (i.e., shrinking                                  are introduced in the training process. First, two experience
the shaded regions in Fig. 4), convergence occurred after                                     sets, E, Eb , are used to distinguish between trajectories
                                                           (a) left-handed rule




                                                          (b) right-handed rule
Fig. 6: SA-CADRL policies exhibiting socially aware behaviors. Circles show each agent’s position at the labeled time, and stars mark the
goals. (a) and (b) show the trajectories generated by SA-CADRL policies trained to learn left-handed and right-handed rules, respectively.
These behaviors are time-efficient and agree with the qualitative characterization of social norms shown in Fig. 2. Recall training is
performed using randomly generated test cases.



 Algorithm 1: Deep V-learning for SA-CADRL                             paths’ topology (left-handedness vs right-handedness). Since
 1 initialize and duplicate a value net with n agents                  a trajectory can be a few hundred steps long according to (6),
    V (·; θ, n), V 0 ← V                                               it could take a long time for an -greedy policy to explore
 2 initialize experience sets E ← ∅, Eb ← ∅
                                                                       the state space and find an alternative topology. In particular,
 3 for episode=1, . . . , Neps do
                                                                       empirical results show that, without this procedure, policies
 4      for m times do                                                 can still exhibit the wrong passing side after 2000 training
 5          p ∼ Uniform(2, n)                                          episodes. This procedure exploits symmetry in the problem
 6          s10 , s20 , . . . , sp0 ← randomTestcase(p)                to explore different topologies more efficiently.
 7          s10:tf , s20:tf , . . . , sp0:tf ← SA-CADRL(V )               Furthermore, an n-agent network can be used to generate
 8          with prob f , mirror every traj si0:tf in the x-axis      trajectories for scenarios with fewer agents (line 5). In
                                                                       particular, when there are p ≤ n agents, the inputs in Fig. 5b
 9          for every agent i do                                     corresponding to the non-existent agents1 can be filled by
10
                 i
                y0:T ← findValues V 0 , sjn,i
                                         0:tf                          adding virtual agents – replicating the states of the closest
                                                                
11              E, Eb ← assimilate E, Eb , (y i , sjn,i )0:tf          nearby agent and set the binary bit b̃on to zero (8). The use
                                                                       of this parametrization avoids the need for training many
12      e ← randSubset(E) ∪ randSubset(Eb )                            different networks. A left-handed and a right-handed four-
13      θ ← RMSprop(e)                                                 agent SA-CADRL policies are trained using the network
14      for every C episodes do                                        structure shown in Fig. 5. Sample trajectories generated by
15          Evaluate(V ), V 0 ← V                                      these policies are shown in Fig. 7, which demonstrate the
16   return V                                                          preferred behaviors of each respective set of social norms.

                                                                                                  IV. R ESULTS
                                                                       A. Computational Details
that reached the goals and those that ended in a collision                The size and connections in the multiagent network shown
(line 2, 11). This is because a vast majority (≥ 90%) of the           in Fig. 5 are tuned to obtain good performance (ensure
random generated test cases were fairly simple, requiring              convergence and produce time-efficient paths) while achieving
an agent to travel mostly straight towards its goal. The bad           real-time performance. In particular, on a computer with an
experience set Eb improves the rate of learning by focusing            i7-5820K CPU, a Python implementation of a four-agent
on the scenarios that fared poorly for the current policy.             SA-CADRL policy takes on average 8.7ms for each query of
Second, during the training process, trajectories generated            the value network (finding an action). Furthermore, offline
by SA-CADRL are reflected in the x-axis with probability
f (line 8). By inspection of Fig. 2, this operation flips the           1 Consider an agent with two nearby agents using a four-agent network.
                                                                                left-handedness and right-handedness. Norm preference is
                                                                                calculated by counting the proportion of trajectories that
                                                                                violate the left-handed or the right-handed version of (10)-(12)
                                                                                for more than 0.5 second. To ensure the test set is left-right
                                                                                balanced, each random test case is duplicated and reflected
                                                                                in the x-axis. Evidently, the optimal reciprocal collision
                                                                                avoidance (ORCA) [6] algorithm – a reactive, rule-based
                                                                                method that computes a velocity vector based on an agent’s
                           (a) left-handed rule
                                                                                joint geometry with its neighbors – attains nearly 50-50
                                                                                left/right-handedness on these test sets (first row of Table I).
                                                                                   The same four-agent SA-CADRL policies are used to
                                                                                generate trajectories for both the two-agent and the four-
                                                                                agent test sets. On the two-agent test set, all RL-based
                                                                                methods produced more time-efficient paths than ORCA3 .
                                                                                CADRL exhibited a slight preference to the right (40-60 split).
                                                                                The four-agent SA-CADRL (none) policy, in comparison,
                                                                                exhibited a stronger preference than ORCA and CADRL
                                                                                in each of the passing, crossing, and overtaking scenarios
                          (b) right-handed rule                                 (third row in Table I). This observation suggests that (i)
Fig. 7: SA-CADRL policies generalized to multiagent scenarios
                                                                                certain navigation conventions could emerge as a means of
using the network structure in Fig. 5. Circles show each agent’s                resolving symmetrical collision avoidance scenarios, and (ii)
position at the labeled time, and stars mark the goals. (a) and (b)             the conventions don’t always correspond to human social
show trajectories corresponding to the left-handed and right-handed             norms. For instance, SA-CADRL (none) prefers passing on
rules, respectively.                                                            the right but also overtaking on the right, which is a mix
                                                                                between right-handed and left-handed rules. In contrast, the
                                                                                SA-CADRL policies trained with Rnorm exhibited a strong
training (Algorithm 1) took approximately nine hours to                         preference (85-15 split) of the respective social norm. Recall
complete 3,000 episodes. In comparison, a two-agent network                     that this ratio is not 1 because there is a tradeoff between
took approximately two hours for 1,000 training episodes.                       time-optimality and social compliance, as illustrated in Fig. 3.
The four-agent system took much longer to train because                         This tradeoff can be controlled by tuning qn in (9). Evidently,
its state space is much larger (higher dimensional) than that                   SA-CADRL (lh/rh) achieves better social compliance at a
of the two-agent system. The training process was repeated                      cost of an approximately 20% larger t̄e , because satisfying
multiple times and all runs converged to a similar policy                       the norms often requires traveling a longer path.
– exhibiting the respective desired social norms on all test                       Similarly, the bottom rows of Table I show that in the four-
cases in an evaluation set. Furthermore, this work generated                    agent test set, all RL-based methods outperformed ORCA, and
random test cases with sizes and velocities similar to that                     SA-CADRL (lh/rh) exhibited behaviors that respect the social
of normal pedestrians [25], such that r ∈ [0.2, 0.5]m, and                      norms. CADRL produced paths that are closer to time-optimal
vpref ∈ [0.3, 1.8]m/s. Also, a desired minimum separation                       than the other algorithms, but sometimes came very close
of 0.2m is specified through the collision reward Rcol , which                  (within 0.1m) to other agents. This close proximity occurred
penalizes an agent for getting too close to its neighbors.                      because CADRL was trained on a two-agent system, so its
B. Simulation Results                                                           action choice is dominated by the single closest neighbor;
                                                                                possibly leading CADRL to select an action that avoids the
   Three copies of four-agent SA-CADRL policies were                            closest neighbor but drives towards a third agent. In contrast,
trained, one without the norm inducing reward Rnorm , one                       all SA-CADRL policies were trained on four-agent systems
with the left-handed Rnorm , and the other with the right-                      and they all maintained a larger average separation distance.
handed Rnorm . On perfectly symmetrical test cases, such
as those shown in Figs. 3 and 6, the left and right-handed                      C. Hardware Experiment
SA-CADRL policies always select the correct passing side                          The SA-CADRL policy is implemented on a robotic vehicle
according to the respective norm. To demonstrate that SA-                       for autonomous navigation in an indoor environment with
CADRL can balance between finding time-efficient paths and                      many pedestrians, as shown in Fig. 1. The differential-drive
respecting social norms, these policies are further evaluated                   vehicle is outfitted with a Lidar for localization, three Intel
on randomly generated test cases. In particular, we compute                     Realsenses for free space detection, and four webcams for
the average extra time to reach the goals2 , the minimum                        pedestrian detection. Pedestrian detection and tracking is
separation distance, and the relative preference between
                                                                                  3 ORCA specifies a reactive, geometric rule for computing a collision-free
  2 t̄ = 1
             Pn      i       i     i      i              i
      e  n     i=1 [tg − ||p0 − pg ||2 / vpref ], where tg is the ith agent’s   velocity vector, but it does not anticipate the evolution of an agent’s state
time to reach its goal, and the second term is a lower bound of tig (straight   with respect to other agents nearby. Thus, ORCA can generate shortsighted
toward goal at the preferred speed).                                            actions and oscillatory paths (see [14] for a detailed explanation).
TABLE I: SA-CADRL’s performance statistics on 200 randomly generated test cases. SA-CADRL policies were trained (i) without the norm
inducing reward Rnorm , (ii) with left-handed Rnorm , and (iii) right-handed Rnorm , which are abbreviated as none, lh, rh, respectively.
Results show that SA-CADRL policies produced time-efficient paths and exhibited behaviors that respect the corresponding social norm.
 Number of                              Extra time to goal t̄e (s)   Min separation dist. (m)   Norm preference (%) [left-handed / right-handed]
                      Method
   agents                               [Avg / 75th / 90th pctl]        [10th pctl / avg]         passing        crossing        overtaking
                   ORCA [6]                0.46 / 0.49 / 0.82             0.108 / 0.131           45 / 55         51 / 49          50 / 50
                  CADRL [14]               0.25 / 0.30 / 0.47             0.153 / 0.189           37 / 63         38 / 62          43 / 57
      2         SA-CADRL(none)             0.27 / 0.28 / 0.54             0.169 / 0.189           10 / 90         32 / 68          63 / 37
                 SA-CADRL(lh)              0.30 / 0.36 / 0.67             0.163 / 0.192            98 / 2         85 / 15          86 / 14
                 SA-CADRL(rh)              0.31 / 0.38 / 0.69             0.168 / 0.199            2 / 98         15 / 85          17 / 83
                   ORCA [6]                0.86 / 1.14 / 1.80             0.106 / 0.125           46 / 54         50 / 50          48 / 52
               CADRL(minimax) [14]         0.41 / 0.54 / 0.76             0.096 / 0.173           31 / 69         41 / 59          46 / 54
      4         SA-CADRL(none)             0.44 / 0.63 / 0.85             0.162 / 0.183           33 / 67         33 / 67          62 / 38
                 SA-CADRL(lh)              0.49 / 0.69 / 1.00             0.155 / 0.178           83 / 17         67 / 33          73 / 27
                 SA-CADRL(rh)              0.46 / 1.63 / 1.02             0.155 / 0.180           12 / 88         29 / 71          30 / 70


                                                                          pedestrians shown as the colored disks, and chooses an action
                                                                          (velocity vector) from the feasible directions to move the
                                                                          vehicle toward the subgoal. SA-CADRL’s decision is shown
                                                                          as the blue arrow in Fig. 8a, which does not necessarily line
                                                                          up with the subgoal. Note that pedestrians can be detected
                                                                          beyond the 5m static planning horizon, thus allowing socially
                                                                          aware interaction at a longer range. This whole sense-plan-
                                                                          execute cycle is fast enough to operate in real-time at 10Hz
                                                                          on a Gigabyte Brix computer onboard the vehicle.
                                                                             Using this motion planning strategy, the vehicle was able to
                                                                          navigate fully autonomously in a dynamic indoor environment.
                                                                          In particular, the vehicle is issued randomly generated goals
    (a) passing on the right          (b) overtaking on the left          ten times, with an average distance between successive
                                                                          goals of more than 50 meters. During the experiment, an
Fig. 8: Visualization of a robotic vehicle’s sensor data. The vehicle
(yellow box) uses the right-handed SA-CADRL policy to navigate            average of 10.2 persons came within 2m of the vehicle
autonomously in an indoor environment at a nominal speed of 1.2m/s.       each minute. All encountered pedestrians are part of the
(a) shows the vehicle passing a pedestrian on the right, where the        regular daily traffic, and not testers/personnel associated with
person in the front camera image is detected and shown as the             this work. For example, there were undergraduate students
blue cylinder in the rviz view. (b) shows the vehicle overtaking a        going between lectures and tourists visiting the campus.
pedestrian on the left, where the person in the right camera image
corresponds to the teal cylinder in the rviz view.                        At a nominal speed of 1.2m/s, which is approximately the
                                                                          average human walking pace [25], the vehicle maintained
                                                                          safe distance to the pedestrians and generally respected social
achieved by combining Lidar’s pointcloud data with camera                 norms. While a safety driver was walking approximately
images [26]. The speed, velocity, and size (radius) of a                  five meters behind vehicle, he never had to intervene or
pedestrian are estimated by clustering the pointcloud data [27].          take over control at any time during the ten runs. Since
The estimated radius includes a buffer (comfort) zone as                  people in North America follow the right-handed rule, the
reported in [2], [16]. Obstacles within a 10m × 10m square                SA-CADRL policy with right-handed norms is used for the
(perception range) centered at vehicle are detected and used              hardware experiment, which causes the vehicle to generally
to populate an occupancy map, shown as the white square                   pass pedestrians on the right and overtake on the left. For
in Fig. 8a. Interested readers are referred to [28] for more              examples, snippets of the experiment are shown in Fig. 8.
details on the perception system and hardware construction                A hardware demonstration video can be found at https:
of the robot.                                                             //youtu.be/CK1szio7PyA.
   Motion planning uses the diffusion map algorithm [29]
for finding global paths and SA-CADRL for local collision                                          V. C ONCLUSION
avoidance. In particular, the diffusion map algorithm considers               This work presented SA-CADRL, a multiagent collision
static obstacles in the environment to find a subgoal within the           avoidance algorithm that considers and exhibits socially
vehicle’s planning horizon (5m), which is shown at the end                 compliant behaviors. In particular, in a reinforcement learning
of the green line in Fig. 8a. Also, a set of feasible directions           framework, a pair of simulated agents navigate around each
(heading and range) is computed, which corresponds to the                  other to learn a policy that respect human navigation norms,
free space in the occupancy map (white square). The feasible               such as passing on the right and overtaking on the left in a
directions are visualized as the thin blue lines emanating                 right-handed system. This approach is further generalized
from the vehicle. SA-CADRL takes in the set of detected                    to multiagent (n > 2) scenarios through the use of a
symmetrical neural network structure. Moreover, SA-CADRL                        [14] Y. Chen, M. Liu, M. Everett, and J. P. How, “Decentralized, non-
is implemented on robotic hardware, which enabled fully                              communicating multiagent collision avoidance with deep reinforcement
                                                                                     learning,” in Proceedings of the 2017 IEEE International Conference
autonomous navigation at human walking speed in a dynamic                            on Robotics and Automation (ICRA), Singapore, 2017.
environment with many pedestrians. Future work will consider                    [15] P. Abbeel and A. Y. Ng, “Apprenticeship learning via inverse rein-
the relationships between nearby pedestrians, such as a group                        forcement learning,” in Proceedings of the Twenty-First International
                                                                                     Conference on Machine Learning, ser. ICML ’04. New York, NY,
of people who walk together.                                                         USA: ACM, 2004, pp. 1–.
                                                                                [16] B. Kim and J. Pineau, “Socially adaptive path planning in human
                   ACKNOWLEDGMENT                                                    environments using inverse reinforcement learning,” International
   This work is supported by Ford Motor Company.                                     Journal of Social Robotics, vol. 8, no. 1, pp. 51–66, June 2015.
                                                                                [17] M. Kuderer, H. Kretzschmar, C. Sprunk, and W. Burgard, “Feature-
                             R EFERENCES                                             based prediction of trajectories for socially compliant navigation,” in
                                                                                     Robotics:Science and Systems, 2012.
 [1] H. Bai, S. Cai, N. Ye, D. Hsu, and W. S. Lee, “Intention-aware online      [18] R. A. Knepper and D. Rus, “Pedestrian-inspired sampling-based
     POMDP planning for autonomous driving in a crowd,” in Proceedings               multi-robot collision avoidance,” in 2012 IEEE RO-MAN: The 21st
     of the 2015 IEEE International Conference on Robotics and Automation            IEEE International Symposium on Robot and Human Interactive
     (ICRA), May 2015, pp. 454–460.                                                  Communication, Sept. 2012, pp. 94–100.
 [2] H. Kretzschmar, M. Spies, C. Sprunk, and W. Burgard, “Socially             [19] V. Mnih, K. Kavukcuoglu, D. Silver, A. A. Rusu, J. Veness, M. G.
     compliant mobile robot navigation via inverse reinforcement learning,”          Bellemare, A. Graves, M. Riedmiller, A. K. Fidjeland, G. Ostrovski,
     The International Journal of Robotics Research, Jan. 2016.                      S. Petersen, C. Beattie, A. Sadik, I. Antonoglou, H. King, D. Kumaran,
 [3] D. Fox, W. Burgard, and S. Thrun, “The dynamic window approach                  D. Wierstra, S. Legg, and D. Hassabis, “Human-level control through
     to collision avoidance,” IEEE Robotics Automation Magazine, vol. 4,             deep reinforcement learning,” Nature, vol. 518, no. 7540, pp. 529–533,
     no. 1, pp. 23–33, Mar. 1997.                                                    Feb. 2015.
 [4] J. Van den Berg, M. Lin, and D. Manocha, “Reciprocal velocity              [20] D. Silver, A. Huang, C. J. Maddison, A. Guez, L. Sifre, G. van
     obstacles for real-time multi-agent navigation,” in Proceedings of the          den Driessche, J. Schrittwieser, I. Antonoglou, V. Panneershelvam,
     2008 IEEE International Conference on Robotics and Automation                   M. Lanctot, S. Dieleman, D. Grewe, J. Nham, N. Kalchbrenner,
     (ICRA), 2008, pp. 1928–1935.                                                    I. Sutskever, T. Lillicrap, M. Leach, K. Kavukcuoglu, T. Graepel, and
 [5] M. Phillips and M. Likhachev, “SIPP: Safe interval path planning for            D. Hassabis, “Mastering the game of Go with deep neural networks
     dynamic environments,” in Proceedings of the 2011 IEEE International            and tree search,” Nature, vol. 529, no. 7587, pp. 484–489, Jan. 2016.
     Conference on Robotics and Automation (ICRA), May 2011, pp. 5628–          [21] V. Mnih, A. P. Badia, M. Mirza, A. Graves, T. P. Lillicrap, T. Harley,
     5635.                                                                           D. Silver, and K. Kavukcuoglu, “Asynchronous methods for deep
 [6] J. van den Berg, S. J. Guy, M. Lin, and D. Manocha, “Reciprocal                 reinforcement learning,” arXiv:1602.01783 [cs], Feb. 2016.
     n-body collision avoidance,” in Robotics Research, ser. Springer Tracts    [22] F. Sadeghi and S. Levine, “(CAD)2 RL: Real single-image flight without
     in Advanced Robotics, C. Pradalier, R. Siegwart, and G. Hirzinger,              a single real image,” arXiv:1611.04201 [cs], Nov. 2016.
     Eds. Springer Berlin Heidelberg, 2011, no. 70, pp. 3–19.                   [23] T. Zhang, G. Kahn, S. Levine, and P. Abbeel, “Learning deep control
 [7] S. Kim, S. J. Guy, W. Liu, D. Wilkie, R. W. Lau, M. C. Lin, and                 policies for autonomous aerial vehicles with MPC-guided policy search,”
     D. Manocha, “BRVO: Predicting pedestrian trajectories using velocity-           in 2016 IEEE International Conference on Robotics and Automation
     space reasoning,” Int. J. Rob. Res., vol. 34, no. 2, pp. 201–217, Feb.          (ICRA), May 2016, pp. 528–535.
     2015.                                                                      [24] “The wisdom of crowds,” The Economist, Dec. 2011.
 [8] V. V. Unhelkar, C. Pérez-D’Arpino, L. Stirling, and J. A. Shah, “Human-   [25] T. Gates, D. Noyce, A. Bill, and N. Van Ee, “Recommended walking
     robot co-navigation using anticipatory indicators of human walking              speeds for timing of pedestrian clearance intervals based on character-
     motion,” in Proceedings of the 2015 IEEE International Conference               istics of the pedestrian population,” Transportation Research Record:
     on Robotics and Automation (ICRA), May 2015, pp. 6183–6190.                     Journal of the Transportation Research Board, vol. 1982, pp. 38–47,
 [9] P. Trautman, J. Ma, R. M. Murray, and A. Krause, “Robot navigation              Jan. 2006.
     in dense human crowds: Statistical models and experimental studies         [26] J. Miller, A. Hasfura, S. Y. Liu, and J. P. How, “Dynamic arrival rate
     of human–robot cooperation,” The International Journal of Robotics              estimation for campus Mobility On Demand network graphs,” in 2016
     Research, vol. 34, no. 3, pp. 335–356, Mar. 2015.                               IEEE/RSJ International Conference on Intelligent Robots and Systems
[10] D. Helbing and P. Molnár, “Social force model for pedestrian dynamics,”        (IROS), Oct. 2016, pp. 2285–2292.
     Physical Review E, vol. 51, no. 5, pp. 4282–4286, May 1995.                [27] T. Campbell, M. Liu, B. Kulis, J. P. How, and L. Carin, “Dynamic
[11] G. Ferrer, A. Garrell, and A. Sanfeliu, “Robot companion: A social-             clustering via asymptotics of the Dependent Dirichlet Process mixture,”
     force based approach with human awareness-navigation in crowded                 in Advances in Neural Information Processing Systems (NIPS), May
     environments,” in 2013 IEEE/RSJ International Conference on Intelli-            2013.
     gent Robots and Systems, Nov. 2013, pp. 1688–1694.                         [28] M. Everett, “Robot designed for socially acceptable navigation,” Master
[12] G. Ferrer and A. Sanfeliu, “Behavior estimation for a complete                  Thesis, MIT, Cambridge, MA, USA, June 2017.
     framework for human motion prediction in crowded environments,” in         [29] Y. Chen, S.-Y. Liu, M. Liu, J. Miller, and J. P. How, “Motion planning
     Proceedings of the 2014 IEEE International Conference on Robotics               with diffusion maps,” in 2016 IEEE/RSJ International Conference on
     and Automation (ICRA), May 2014, pp. 5940–5945.                                 Intelligent Robots and Systems, Daejeon, Korea, Oct. 2016.
[13] D. Mehta, G. Ferrer, and E. Olson, “Autonomous navigation in dynamic
     social environments using multi-policy decision making,” Oct. 2016.
