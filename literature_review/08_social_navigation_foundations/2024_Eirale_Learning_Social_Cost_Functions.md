                                                             L EARNING S OCIAL C OST F UNCTIONS FOR
                                                                 H UMAN -AWARE PATH P LANNING


                                                                    Andrea Eirale                                            Matteo Leonetti
                                                   Department of Electronics and Telecommunications                     Department of Informatics
                                                                 Politecnico di Torino                                    King’s College London
arXiv:2407.10547v2 [cs.RO] 18 Oct 2024




                                                               Torino, TO, 10129, Italy                                        London, UK
                                                            andrea.eirale@polito.it                                   matteo.leonetti@kcl.ac.uk

                                                                                         Marcello Chiaberge
                                                                           Department of Electronics and Telecommunications
                                                                                         Politecnico di Torino
                                                                                       Torino, TO, 10129, Italy
                                                                                 marcello.chiaberge@polito.it




                                                                                              A BSTRACT
                                                  Achieving social acceptance is one of the main goals of Social Robotic Navigation. Despite this
                                                  topic has received increasing interest in recent years, most of the research has focused on driving the
                                                  robotic agent along obstacle-free trajectories, planning around estimates of future human motion to
                                                  respect personal distances and optimize navigation. However, social interactions in everyday life are
                                                  also dictated by norms that do not strictly depend on movement, such as when standing at the end of
                                                  a queue rather than cutting it. In this paper, we propose a novel method to recognize common social
                                                  scenarios and modify a traditional planner’s cost function to adapt to them. This solution enables the
                                                  robot to carry out different social navigation behaviors that would not arise otherwise, maintaining
                                                  the robustness of traditional navigation. Our approach allows the robot to learn different social norms
                                                  with a single learned model, rather than having different modules for each task. As a proof of concept,
                                                  we consider the tasks of queuing and respect interaction spaces of groups of people talking to one
                                                  another, but the method can be extended to other human activities that do not involve motion.

                                         Keywords Human-Aware Navigation · Path Planning · Social Robotics

                                         1   Introduction
                                         Robot navigation, especially indoor, has made tremendous progress, enabling the first commercial robots to enter a
                                         large number of homes as well as public spaces, such as shopping centers, airports, and restaurants. Most such robots
                                         are based on geometric navigation, treating people as dynamic obstacles. On the other hand, social navigation aims to
                                         achieve socially acceptable robot behavior—a central goal of sharing spaces with service robots.
                                         Most of the work in social navigation is focused on the direction and velocity of the people surrounding the robot, to
                                         respect personal space and act naturally in scenarios that require coordination, such as narrow corridors. Our work is
                                         orthogonal to such efforts and considers how robot path planning should be affected not by people’s velocity but by
                                         their activity. Indeed, even when people do not move at all, such as in a queue, the robot should not just consider them
                                         as static obstacles and cut in front of them.
                                         We propose a learning-based approach that leverages existing widespread planners. We focus the learning effort on the
                                         social aspect, rather than on areas of navigation in which current planners are very effective, such as obstacle avoidance.
                                         For this reason, contrary to end-to-end learning, we propose to learn an additional term of the cost function to use in
                                         planning, while retaining the default behavior everywhere else. Planners, to be efficient, work on a cost map, while
                                         social navigation depends on many other aspects, such as whether two obstacles are, in fact, people, and whether they
Running Title for Header


are talking to each other or not. Our model takes in input a representation of the position of the people in the vicinity of
the robot and the position of the goal, and outputs a social cost map in addition to the usual obstacle one. We present an
architecture and a methodology to train such a neural network, which effectively projects the social navigation problem
into classical 2D navigation.
As a proof of concept, we use two common situations that appear frequently in public spaces: people queuing and
people talking in small groups. Our methodology is not tied to these particular scenarios and can be extended to any
other setting in which practitioners can provide a dataset. Both scenarios have been extensively studied separately. We
show how the same method can effectively plan for both scenarios at the same time, with the potential to incorporate
many more. We evaluate the generalization abilities of the proposed architecture; we analyze the generated plans in a
simulated environment in Gazebo [1], and we demonstrate the resulting behaviors in the real world on a Pal Robotics
TIAGo.

2         Related Work

The first examples of designing a behavioral policy able to consider social factors date back more than twenty years,
with the deployment of RHINO [2] and MINERVA [3] as tour guides in museums. In those cases, the robotic system
perceived people as dynamic, non-responsive obstacles. In the following years, researchers focused on systems able to
distinguish humans from inanimate objects.

2.1        Motion-based Human-Aware Navigation

