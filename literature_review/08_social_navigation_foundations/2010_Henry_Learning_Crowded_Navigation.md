               Learning to Navigate Through Crowded Environments
                             Peter Henry1 , Christian Vollmer1,2 , Brian Ferris1 , and Dieter Fox1
                         1
                          University of Washington, Department of Computer Science & Engineering, Seattle, WA
                     2
                         Neuroinformatics and Cognitive Robotics Lab, Ilmenau University of Technology, Germany


   Abstract— The goal of this research is to enable mobile           such environments. We use these example traces to learn
robots to navigate through crowded environments such as              how people trade-off different factors such as “desire to
indoor shopping malls, airports, or downtown side walks.             move with the flow”, “avoidance of high-density areas”,
The key research question addressed in this paper is how
to learn planners that generate human-like motion behavior.          “preference for walking on the right/left side”, and “desire
Our approach uses inverse reinforcement learning (IRL) to            to reach the goal quickly”. Our learning technique is based
learn human-like navigation behavior based on example paths.         on the following model: First, people plan paths through an
Since robots have only limited sensing, we extend existing IRL       environment that are optimal w.r.t. a cost function, even if
methods to the case of partially observable environments. We         they are not doing so explicitly or even consciously. Second,
demonstrate the capabilities of our approach using a realistic
crowd flow simulator in which we modeled multiple scenarios          this cost function is a weighted combination of various
in crowded environments. We show that our planner learned to         environmental factors, including factors that change over
guide the robot along the flow of people when the environment        time and are only partially observable (e.g., crowd density).
is crowded, and along the shortest path if no people are around.     Third, a person continuously updates the values of these
                                                                     factors based on local perceptions and, fourth, updates the
                                                                     path to the goal if necessary.
                     I. I NTRODUCTION
   The goal of this research is to enable mobile robots                 To learn a path planner from example traces, we build
to navigate through crowded environments such as indoor              on inverse reinforcement learning (IRL), a novel framework
shopping malls, airports, or downtown side walks. Consider a         for learning from demonstrations [14]. IRL has been applied
person trying to get to a certain store in a shopping mall. The      successfully to different problems, including learning to
initially planned path to that store is based on the person’s        decide lane changing in a simulated highway scenario [2],
apriori knowledge about the layout of the mall and the               learning to navigate a vehicle through a parking lot [1]
expected crowd motion patterns in different areas of the mall.       and learning to plan routes through a street network [22].
As the person moves with the flow through the mall, typically        However, these approaches assume that an agent has full
tending to move on the right, she updates her estimates              access to all factors that influence its decision making. In
of the people density and flow based on her observations.            our case, unfortunately, neither a person nor a robot have
Using these updated estimates, she continuously re-assesses          complete knowledge of the density and flow of people in the
the appropriateness of the planned path and decides to follow        environment. Instead, these values must be estimated on the
a different route if necessary. She also continuously trades         fly. In this paper, we show how to perform such an estimation
off crowd following behavior with the desire to reach the            using Gaussian processes [16] and we extend maximum
target, moving against the crowd flow if necessary.                  entropy inverse reinforcement learning [22] to handle this
   Ideally, we would like robots navigating through such             more difficult scenario.
environments to move along paths similar to those of the
people. By moving with the flow of the people, for instance,            We evaluate our approach using the crowd motion simu-
a robot could navigate more efficiently. An additional benefit       lator developed by Treuille and colleagues [20] (see Fig. 1).
of such imitative behavior would be better predictability of         This simulator has been shown to generate realistic motion
robot motion, thereby enabling more natural and socially             patterns based on parameterizable path cost functions. This
acceptable interactions between people and robots [12].              simulator enables us to perform controlled experiments that
While existing robot control systems deployed in crowded             are realistic enough to be transferable to real world scenarios.
environments such as museums or railway stations have the            The experiments demonstrate that our approach is able to
capability to plan paths, update world models on the fly, and        successfully learn navigation paths from demonstrations.
re-plan based on new information, these planning techniques
solely aim at reaching a goal as efficiently as possible [3],           This paper is organized as follows. After discussing related
[15], [18], [19].                                                    work, we present our approach to learning navigation behav-
   The key research question addressed in this paper is how          ior from demonstrations. Then, in Section IV, we describe