Many works focused on proxemics, inflating and reshaping the cost function of people in the scenery, depending on the
velocity and the facing direction of each person [4, 5, 6, 7]. One of the most well-known solutions in this category is
the Robot Operating System (ROS) social navigation layers 1 , which alter the cost map with a Gaussian distribution
around people, with an increased cost in the direction of motion. Mateus et al. [8] exploit deep learning with hybrid
asymmetric Gaussian functions to represent proxemics for modeling comfort distance with pedestrians. Truong and
Ngo [9] took states (position, orientation, motion, and hand poses) and social interaction information relative to the
robot into account to model extended personal space and social interaction space using two-dimensional Gaussian
functions.
Social Force Model (SFM) [10] is another popular technique to model human and robot motions. Ferrer et al. [11]
extend the SFM to present a proactive navigation approach, where the robot can produce actions with a minimum
impact on surrounding pedestrians. Yang et al. [12] employ the SFM on an omnidirectional robot to achieve natural and
human-like movements. More recent works consider autonomous agents able to plan an optimal trajectory, avoiding
collisions with people and obstacles, by planning around estimates of future human motion. These predictions are often
achieved with deep neural networks, like generative adversarial networks [13], convolutional neural networks [14, 15],
and attention transformers [16].
Intention-aware navigation is the direct evolution of the previous methods. In this case, by exploiting behavior prediction
models, it is possible not only to predict the future movements of humans but also to estimate their final goals. Bai et al.
[17] model the uncertainty of human intent in the Partially Observable Markov Decision Process (POMDP) framework.
Navigation in dense human crowds is another interesting task, where solutions focused on avoiding blockage due
to human activities [18] and cooperating with people through interacting Gaussian processes [19]. Mavrogiannis et
al. employ geometric [20] and topological invariant [21] representations to model the coupling among trajectories of
multiple navigating agents.
Deep Reinforcement Learning has been used in many works for prediction in crowd navigation domains. Chen et
al. [22] apply CADRL, a deep reinforcement learning framework for socially aware multi-agent collision avoidance.
Everett et al. [23] exploit an actor-critic variant to relax prior assumptions and learn policies and agent motion models
simultaneously. Furthermore, Tai et al. [24] train a generative adversarial imitation learning model on a dataset
generated using the social force model [10]. Finally, Chen et al. [25] use attention-based reinforcement learning to
produce interaction-aware collision avoidance behaviors.
The works cited above, as well as the majority of scientific literature on social navigation, focus on people’s movements:
their trajectory, intention, and destination. However, several social norms are independent of movement but dependent
on people’s activity. For instance, walking between two people talking to each other is considered rude, even if they are
just standing still. Such scenarios are currently under-represented in the scientific literature and form the basis of this
work.
      1
          http://wiki.ros.org/social_navigation_layers


                                                             2
Running Title for Header


2.2   Task-specific Social Navigation

Other works have been more focused on solving specific social tasks during navigation. Xiao et al. [26] train a
Performer architecture [27] in an imitation-learning fashion to learn a cost function and improve an MPC controller.
This system is then used to solve different social tasks, such as moving around corners and respecting comfort distance
in a human-aware manner. However, unlike our approach, Performer-MPC requires the cost function to be learned
individually for each navigation scenario.
Within the queue following, one of the social navigation scenarios we consider in this paper, Nakauchi et al. [28]
designed a dedicated pipeline. Their work focuses on how a line of people can be defined and then perceived by the
autonomous agent. The navigation system generates a series of goals (depending on the number of people in the queue)
until the back of the line is reached, and does not provide full path planning. In [29, 30], Banisetty et al. exploit simple
geometric reasoning to compute a social goal at the beginning of the line. The true goal of the navigation, placed at the
end of the line, is then replaced with the social goal. However, this system only allows the robot to join the queue and is
unable to follow the line until the robot reaches the final goal.
Many works focused on detecting groups of people, based on the definition of F-formations provided by Kendon [31].
Cristiani et al. [32] and Setti et al. [33] proposed Hough Voting with the people’s positions and head orientations to
detect F-formations, while Hedayati et al. [34, 35] treated the problem as a binary classification. A few works focused
on unsupervised group detection in dynamic, egocentric views [36, 37], while Schmuck et al. [38, 39] proposed GROup
detection With Link prediction (GROWL), demonstrating the effectiveness of Graph Neural Network in the detection of
people interaction. While our work does not strictly focus on recognizing the complex connections within groups of
people, our experimentation shows that, for social navigation purposes, implicit knowledge of the interaction between
people arising from simple spatial information is often sufficient to recognize and avoid sparse groups of people.
However, group detection could be integrated within our methodology to further improve the navigation, especially
through dense crowds.
Differently from all the work described above, our approach is targeted at all scenarios in which people are static, and
yet their position or activity dictates socially acceptable robot paths.

3     Background
Grid-based path planners, such as Dijkstra’s or A*, work with a discrete representation of the environment, which can
be formalized as a two-dimensional, undirected graph M = (V, E), usually referred to as a grid map. In this graph,
V is a vertex set of size n × m, where each vertex corresponds to a cell in the map, and E is an edge set of size k.
Edges connect adjacent map cells. A path is a sequence of vertices P = (v1 , v2 , ..., vn ) such that there exists an edge
ei,i+1 ∈ E connecting vi and vi+1 , with an associated distance di,i+1 for 1 ≤ i < n − 1.
Given a starting vertex vs ∈ V and a goal vg ∈ V , a shortest feasible path from vs to vg is defined as P ∗ =
(v1 , v2 , ..., vn ), where v1 = vs and vn = vg . This path is a minimizer of:
                                                                  n−1
                                                                  X
                                         ∗
                                       P = arg minv1,...,vn∈V           fc (vi , vi+1 ),                                (1)
                                                                  i=1
where fc : V × V → R+ is a cost function.
Cost functions can be defined with several terms, encoding both the distance between two nodes and the desirability of
each node. A cost map C corresponding to a grid map M is an n × m matrix, with a cost ci ∈ R+ for each element
vi ∈ V , representing the cost of entering the node. Usually, a priori information about the environment, like walls and
other static obstacles, is gathered in a global cost map CG . Sensor data, containing the detection of obstacles around the
agent, are instead included in a local cost map CL centered on the robot’s reference frame. The total cost of a transition
is, therefore:
                                         fc (vi , vi+1 ) = di,i+1 + cG,i+1 + cL,i+1 ,                                   (2)
where cG,i+1 and cL,i+1 are the costs of vi+1 respectively in CG and CL .

4     Methodology
We want to retain all the desirable properties of grid-based navigation systems, such as path optimality and obstacle
avoidance, while introducing socially acceptable behaviors. All social aspects that require the robot to avoid a particular
node in the map can be encoded in an additional cost map. We learn the social cost function fS : MS → CS through a
deep neural network, able to generate the social cost map CS encoding social obstacles.


                                                             3
Running Title for Header




Figure 1: Representation of the pipeline used to integrate the social costs into the traditional navigation system cost
function. The social grid map MS is obtained from the position of the goal and people. The planner will compute the
shortest path towards the goal considering the social cost map CS in addition to all the other obstacle cost maps.


Figure 1 shows the pipeline of the methodology. Positions of the goal and people are gathered into a social local grid
map MS , centered on the robot’s reference frame. A learned encoder-decoder produces the social cost map, which is
added to the other navigation costs to produce the total cost map. This process repeats continually, as the social cost
map is regularly updated to reflect the latest position of the people in the scene.
The total cost expressed in Equation 2 can then be rewritten as:
                                  fc (vi , vi+1 ) = di,i+1 + cG,i+1 + cL,i+1 + cS,i+1 ,                                (3)
where cS,i+1 is the costs added by the social cost map CS .
In the rest of this section, we will describe the network’s architecture of the social cost function fS , how the training
dataset is created, and how the network is deployed in a real system.

4.1   Network Architecture




                 Figure 2: Representation of the Encoder-Decoder neural network used in this work.

The network is an encoder-decoder consisting of convolutional, maxpooling, and upscaling layers with 342, 049
(learnable) parameters. The network structure is shown in Figure 2. The input discretizes a 24x24m area with a
resolution of 0.2m, represented in a grid map with 120x120 cells. These measures are compatible with a typical indoor
Lidar sensor, usually in the 8–18m range.


                                                            4
Running Title for Header


4.2     Dataset creation

We generate the dataset with a series of RGB images for each human activity we want the system to react to. The
                             (i)  (i)
dataset consists of pairs {(MS , CS )} of grid map and corresponding cost map.
The maps for a particular human activity only have elements pertaining to that activity, excluding other elements, such
as obstacles. The label image, that is, the intended output of the network, is a grey-scale cost map with the same
dimensions as the input image, representing only the costs corresponding to the input map.
As a proof of concept, in this work, we consider the social scenarios of a queue of people and that of small groups of
people talking. In principle, any scenario that only requires the robot to avoid certain areas can be added.

4.2.1    Queuing
In this scenario, we expect the robot to follow the queue to the goal without cutting the line. We create grid maps with a
line of people behind a goal, represented with two different colors, so that the network can distinguish the people from
the goal. Each sample we generate is randomized through a series of varying parameters: the number of people in the
queue (which also influences the total length of the queue), the distance between two people, the distance between the
first person and the goal, and the deviation of each person from the center axis of the queue. The label image represents
a U-shaped obstacle surrounding the queue. The thickness of the U-shaped obstacle walls should be tuned according to
the robot’s footprint, in order for the planner to plan around the queue and leave the only available path toward the goal
behind the queue (cf. Figure 1). This “social corridor" towards the goal should be narrow enough to force the robot to
wait behind the last person.