one can learn planners that generate human-like motion               how Gaussian process regression can be used to estimate
behavior. Our approach to this problem is to learn a motion          dynamic environmental features. Experimental results are
planner from example traces of people moving through                 presented in Section V, followed by a discussion.
                    II. R ELATED W ORK

   Over the last decade, several mobile robots have been
deployed successfully in crowded environments such as
museums [3] railway stations [15], and exhibits [18], [19].
Typically, these systems solved the problem of navigating
through crowded environments by computing the shortest
path to the next goal and then following this path using a
local collision avoidance system [3]. None of these systems
attempt to make the robot move human-like or follow the
natural flow of people through the environment. In contrast,          Fig. 1.   An overview of the test environment and crowd simulator.
our goal is to enable scenarios in which mobile robots are
not the focus of attention but become every day devices that         Gaussian processes (GPs) have been applied successfully
move through environments with only little special attention.      by the spatial statistics community [4] and, more recently,
   More recently, Kirby and colleagues [7] performed studies       by the robotics [5] community to model environmental
to evaluate different navigation strategies for a robot moving     properties. Here, we show how GPs can be used to estimate
along with a single person. They found that people clearly         models of the density and flow of people in a crowded
preferred moving with a robot that shows more human-               environment.
like navigation behavior. Mueller et. al. [13] developed a
technique that aims at efficiently navigating through crowded           III. I NVERSE R EINFORCEMENT L EARNING WITH
spaces by following people. Their approach continuously                         PARTIALLY O BSERVABLE F EATURES
tracks people in the robot’s vicinity and chooses to follow           In order for a robot to learn how to navigate a crowded
people that move in the direction of the goal. While such          space as humans do, we employ techniques based on
a technique might result in more efficient navigation, the         maximum entropy inverse reinforcement learning (MaxEnt
approach relies on manually tuned heuristics and has no            IRL) [22]. As in [23], we assume that a path, or trace,
explicit criterion for generating human-like behavior.             τ through states si and actions ai,j has a cost    P that is a
   The graphics community has developed path planning              linear combination of real-valued features fτ = ai,j ∈τ fai,j
techniques for efficiently generating naturally looking anima-     observed along the path. In our context, states si correspond
tions of densely crowded scenes [20], [21], [10], [11]. While      to discrete positions in the environment, actions ai,j are
these techniques result in very natural motion patterns, they      transitions between positions si and sj , and vectors of real-
require manual parameter tuning and are not readily appli-         valued features for each action model information such as
cable to robot path planning. In some cases [20], [21] this is     the density of people in the state reached through that action.
due to the fact that the planning techniques assume global         The cost of a path τ is parameterized by feature weights θ:
knowledge about properties such as the motion direction                                                X
and density of all people. Other work [10], [11] is focused                       cost(τ ) = θ · fτ =       θ · fai,j          (1)
on mimicking group crowd behavior by matching into a                                                      ai,j ∈τ
database of observed examples to generate plausible overall
                                                                      The original MaxEnt IRL model assumes that the agent
animations. In contrast to these techniques, our approach
                                                                   has full knowledge of the features in the action space, and
takes limited sensing into account and learns the parameters
                                                                   that these features remain constant for the duration of the
underlying the planning technique. In this paper, we rely on
                                                                   path. For a fixed start and end state, this results in a maximum
a crowd simulator [20] to generate scenarios that allow us
                                                                   entropy distribution over paths parameterized by θ.
to evaluate our approach.
   Over the last years, several researchers have developed                               1 −θ·fτ    1 Pai,j ∈τ −θ·fai,j
                                                                           P (τ |θ) =        e   =      e                                  (2)
techniques for learning Markov Decision Process (MDP)                                   Z(θ)       Z(θ)
models by observing human experts performing a task. The
                                                                   Observe that increasing the linear combination of weights
key idea underlying this family of techniques, which includes
                                                                   and features causes the probability to decrease exponentially.
inverse reinforcement learning [14], [22], maximum margin
                                                                      To match observed behavior, IRL learns cost weights for
planning [17], and apprenticeship learning [2], [1], is to learn
                                                                   the features such that the resulting planned paths are similar
a reward (or cost) function that best explains the expert
                                                                   to the provided example paths. To achieve this, it is necessary
decisions. Reward functions are represented by log-linear
                                                                   and sufficient for the expected feature counts of the robot to
functions of features describing a task environment. While
                                                                   match the observed feature counts of the humans when the