4.2.2    Groups of People
In this scenario, we expect the robot to go around groups of people rather than through them. The input grid map
contains the small groups of people. In this case, the randomized parameters are: the number of people for each group,
their position in the map, and the number of groups. The label image consists of a variable number of virtual obstacles
(depending on the position of the people), filling the gap between them.

4.2.3    Further refinements
Each training image contains at least one instance for each considered social scenario, positioned randomly within the
grid map space. To improve generalization, we also diversify the dataset according to the following criteria. In the
queuing scenario, with a small probability, the training image does not include the queue. Instead, it has the goal in a
random position, with the label image not containing any virtual obstacle. This variation prevents the network from
associating the social obstacle with the goal alone. Similarly, to prevent the network from associating the obstacle with
each person instead of a group of people, a certain number of isolated people have a probability of spawning in the
image. Each generated sample pair is oriented differently to obtain rotation invariance in the prediction.
Every sample pair of grid map and label is created programmatically with an automatic generator, which may raise the
question: Can such a generator be used online—do we need the neural network at all? The generator for each scenario
                       (i)  (i)
can produce pairs (MS , CS ), but it is not equivalent to the function fS that translates a general social grid map into a
cost map. The generator first creates the social obstacles in randomized locations and then places people and the goal.
This is easier than the inverse operation, and works on a single scenario. For this reason, generators are used only to
produce samples for the function fS , which is then learned to classify a given grid map into its corresponding cost map
and to do so with possibly different scenarios simultaneously.

4.3     Deployment

We deployed the method in simulation and on a real robot by integrating it into a ROS2 [40] node. Periodically,
this node retrieves the position of the goal and people and converts this information into the input grid map image
representation MS used by the network. The generated image is then provided to the neural network, and the output
prediction of the social cost map CS is published on an OccupancyGrid ROS2 topic. This map is used as a local cost
map by the Nav2 [41] planner, in addition to all the other traditional cost maps provided to the navigation system. From
Nav2 parameters, we select a wavefront Dijkstra expanded holonomic planner in combination with a Model Predictive
Path Integral Controller (MPPI). In order to wait in line behind each person, we use a simple Nav2 behavior tree with
Wait nodes in combination with a short obstacle maximum detection range, which enables the robot to reach the queue
and then wait for the following person to proceed, freeing the computed path, before advancing.


                                                            5
Running Title for Header



Table 1: Parameters used for training and test datasets. The "Success" column represents the percentage of samples in
which the network could correctly recognize and delimit each social scenario.
    Dataset               Samples          People in queue       People in group       Number of              Success
                                                                                        groups
    Train                       5e5             2 to 5                  2                   1                   n/a
    Test queue only             400             2 to 15                n/a                 n/a                95.75%
    Test groups                 300               n/a                2 to 7               1 to 5              98.67%
    only
    Test queue and              300             2 to 9               2 to 4               1 to 3              97.33%
    groups


5         Experimental Validation

In this section, we first evaluate the generalization of the learned social cost function, and then demonstrate the resulting
behaviors in a number of scenarios both in simulation and on a real robot. Our focus is on evaluating the system’s ability
to accurately recognize and handle the predefined static social tasks. Other social factors, such as proxemics, which
involve understanding and maintaining appropriate personal space, or navigating dynamic and crowded environments,
are not taken into account. Our method is designed as a modular plug-in that can be seamlessly integrated with other
planners based on cost maps, which can address any additional aspects of social navigation.

5.1       Learning Evaluation

The network was trained with a generated dataset containing 5 × 105 samples for 5 epochs on a machine with an Intel
Core i7-9700K CPU and an Nvidia GeForce RTX 2080 Ti, taking approximately 30 minutes. Although the generated
cost maps may show minor discrepancies from the expected correct labels in a few cells, they may still be capable
of producing socially acceptable paths. That is, what would increase the error in terms of the accuracy of cost map
generation, actually results in a perfectly acceptable behaviour. For this reason, we measure the success rate of the
generated cost maps rather than relying solely on the accuracy of the cost map on the test set. A cost map is deemed
successful if the path it generates adheres to social norms—specifically, if it follows the queue correctly and avoids
navigating through or disrupting groups. Conversely, a cost map is considered unsuccessful if the introduced costs lead
to navigation failures or result in paths that violate social norms, such as cutting across groups or deviating from the
queue.
We produced three different test sets, containing respectively images only with queues, only with groups, and with
queues and groups mixed. Table 1 shows the parameters for training, testing, and success rates. In every dataset we
generated for training and testing, where the queue appears, the distance between two people in the line and from the
first person and the goal is in the range 0.5-1.5 meters, while the deviation of each person from the center axis of the
queue is in the range 0-0.5 meters from each side 2 . In all cases the success rate is above 95%, which we consider
sufficiently reliable.

5.2       Simulated Scenarios

We now demonstrate the system in several practical scenarios in simulation, comparing the generated plan with and
without the learned social costs. We built Gazebo [1] simulation environments containing a queue of people, a variable
number of groups of people interacting, and other people passing by (Figure 3a). The robot mounts a lidar sensor to
detect physical obstacles around it, while the information regarding the position of people is obtained directly from the
simulator.
In Figure 3, the robot is given a goal in front of a queue. The network can recognize and delimit the queue as well as the
area between each group of people talking. Given the social obstacles, the planner computes a path around the groups
and the line of people, queuing correctly behind the last person in line. In comparison, without the social layer, the
robot plans between the people talking and directly to the goal, cutting the line (Figure 3c).
      2
   The source code we used to generate each dataset and to train the network is available at https://github.com/PIC4SeR/
SocialCostFunction


                                                             6
Running Title for Header




   (a) Gazebo simulation environment              (b) With Social cost map                (c) Without Social cost map
Figure 3: Simulation of navigation in a demo environment with three different groups of people interacting with each
other and one queue, visualized in (a) with Gazebo. Magenta patches in the cost map represent areas with high costs
corresponding to obstacles, while the cyan-to-blue gradient is a decreasing cost that inflates the obstacles. The green
line is the computed path towards the goal, positioned at the end of the queue. In (b), the social cost map is included,
allowing the navigation algorithm to plan a path that drives the robot at the beginning of the queue without crossing any
group of people. On the contrary, in (c) the social cost map is not considered; the robot cuts the line directly to the goal
and passes between a group of people talking.




                (a) Front                                 (b) Side                                 (c) Back
Figure 4: Simulation of the robot approaching the queue from different directions: from the front (a), the side (b), and
the back (c) of the line of people. As can be seen, with the social cost map, the planner is always able to set the robot in
the queue correctly.



We further demonstrate the queue task by approaching the line of people from different angles. The robot is positioned
in front, on the side, and behind different queues containing a variable number of people. As seen from Figure 4, the
network can correctly recognize the queue regardless of where the robot comes from. Furthermore, the provided social
cost map allows the planner to compute an appropriate path for the robot to queue correctly, position behind the last
person, and follow the line of people until the goal is reached. Although the maximum number of people appearing in
training set queues is 5, the network can correctly recognize and delimit a queue with any number of people, as long as
the whole line is sufficiently aligned and contained within the input image (Figure 5(b)).
We further demonstrate the talking groups scenario in Figure 5(a). The network can correctly identify different groups
formed by a variable number of people. The network’s virtual obstacles often have irregular shapes, but they are
sufficient to prevent the robot from crossing the interaction zone.
A series of limitations of the network are dictated by the dataset used for its training. For example, the network cannot
correctly recognize the queue if it is not settled along a straight line, since our dataset only contained straight queues.
Our tests demonstrated that as long as each person’s deviation from the center of the image does not exceed 1m (from
both sides), the network can classify the queue correctly, but it often fails otherwise. Varying the maximum distance
between each person in the queue could also lead to instability of the recognition. We noted that recognition starts
failing when the mutual distance between people in the line is around 3m. Furthermore, while groups of people not in a
queue but near one do not usually interfere, they may be interpreted as a second queue if placed near the goal. Similarly,
if a goal is given too close to a particularly aligned group, it could be misinterpreted as a line of people.


                                                             7
Running Title for Header




                            (a)                                                           (b)
Figure 5: Simulation of the robot moving between multiple groups of people (a) and approaching a long queue of
people (b). The network can recognize and delimit the whole queue and each group, assigning high costs to the
interaction areas between the people.




Figure 6: Tests carried out on the robot in a real environment. With the social cost map enabled, the robot can approach
the queue from the beginning, stay behind the last person as the line proceeds, and wait for its turn until the goal at the
end of the queue is reached.


Other incorrect results could arise in the presence of a crowd of people. The network can correctly recognize multiple
groups of people and set the appropriate costs for each interaction space, even when such groups are close to each other.
However, if the distances between people of different groups are smaller than the distances of people within a group,
the network can produce incorrect virtual obstacles. Further refinement of the dataset can overcome some of these
limitations, but if the environment is extremely crowded, other strategies that require the robot to ask people to move
become necessary.