these techniques have been shown to work extremely well in
                                                                   cost is linear in those features [2].
several applications, they assume that all feature values are
                                                                      We wish to find the parameters that maximize the likeli-
known and static during each demonstrated planning cycle.
                                                                   hood of the observed traces T :
In contrast, our scenario requires learning from example
                                                                                                  X
paths that are the result of a (simulated) person updating                          θ∗ = argmax        log P (τ |θ)            (3)
feature value estimates and re-planning on the fly.                                              θ     τ ∈T
It can be shown that the gradient for a single path is the          multiplying by the unnormalized probability e(−θ·fai,j ) of
difference between observed and expected feature counts [2].        taking action ai,j , and finally multiplying by the probability
We denote by f̃ the observed feature counts, which are simply       of all paths from sj to sgoal . The result is normalized by
the sum of features for all actions taken on an example             dividing by the mass of all paths from sstart to sgoal ,
trace τ . The expected feature counts can be obtained by            which is Zs0 start (or equivalently Zsgoal ). More details of
multiplying the probability of each action by the features          the MaxEnt IRL formulation can be found in [22], [23].
for that action, summed over all actions. Let Dai,j be the
expected frequency of action ai,j , conditioned on θ, for all       A. Partially observable, dynamic features
paths τm between the start and goal state. Then the gradient           Our scenario differs from the original MaxEnt IRL ap-
can be expressed as follows.                                        proach in two significant ways. First, the features that will
                              X                                     allow a robot to move with people are as dynamic as the peo-
                   ∇F = f̃ −      Dai,j fai,j             (4)       ple themselves. The density and velocity of crowds change
                                    ai,j
                                                                    over time, both between traces and during the execution
Using online exponentiated gradient descent, the weights θ          of a single trace. During training, however, we only have
are updated using the following formula.                            the final demonstrated traces, and not intermediate plans
                         θn+1 = θn e−γ∇F                     (5)    that were formulated but not executed. For instance, the
                                                                    event of changing a planned path based on an unforeseen
Performing these updates over all paths while gradually             blockage is not labeled as such in the training data. The
reducing γ causes the weights to converge to θ∗ . This is           second distinguishing aspect of our scenario is that the robot
the weight update technique used in [22] and a comparison           has no global knowledge of dynamic features.
of exponentiated gradient descent with other techniques can            In order to extend the MaxEnt IRL framework to this
be found in [8]. Unfortunately, the number of paths is expo-        scenario, we assume that a person updates his estimate of
nential in the number of states. A tractable forward/backward       the environment features at every time step and performs
algorithm is given in [23], similar to forward/backward infer-      re-planning every H ≥ 1 time steps. These assumptions
ence algorithms for Hidden Markov Models and Conditional            allow us to compute the gradients of the example paths
Random Fields [9]. This algorithm is given in Table I.              using a slightly modified training procedure. In a nutshell,
                                                                    we update for each time step the dynamic features within a
Forward/Backward Algorithm:
                                                                    small window around the person’s current location, thereby
                                                                    simulating limited perceptual range (dynamic features out-
Input: start and goal states sstart and sgoal                       side this window are set to prior estimates). Each update
∀si : Zs0 i ← 0                                                     gives us the information available to the person at that point
For N iterations (backward):                                        in time. By assuming that the person plans a path based on
 1: Zs0 goal ← Zs0 goal + 1                                         this information and sticks to this path for the next H time
                      (−θ·f    )                                    steps, the gradient can be computed based on the difference
 2: ∀ai,j : Za0 i,j ← e ai,j
                             Zs0 j
            0
                    P 0                                             between observed and expected feature over the next H steps
 3: ∀si : Zsi ← j Zai,j
                                                                    only, instead of the complete path. However, since this update
∀si : Zsi ← 0                                                       occurs at every time step, we need to compute this H-step
For N iterations (forward):                                         difference for every time step in the path.
 1: Zsstart ← Zsstart + 1                                              Specifically, we define the dynamic features for path τ
 2: ∀ai,j : Zai,j ← Zsi e
                          (−θ·fai,j )
                                                                    and action ai,j at time t to be ftτ and ftai,j , respectively. The
                  P
 3: ∀sj : Zsj ← i Zai,j                                             probability of a path depends on the cost of the path, which is