5.3   Real-robot deployment

The same system used in the simulation environment was deployed on a PAL Robotics TIAGo robot. Similarly to the
simulation, the Lidar sensor detects obstacles around the robot. The information regarding the number and position of
people in the scene are extracted from YoloV8 [42], using an RGB-D camera mounted on TIAGo’s head. We recreated
the tests made in simulation in the real environment (one example is shown in Figure 6).
For the queue task, once the people in line were correctly recognized and localized, the robot was given different starting
points: in front, on the side, and behind the queue. Also in the real-life setting, the network recognized and delimited


                                                            8
Running Title for Header


the queue correctly. The robot entered the line of people and followed it until the goal was reached, independently from
the direction it came from.
We recreated a scenario with multiple groups with different numbers of people. A goal was provided at the end of the
map. The network delimited the interaction areas, and the robot reached the goal without crossing any group of people.
The reliability of the perception and tracking system may limit the correctness of the computed social cost. In the
queuing task, when the robot enters the line of people, the last person in the queue can obstruct the vision of the people
behind. For this reason, the social grid map cannot be just generated from perceptions each time. To mitigate this
problem, we keep track of every person seen in the past time instants, similarly to how the navigation stack remembers
obstacles that are not presently in view. We place a marker in the last position where a person was detected and remove
it when the area is in view and the laser sees no obstacle.

6   Conclusions
This paper proposes a novel method to enhance Social Robotic Navigation by modifying the planner’s cost function.
Differently from past literature, we do not focus on proxemics or estimates of people’s movement based on kinematic
information. Instead, we consider areas the robot should plan to avoid based on the position of people in the environment,
in accordance to specific social norms. We designed a modular plug-in that can add this capability seamlessly to
virtually any navigation system. We developed a proof of concept based on two common social tasks: queuing in a line
of people and respecting interaction spaces of people talking with each other. We demonstrate the effectiveness of our
method both in simulation and in a real-world scenario, comparing it with traditional goal-based navigation. We focus
on learning and navigation, and use off-the-shelf libraries for computer vision. The social maps could be further refined
if the vision module was able to detect more than people’s positions, for instance, whether or not they were talking, and
with whom.
Adapting the robot’s behavior to what people are doing in the environment has not received as much attention as how
people are moving. Some social norms affect navigation despite people not moving at all. We expect this line of
research to receive more attention within social navigation in the near future.

Acknowledgment
The work presented in this paper has born from the collaboration between the PIC4SeR Centre for Service Robotics at
Politecnico di Torino and the Sensible Robots Research Group at King’s College London.

References
 [1] Design and use paradigms for gazebo, an open-source multi-robot simulator. In 2004 IEEE/RSJ international
     conference on intelligent robots and systems (IROS)(IEEE Cat. No. 04CH37566), volume 3, pages 2149–2154.
     IEEE, 2004.
 [2] Wolfram Burgard, Armin B Cremers, Dieter Fox, Dirk Hähnel, Gerhard Lakemeyer, Dirk Schulz, Walter Steiner,
     and Sebastian Thrun. The museum tour-guide robot rhino. In Autonome Mobile Systeme 1998: 14. Fachgespräch
     Karlsruhe, 30. November–1. Dezember 1998, pages 245–254. Springer, 1999.
 [3] Sebastian Thrun, Michael Beetz, Maren Bennewitz, Wolfram Burgard, Armin B Cremers, Frank Dellaert, Dieter
     Fox, Dirk Haehnel, Chuck Rosenberg, Nicholas Roy, et al. Probabilistic algorithms and the interactive museum
     tour-guide robot minerva. The international journal of robotics research, 19(11):972–999, 2000.
 [4] Rachel Kirby. Social robot navigation. Carnegie Mellon University, 2010.
 [5] Marina Kollmitz, Kaijen Hsiao, Johannes Gaa, and Wolfram Burgard. Time dependent planning on a layered
     social cost map for human-aware robot navigation. In 2015 European Conference on Mobile Robots (ECMR),
     pages 1–6. IEEE, 2015.
 [6] Leonardo Scandolo and Thierry Fraichard. An anthropomorphic navigation scheme for dynamic scenarios. In
     2011 IEEE International Conference on Robotics and Automation, pages 809–814. IEEE, 2011.
 [7] Fang Fang, Manxiang Shi, Kun Qian, Bo Zhou, and Yahui Gan. A human-aware navigation method for social
     robot based on multi-layer cost map. International Journal of Intelligent Robotics and Applications, 4:308–318,
     2020.
 [8] Andre Mateus, David Ribeiro, Pedro Miraldo, and Jacinto C Nascimento. Efficient and robust pedestrian detection
     using deep learning for human-aware navigation. Robotics and Autonomous Systems, 113:23–37, 2019.


                                                            9