Result: probability mass Zs0 and Zs for all states s.
                                                                    obtained by adding the weighted features of the partial paths
                                                                    from each time horizon. Letting at represent the action of τ
                                TABLE I                             at timestep t, the probability of a path τ is now given as:
    After executing the forward/backward algorithm, we now                                    1 Pt P0≤h<H −θ·ft t+h
possess values Zsi and Zs0 i for every state, where Zsi is                      P (τ |θ) =        e           a                   (7)
                                                                                             Z(θ)
the accumulated probability mass of all paths from sstart to
si , and Zs0 i is the probability mass of all paths from si to         Because the features are dynamic, we compute a gradient
sgoal . We can utilize these probabilities to compute Dai,j ,       at every timestep of an example path and only H timesteps
which is the expected number of times action ai,j will be           into the future, as compared with (4) in the original IRL
executed over all paths from sstart to sgoal subject to the         formulation, which computes a single gradient for the entire
current weights θ:                                                  path. Our local gradient at timestep t is defined as:

                               Zsi e(−θ·fai,j ) Zs0 j
                                                                                                  X
                                                                                    ∇F t = fet −       Dat i,j ftai,j        (8)
                    Dai,j =                                  (6)
                                        Zs0 start                                                  ai,j ∈H

Intuitively, this computes the expectation for action ai,j by       where all terms are now indexed by the timestep t. In
multiplying the probability of all paths from sstart to si , then   particular, fet is the observed features for the portion of the
example trace between timesteps t and t + H, and Dat i,j is
the expectation of ai,j between t and t + H conditioned on
the current weights θ. We only compute expected features for
actions reachable from the current location within H steps,
hence the restricted summation in (8). However, note that we
must perform the full forward/backward algorithm in Table I
to compute even this subset of action expectation values. The
gradient ∇F t is used to update the weights as in equation (5),
but now the weights θ are updated t times for each training
path. A summary of our learning algorithm can be found in
Table II.


Learning Algorithm:
                                                                         Fig. 2.   Gaussian process mean model of pedestrian density over our
For all training paths τ :                                               simulated environment shown in Fig. 1.
  For all timesteps t in path τ :
                                                                            For training data, we extract demonstration traces from
   1: Update estimates of locally observable features
                                                                         the crowd simulator, where the traces consist of grid cells,
   2: Compute Zs and Zs0 for all states using the algorithm in Table I
                                                                         directions, and local observations of dynamic flow features.
   3: For actions ai,j ∈ H compute Dat i,j with equation (6)
                                                                         These traces were collected from a simulation of normal
   4: Compute the gradient ∇F t with equation (8)
                                                                         pedestrian traffic. It is worth noting that similar example
   5: Update the weights θ with equation (5)
                                                                         traces could be collected from real world pedestrians, using
                              TABLE II                                   either hand labeling or automatic extraction. These simula-
                                                                         tions also provide our mean density and velocity models,
                                                                         which we can use as initial estimates of dynamic feature
B. Features and representation                                           values in unobserved areas of the grid for both training and
   In our current implementation, we use a grid represen-                planning.
tation of a two dimensional space. Additionally, our states                 We found that our training procedure along with these
include a discrete approximation of orientation at 45 degree             features generated intuitively appealing results for weight
intervals. Actions describe valid motion between these grid              values. For instance, low cost weights were learned for
cell states. We found it most natural to express features (and           relative flow features moving in the same direction as the
hence costs) as corresponding to actions. Thus, features of              agent, and much higher costs were obtained for flow features
the grid cells are represented as features on all actions leading        moving in other directions.
into that grid cell’s states. Our features were chosen such that
                                                                             IV. G AUSSIAN P ROCESSES FOR E NVIRONMENTAL
they could be extracted from real robot sensors such as laser
                                                                                         F EATURE E STIMATION
range finders and cameras.
   We conjecture that humans optimize the cost of paths                     Even under the best of circumstances, a robot will only
based on density and velocity of other nearby people (dy-                be able to observe a small portion of the surrounding envi-
namic flow features), balanced against the distance traveled.            ronment. We wish to integrate a robot’s local observations
For density features, we divide the real-valued density into             of density and flow direction in a sound way with priors
four bins. Each action will have a value of 1 in exactly one             over the entire environment to produce a joint distribution
of these bins, and zero in the others. This technique allows             of expected environment state. We perform this integration
the learned weights to form a discrete approximation of a                using Gaussian processes (GP) [16], a non-parametric model
non-linear cost function over density. To represent velocity             that estimates Gaussian distributions over functions based on
features, the average direction and magnitude of velocities              training data.
for people in nearby cells are measured. As each state                      Specifically, our environment is defined as a two-
represents both a position and orientation, we use relative              dimensional coordinate plane over which the robot travels.
velocity features, again discretized into four bins evenly               We wish to model features of density and direction of flow
dividing the range of direction difference between 0 and                 for traffic in this environment. To do so, we consider (α, β),
180 degrees. Each of these directional bins can have various             where α is the (x, y) position in the coordinate plane and β
magnitudes, which we represent with three bins per direction.            is a vector of three values representing traffic density, traffic
In other words, relative direction and velocity magnitude                flow in the x component of the coordinate plane, and traffic
form a “cross-product” feature for each action consisting of             flow in the y component of the coordinate plane, respectively.
12 bins total. We want to learn how humans balance these                    Given a set of features {(α1 , β1 ) · · · (αn , βn )}, we learn
dynamic features against distance traveled, so each action,              GPs that map from input locations, α, to density and flow
or transition between grid cells, has a static feature for the           directions, β. A separate GP models each of the three
distance between the cells.                                              components of β. For each Gaussian process, we use a
standard Gaussian kernel, whose parameters are trained by
minimizing the log-likelihood of a GP over a training set. We
can then evaluate the GP over the entire environment and the
model will produce estimates of mean and variance, nicely
integrating areas of dense and sparse data coverage. One such
mean model of traffic density over our test environment can
be seen in Fig. 2.
   To update this model based on new feature val-
ues, we proceed as follows. Given a set of ob-
servations {(α1 , β1 ) · · · (αn , βn )} at time t, we evalu-
ate the mean model at locations {α1 · · · αn } and sub-
tract the predicted mean from the actual observations
to produce a set of deviation-from-the-prior observations
{ α1 , β 1 · · · αn , β n }. We construct a new GP with these
updated observations, again using a basic Gaussian kernel,
and evaluate the GP over the surrounding environment to get
a smooth estimate of the observed deviation from the mean
model prior. We add these estimated deviations to the mean
model prior to get the updated feature model. The resulting
technique correctly blends the new feature observations with      Fig. 3. A view of the robot’s path (black), a human path (orange/dark
                                                                  gray), and the shortest path (green/light gray). There are two crowd flows,
the prior model. Note that a simple addition of the new           each moving along the right side of the walkway. Note that the robot moves
observations to the prior GP would not result in a correct        with the flow on the right side and then crosses the oncoming crowd flow
estimate, since such an approach would not consider that          in a manner similar to the human path at the end of its journey.
the new observations provide far more information about the                                         Shortest Path   Learned Path
current situation than the (outdated) prior model.                          Mean Distance               1.4             0.9
                                                                            Maximum Distance            3.3             2.3

               V. E XPERIMENTAL R ESULTS                                                          TABLE III

   Our primary goal is to generate robot paths similar to            As a quantitative evaluation we selected various start and
those of humans in crowded environments. We use the crowd         goal points in the lane formation scenario shown in Fig. 4.
motion simulator of [20] to obtain training data. So-called       We consider the path taken by the crowd simulator from start
“swarms” of people were given starting locations and goal         to goal as the ground truth path. We then compare this path
regions instigating natural crowd flows through a simulated       to the path generated by our approach (Learned path). As
3D space. The density and velocity features are extracted         a baseline, we also compare the shortest Euclidean distance
from this simulator, then smoothed and discretized to fit our     path (Shortest path) to the ground truth. To compare two
particular grid-based model. We argue that equivalent local       paths, we compute for each position on the path the shortest
features are available with real world robotic sensors, such as   distance to any position on the other path. From this we can
laser scanners and cameras. Additionally, as our framework        compute the mean distance and maximum distance for a pair
is quite general, novel features could be incorporated as well.   of paths. The results, averaged over six runs, are shown in
   We also use this same crowd simulator to provide a testbed     Table III. From these results we conclude that our learned