Running Title for Header


 [9] Xuan-Tung Truong and Trung-Dung Ngo. Dynamic social zone based mobile robot navigation for human
     comfortable safety in social environments. International Journal of Social Robotics, 8:663–684, 2016.
[10] Dirk Helbing and Peter Molnar. Social force model for pedestrian dynamics. Physical review E, 51(5):4282, 1995.
[11] Gonzalo Ferrer and Alberto Sanfeliu. Proactive kinodynamic planning using the extended social force model
     and human motion prediction in urban environments. In 2014 IEEE/RSJ International Conference on Intelligent
     Robots and Systems, pages 1730–1735. IEEE, 2014.
[12] Chun-Tang Yang, Tianshi Zhang, Li-Pu Chen, and Li-Chen Fu. Socially-aware navigation of omnidirectional
     mobile robot with extended social force model in multi-human environment. In 2019 IEEE International
     Conference on Systems, Man and Cybernetics (SMC), pages 1963–1968. IEEE, 2019.
[13] Agrim Gupta, Justin Johnson, Li Fei-Fei, Silvio Savarese, and Alexandre Alahi. Social gan: Socially acceptable
     trajectories with generative adversarial networks. In Proceedings of the IEEE conference on computer vision and
     pattern recognition, pages 2255–2264, 2018.
[14] Abduallah Mohamed, Kun Qian, Mohamed Elhoseiny, and Christian Claudel. Social-stgcnn: A social spatio-
     temporal graph convolutional neural network for human trajectory prediction. In Proceedings of the IEEE/CVF
     conference on computer vision and pattern recognition, pages 14424–14432, 2020.
[15] Dapeng Zhao and Jean Oh. Noticing motion patterns: A temporal cnn with a novel convolution operator for
     human trajectory prediction. IEEE Robotics and Automation Letters, 6(2):628–634, 2020.
[16] Anirudh Vemula, Katharina Muelling, and Jean Oh. Social attention: Modeling attention in human crowds. In
     2018 IEEE international Conference on Robotics and Automation (ICRA), pages 4601–4607. IEEE, 2018.
[17] Haoyu Bai, Shaojun Cai, Nan Ye, David Hsu, and Wee Sun Lee. Intention-aware online pomdp planning for
     autonomous driving in a crowd. In 2015 ieee international conference on robotics and automation (icra), pages
     454–460. IEEE, 2015.
[18] Chonhyon Park, Jan Ondřej, Max Gilbert, Kyle Freeman, and Carol O’Sullivan. Hi robot: Human intention-aware
     robot planning for safe and efficient navigation in crowds. In 2016 IEEE/RSJ International Conference on
     Intelligent Robots and Systems (IROS), pages 3320–3326. IEEE, 2016.
[19] Pete Trautman, Jeremy Ma, Richard M Murray, and Andreas Krause. Robot navigation in dense human crowds:
     Statistical models and experimental studies of human–robot cooperation. The International Journal of Robotics
     Research, 34(3):335–356, 2015.
[20] Christoforos I Mavrogiannis and Ross A Knepper. Multi-agent path topology in support of socially competent
     navigation planning. The International Journal of Robotics Research, 38(2-3):338–356, 2019.
[21] Christoforos I Mavrogiannis and Ross A Knepper. Multi-agent trajectory prediction and generation with topologi-
     cal invariants enforced by hamiltonian dynamics. In Algorithmic Foundations of Robotics XIII: Proceedings of the
     13th Workshop on the Algorithmic Foundations of Robotics 13, pages 744–761. Springer, 2020.
[22] Yu Fan Chen, Miao Liu, Michael Everett, and Jonathan P How. Decentralized non-communicating multiagent
     collision avoidance with deep reinforcement learning. In 2017 IEEE international conference on robotics and
     automation (ICRA), pages 285–292. IEEE, 2017.
[23] Michael Everett, Yu Fan Chen, and Jonathan P How. Motion planning among dynamic, decision-making agents
     with deep reinforcement learning. In 2018 IEEE/RSJ International Conference on Intelligent Robots and Systems
     (IROS), pages 3052–3059. IEEE, 2018.
[24] Lei Tai, Jingwei Zhang, Ming Liu, and Wolfram Burgard. Socially compliant navigation through raw depth inputs
     with generative adversarial imitation learning. In 2018 IEEE international conference on robotics and automation
     (ICRA), pages 1111–1117. IEEE, 2018.