for our planner. In order for our results to be realistic and     cost function provides a more natural path through crowded
transferable to real robots, the planner and path following       scenarios than a simple Euclidean distance based planner.
systems are written as node processes in the Robot Operating         Fig. 3 shows an example of the path followed by our
System (ROS) by Willow Garage [6]. We wrote a wrapper             robot (black), the path of a human from the crowd simulator
for the crowd motion simulator in ROS to facilitate testing.      (orange/dark gray), and the simple shortest path (green/light
The robot is represented in the crowd simulator as a single       gray). As can be seen, the path generated with our system
person, which allows the simulated crowds to react naturally      matches nicely with the path of the simulated human. The
to the presence and motion of the robot.                          reason this occurs is that our robot senses the crowd flow
   The path planner uses cost weights learned previously          on the right side of the walkway and has learned low cost
through IRL to define cost weights for all actions in the         weights for walking with flows. Contrast this with the clearly
map. Given best estimates for dynamic features, the linear        disruptive and inefficient simple shortest path, which moves
combination of weights and features gives a real valued cost      against the flow of the crowd.
to each edge. The planner then uses A* search to compute the         One of the properties of the original global crowd simula-
best route to the goal for the current dynamic features. When     tor is lane formation. In the lane formation scenario shown in
new sensor information is available, the dynamic features are     Fig. 4, there are three crowd flows, with the top and bottom
updated and a new planned path is generated from the current      flow moving right, and the middle flow moving left (against
location.                                                         the robot’s desired direction of travel). In the upper panel in
                                                                               more accurate density and flow information, enabling better
                                                                               path planning for each robot individually.
                                                                                                      ACKNOWLEDGEMENTS
                                                                                 This research has been supported by ONR MURI grant
                                                                               N00014-09-1-1052, by the NSF under grant numbers IIS-
                                                                               0705898 and IIS-0812671, and by Toyota InfoTechnology
                                                                               Center USA.
                                                                                                             R EFERENCES
                                                                                [1] P. Abbeel, D. Dolgov, A. Ng, and S. Thrun. Apprenticeship learning
                                                                                    for motion planning with application to parking lot navigation. In
                                                                                    Proc. of the IEEE/RSJ International Conference on Intelligent Robots
                                                                                    and Systems (IROS), 2008.
                                                                                [2] P. Abbeel and A. Ng. Apprenticeship learning via inverse reinforce-
                                                                                    ment learning. In Proc. of the International Conference on Machine
                                                                                    Learning, 2004.
                                                                                [3] W. Burgard, A. B. Cremers, D. Fox, D. Hähnel, G. Lakemeyer,
                                                                                    D. Schulz, W. Steiner, and S. Thrun. Experiences with an interactive
                                                                                    museum tour-guide robot. Artificial Intelligence, 114(1-2):3–55, 1999.
Fig. 4. The robot plans a path in the lane formation scenario. The robot
                                                                                [4] N. Cressie. Statistics for spatial data, revised edition. Wiley, 1993.
is shown as a black circle, the path taken so far (and planned) by our
                                                                                [5] B. Ferris, D. Hähnel, and D. Fox. Gaussian processes for signal
robot is black, and the shortest path is green (light gray). The portion of
                                                                                    strength-based location estimation. In Proc. of Robotics: Science and
the robot’s path to its right is its planned path when it is at the position
                                                                                    Systems (RSS), 2006.
shown. There are three crowd flows: the top and bottom flows are moving
                                                                                [6] Willow      Garage.              Robot      operating   system      (ros).
right, and the middle flow moves left, against the robot. Upper panel: The
                                                                                    http://www.willowgarage.com/pages/software/ros-platform.
robot can observe some of the oncoming flow, and plans a path to avoid
                                                                                [7] R. Kirby, J. Forlizzi, and R. Simmons. Natural person-following
the oncoming crowd. Note that beyond the locally observable features, the
                                                                                    behavior for social robots. In Proc. of Human-Robot Interaction, 2007.
robot’s planned future path takes it back to the middle. Lower panel: The
                                                                                [8] J. Kivinen and M. K. Warmuth. Exponentiated gradient versus gradient
conclusion of the lane formation scenario, showing that the robot has moved
                                                                                    exponentiated gradient versus gradient descent for linear predictors.
with the top crowd flow which was also moving right.
                                                                                    Information and Computation, 1997.
                                                                                [9] J. Lafferty, A. McCallum, and F. Pereira. Conditional random fields:
Fig. 4, the shortest path clearly moves against the flow. The                       Probabilistic models for segmenting and labeling sequence data. In
planned path moves into a correct flow, but then reverts to the                     Proc. of the International Conference on Machine Learning, 2001.
                                                                               [10] K.H. Lee, M. G. Choi, Q. Hong, and J. Lee. Group behavior from