[25] Changan Chen, Yuejiang Liu, Sven Kreiss, and Alexandre Alahi. Crowd-robot interaction: Crowd-aware robot
     navigation with attention-based deep reinforcement learning. In 2019 international conference on robotics and
     automation (ICRA), pages 6015–6022. IEEE, 2019.
[26] Xuesu Xiao, Tingnan Zhang, Krzysztof Marcin Choromanski, Tsang-Wei Edward Lee, Anthony Francis, Jake
     Varley, Stephen Tu, Sumeet Singh, Peng Xu, Fei Xia, Sven Mikael Persson, Dmitry Kalashnikov, Leila Takayama,
     Roy Frostig, Jie Tan, Carolina Parada, and Vikas Sindhwani. Learning model predictive controllers with real-time
     attention for real-world navigation. In Karen Liu, Dana Kulic, and Jeff Ichnowski, editors, Proceedings of The 6th
     Conference on Robot Learning, volume 205 of Proceedings of Machine Learning Research, pages 1708–1721.
     PMLR, 14–18 Dec 2023.
[27] Krzysztof Choromanski, Valerii Likhosherstov, David Dohan, Xingyou Song, Andreea Gane, Tamas Sarlos, Peter
     Hawkins, Jared Davis, Afroz Mohiuddin, Lukasz Kaiser, et al. Rethinking attention with performers. arXiv
     preprint arXiv:2009.14794, 2020.


                                                         10
Running Title for Header


[28] Yasushi Nakauchi and Reid Simmons. A social robot that stands in line. Autonomous Robots, 12:313–324, 2002.
[29] Santosh Balajee Banisetty, Scott Forer, Logan Yliniemi, Monica Nicolescu, and David Feil-Seifer. Socially aware
     navigation: A non-linear multi-objective optimization approach. ACM Transactions on Interactive Intelligent
     Systems (TiiS), 11(2):1–26, 2021.
[30] Santosh Balajee Banisetty, Vineeth Rajamohan, Fausto Vega, and David Feil-Seifer. A deep learning approach
     to multi-context socially-aware navigation. In 2021 30th IEEE International Conference on Robot & Human
     Interactive Communication (RO-MAN), pages 23–30, 2021.
[31] Adam Kendon. Conducting interaction: Patterns of behavior in focused encounters, volume 7. CUP Archive,
     1990.
[32] Marco Cristani, Loris Bazzani, Giulia Paggetti, Andrea Fossati, Diego Tosato, Alessio Del Bue, Gloria Menegaz,
     and Vittorio Murino. Social interaction discovery by statistical analysis of f-formations. In BMVC, volume 2,
     pages 10–5244, 2011.
[33] Francesco Setti, Chris Russell, Chiara Bassetti, and Marco Cristani. F-formation detection: Individuating
     free-standing conversational groups in images. PloS one, 10(5):e0123783, 2015.
[34] Hooman Hedayati, Annika Muehlbradt, Daniel J Szafir, and Sean Andrist. Reform: Recognizing f-formations
     for social robots. In 2020 IEEE/RSJ International Conference on Intelligent Robots and Systems (IROS), pages
     11181–11188. IEEE, 2020.
[35] Hooman Hedayati, Daniel Szafir, and Sean Andrist. Recognizing f-formations in the open world. In 2019 14th
     ACM/IEEE International Conference on Human-Robot Interaction (HRI), pages 558–559. IEEE, 2019.
[36] Angelique Taylor, Darren M Chan, and Laurel D Riek. Robot-centric perception of human groups. ACM
     Transactions on Human-Robot Interaction (THRI), 9(3):1–21, 2020.
[37] Viktor Schmuck and Oya Celiktutan. Rica: Robocentric indoor crowd analysis dataset. IMU, 127(74,234):31–172,
     2020.
[38] Viktor Schmuck and Oya Celiktutan. Growl: Group detection with link prediction. In 2021 16th IEEE International
     Conference on Automatic Face and Gesture Recognition (FG 2021), pages 1–8. IEEE, 2021.
[39] Viktor Schmuck and Oya Celiktutan. igrowl: Improved group detection with link prediction. IEEE Transactions
     on Biometrics, Behavior, and Identity Science, 2022.
[40] Steven Macenski, Tully Foote, Brian Gerkey, Chris Lalancette, and William Woodall. Robot operating system 2:
     Design, architecture, and uses in the wild. Science Robotics, 7(66):eabm6074, 2022.
[41] Steven Macenski, Francisco Martin, Ruffin White, and Jonatan Ginés Clavero. The marathon 2: A navigation
     system. In 2020 IEEE/RSJ International Conference on Intelligent Robots and Systems (IROS), 2020.
[42] Glenn Jocher, Ayush Chaurasia, and Jing Qiu. Ultralytics YOLO, January 2023.




                                                        11