shortest path outside the sensor range. In the lower panel, we                      video: A data-driven approach to crowd simulation. In Proceedings
can see that the robot has continued to move with the correct,                      of the Eurographics Symposium on Computer Animation, 2007.
rightward moving flow, as it has obtained additional dynamic                   [11] A. Lerner, Y. Chrysanthou, and D. Lischinski. Crowds by example.
                                                                                    In Eurographics, 2007.
feature information as it moves forward. Our learned cost                      [12] M. Michalowski, S. Sabanovic, C. DiSalvo, D. Busquets, L. Hiatt,
function planner smoothly reverts to following the shortest                         N. Melchior, and R. Simmons. Socially distributed perception:
path in the absence of crowd flows. Note that the system                            GRACE plays social tag at AAAI-05. Autonomous Robots, 22, 2007.
                                                                               [13] J. Mueller, C. Stachniss, K. Arras, and W. Burgard. Socially inspired
was not trained on the lane formation scenario, yet exhibits                        motion planning for mobile robots in populated environments. In
natural, efficient behavior.                                                        Proc. of International Conference on Cognitive Systems, 2008.
   These properties of the algorithm can be seen in an                         [14] A. Ng and S. Russell. Algorithms for inverse reinforcement learning.
                                                                                    In Proc. of the International Conference on Machine Learning, 2000.
accompanying video. Longer videos can be found at                              [15] E. Prassler, J. Scholz, and P. Fiorini. A robotic wheelchair for crowded
http://www.cs.washington.edu/robotics/crowd.                                        public environments. IEEE Robotics & Automation Mag., 7(1), 2001.
                                                                               [16] C.E. Rasmussen and C.K.I. Williams. Gaussian processes for machine
                          VI. C ONCLUSION                                           learning. The MIT Press, 2005.
                                                                               [17] N. Ratliff, J. Bagnell, and M. Zinkevich. Maximum margin planning.
   We showed how to extend inverse reinforcement learning                           In Proc. of the International Conference on Machine Learning, 2006.
to deal with dynamic and partially observed features. The                      [18] R. Siegwart, K. Arras, S. Bouabdallah, D. Burnier, G. Froide-
                                                                                    vaux, X. Greppin, B. Jensen, A. Lorotte, L. Mayor, M. Meisser,
resulting system is able to learn to imitate human pedestrian                       R. Philippsen, R. Piguet, G. Ramel, G. Terrien, and N. Tomatis. Robox
behavior in crowded environments. With only a local sensor                          at expo.02: A large-scale installation of personal robots. Robotics and
model, we use Gaussian processes to extend local informa-                           Autonomous Systems, 42, 2003.
                                                                               [19] R. Simmons et.al. GRACE: An autonomous robot for the AAAI robot
tion beyond the sensor range in a principled manner.                                challenge. AAAI Magazine, 24(2), 2003.
   Our evaluation was performed within a realistic crowd                       [20] A. Treuille, S. Cooper, and Z. Popović. Continuum crowds. ACM
simulator, and produced natural paths that integrated with                          Transactions on Graphics (Proc. of SIGGRAPH), 25(3), 2006.
                                                                               [21] J. van den Berg, S. Patil, J. Sewall, D. Manocha, and M. Lin.
existing crowd flows. We conjecture that our work produces                          Interactive navigation of individual agents in crowded environments.
more socially acceptable motion that will allow robots to                           In Proc. of ymposium on Interactive 3D Graphics and Games, 2008.
perform tasks seamlessly in crowded environments.                              [22] B. Ziebart, A. Maas, J. Bagnell, and A. Dey. Maximum entropy
                                                                                    inverse reinforcement learning. In Proc. of the National Conference
   In future work we hope to learn weights based on real                            on Artificial Intelligence (AAAI), 2008.
world crowds, and implement the system on an actual robot.                     [23] B. Ziebart, A. Maas, J. Bagnell, and A. Dey. Navigate like a cabbie:
In a scenario with multiple robots distributed throughout the                       Probabilistic reasoning from observed context-aware behavior. In
                                                                                    International Conference on Ubiquitous Computing (UbiComp), 2008.
environment, the Gaussian process model will allow their
local sensor readings to be combined across the map to allow
