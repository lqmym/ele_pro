# **Human-Robot Proxemics: Physical and Psychological Distancing in Human-Robot Interaction** 

Jonathan Mumm 

Department of Computer Sciences University of Wisconsin–Madison 

1210 W. Dayton St., Madison, WI 53706, USA 

mumm@cs.wisc.edu 

## Bilge Mutlu 

Department of Computer Sciences University of Wisconsin–Madison 1210 W. Dayton St., Madison, WI 53706, USA 

bilge@cs.wisc.edu 

## **ABSTRACT** 

To seamlessly integrate into the human physical and social environment, robots must display appropriate proxemic behavior—that is, follow societal norms in establishing their physical and psychological distancing with people. Socialscientific theories suggest competing models of human proxemic behavior, but all conclude that individuals’ proxemic behavior is shaped by the proxemic behavior of others and the individual’s psychological closeness to them. The present study explores whether these models can also explain how people physically and psychologically distance themselves from robots and suggest guidelines for future design of proxemic behaviors for robots. In a controlled laboratory experiment, participants interacted with Wakamaru to perform two tasks that examined physical and psychological distancing of the participants. We manipulated the likeability (likeable/dislikeable) and gaze behavior (mutual gaze/averted gaze) of the robot. Our results on physical distancing showed that participants who disliked the robot compensated for the increase in the robot’s gaze by maintaining a greater physical distance from the robot, while participants who liked the robot did not differ in their distancing from the robot across gaze conditions. The results on psychological distancing suggest that those who disliked the robot also disclosed less to the robot. Our results offer guidelines for the design of appropriate proxemic behaviors for robots so as to facilitate effective human-robot interaction. 

## **Categories and Subject Descriptors** 

H.1.2 [ **Models and Principles** ]: User/Machine Systems – _human factors._ H.5.2 [ **Information Interfaces and Presentation** ]: User Interfaces – _evaluation/methodology, user-centered design_ . 

## **General Terms** 

Design, Experimentation, Human Factors. 

## **Keywords** 

Human-robot interaction, humanlike robots, proxemics, distancing, gaze, proximity, disclosure, Wakamaru. 

Permission to make digital or hard copies of all or part of this work for personal or classroom use is granted without fee provided that copies are not made or distributed for profit or commercial advantage and that copies bear this notice and the full citation on the first page. To copy otherwise, or republish, to post on servers or to redistribute to lists, requires prior specific permission and/or a fee. _HRI’11_ , March 6–9, 2011, Lausanne, Switzerland. Copyright 2011 ACM  978-1-4503-0561-7/11/03...$10.00. 



**Figure 1. The robot maintaining mutual gaze (left) and avoiding gaze (right) with a participant.** 

## **1. INTRODUCTION** 

Robots promise widespread integration into the human social and physical environment in such domains as healthcare, education, and public services. A key consideration for the design of such robots is _proxemics_ —physical and psychological distancing from others [11]. People might perceive robots that do not show appropriate distancing behavior as threatening and disruptive to their social environments and work practices [20]. On the other hand, carefully designed proxemic behaviors in robots might foster closer human-robot relationships and enable widespread acceptance of robots, contributing to their seamless integration into society. 

The key to designing proxemic behaviors that follow societal norms into robots is to first gain an understanding of how people distance themselves from others, particularly the cues that help individuals maintain appropriate social distances and the social and cognitive outcomes of interpersonal distancing. Research in human communication has extensively studied human proxemic behavior and developed a number of models that integrate proxemic cues and predict how these cues might affect human communication [3,9,10,11,16,21]. These models have formulated physical and psychological distancing in terms of the amount of mutual gaze, physical proximity, initial attraction, and other interpersonal factors such as the topic of a conversation, the amount of smiling, and gender, age, and ethnic configuration of the individuals [11,13]. Four prominent models— _compensation_ [3], _reciprocity_ [10,14], _attraction-mediation_ [9,16], and _attraction-transformation_ [21]—offer competing predictions on how individuals respond to attempts by others to change distancing. 

While a small number of studies in human-robot interaction have explored physical distancing [22,24], we lack a comprehensive model of how people distance themselves from robots and the role of verbal and nonverbal cues in this process. In this paper, we 

331 

investigate which of the four prominent models of interpersonal distancing (illustrated in Figure 2) might best explain humanrobot proxemics and suggest guidelines for the design of robots that effectively use verbal and nonverbal cues to establish closer relationships with people. 

The next section introduces these models, reviews related work in human-computer interaction and human-robot interaction research, and presents our hypotheses. In the remainder of the paper, we describe our methodology, present our results, and discuss the implications of our findings for the design of robot proxemic behavior. 

## **2. BACKGROUND** 

Anthropologists, sociologists, and psychologists have extensively studied human proxemic behavior—physical and psychological interpersonal distancing—since the 1920s. Bogardus [7] observed that people maintained certain “social distances” from members of other ethnic groups. Moreno [17,18] formulated that the distance between groups depended on the amount of attraction between the groups. Hall [11] further detailed these observations and described the different distances individuals maintained between themselves, the factors that affected interpersonal distancing, and the differences in distancing behavior across cultures. These initial descriptions of proxemic behavior led to the development of a number of theoretical models that have attempted to explain interpersonal distancing. In this section, we describe four such models (also illustrated in Figure 2), discuss the foundations and predictions of each model, and provide an overview of prior work on proxemics in human-computer interaction and human-robot interaction research. 

### _The Compensation (or Equilibrium) Model_ 

Argyle and Dean [3] developed a model of interpersonal distancing that suggested an _equilibrium_ in the distance between two individuals. Based on this model, when individuals increase their closeness (or decrease distance) with their partners, their partners _compensate_ for this increase by decreasing closeness with them. This model formulated distancing in terms of eye contact, physical proximity, intimacy of topic, the amount of smiling, and so on and argued that compensation could manifest itself in any of these components. For instance, the equilibrium models suggests that if an individual maintains a high amount of eye contact, her partner might compensate for this increase in closeness by decreasing her amount of gaze or by physically distancing herself further from her partner. To illustrate the equilibrium model, Argyle and Dean [3] conducted an experiment in which they manipulated a confederate’s distance from the participants. Their results showed for all gender combinations a compensatory effect; participants maintained less eye contact when their proximity to the experimenter increased. 

### _The Reciprocity Model_ 

The first model, suggested by clinical-psychological research on disclosure processes, focused on psychological distancing and how interpersonal distancing affects how much people disclose with each other. This second model suggests that, in dyadic interaction, when one increases closeness (or decreases distancing), the other _reciprocates_ and increases closeness to the other person [10,14]. Jourard and Friedman [14] observed a linear increase in participants’ self-disclosure when the experimenter increased disclosure by means of verbal disclosure touching. 



<!-- Start of picture text -->
A Reciprocity A Compensation<br>8 & 8 &<br>& Ss 5 oN<br>B Ss B 1% NG<br>3i<br>22<br>W Net other distance 4 W Net other distance 4<br>Attraction Attraction<br>A Mediation Transformation<br>A S<br>8 Likeablei  other g FYSs,<br>g g vy<br>55<br>3S| unlikeable other 33 Me,Me,<br>W Net other distance & W Net other distance 4<br>‘A= Approach | W= Withdrawal<br><!-- End of picture text -->

**Figure 2. The four models of interpersonal distancing (adapted from Kaplan et al. [15]).** 

A critical review of the compensation and reciprocity models shows that these two models originate from distinct theoretical orientations and predict incompatible outcomes [9]. The compensation model has its origins in research on nonverbal communication that examines such cues as eye contact, body orientation, and posture to study social processes. The reciprocity model stems from research on the verbal aspects of interpersonal communication such as speech fluency, latency, and breadth and depth of disclosure. These distinct theoretical orientations and incompatible predictions have led researchers to develop models that bridge these competing explanations of distancing behavior. The most prominent two such models are the _attraction-mediation_ and _attraction-transformation_ . 

### _The Attraction-Mediation Model_ 

Firestone [9] and Kaplan [16] argue that the level of _attraction_ between the individuals (can also be formulated as liking, closeness, or rapport) at the onset of the interaction determines the distancing behavior. The model suggests that individuals with high levels of attraction between them will maintain high levels of closeness independent from changes in their partners’ distancing. Individuals with low levels of attraction, however, will maintain low levels of closeness regardless of changes in their partners’ distancing behavior. 

### _The Attraction-Transformation Model_ 

A fourth model, developed by Patterson [21], incorporated the reciprocity and compensation models and suggested that the level of attraction between individuals at the onset of the interaction affects whether individuals compensate or reciprocate. This model suggests that if two individuals initiate interaction at a positive footing that increases mutual attraction, an attempt by one of the individuals to increase closeness will be reciprocated by the other individual. On the other hand, the other individual will 

332 

compensate for the attempt, if two individuals have a low level of initial mutual attraction. 

Kaplan and his colleagues [15] compared these four models and found that the reciprocity model best predicted how much participants verbally disclosed to the experimenter and the attraction-transformation model explained how much participants’ maintained eye contact with the experimenter. More specifically, when the confederate disclosed more information about herself, the participant reciprocated, both liked and disliked confederates, by disclosing more information about herself. Participants’ nonverbal behavior showed a different pattern; they _reciprocated_ the liked confederate’s disclosure by increasing the amount of gaze and _compensated_ for the disliked confederate’s attempt for increasing closeness by reducing it. 

_Other Factors that Affect Interpersonal Distancing_ 

While the four models we present here consider two main effects on distancing behavior, increased closeness by the other party (by means of increased gaze, proximity, disclosure, etc.) and interpersonal attraction or liking, research in proxemics suggests that interpersonal distancing is also affected by such factors as cultural background [11], ethnic group [6], gender [2,6,23], age [6], physical attractiveness [15], and body orientation [4,13]. Hall [11] observed significant differences in distancing behaviors across cultures. For instance, an acceptable distance between individuals in the Middle East might be unacceptable and anxiety arousing for Northern Europeans. Baxter [6] found in a study he conducted in the United States significant differences among three ethnic groups in physical distancing behavior. A number of studies revealed significant differences in distancing behavior between men and women. Overall, women maintain less physical distance between themselves and others [1,2] and tolerate and more favorably react to gaze cues [23] than men do. Finally, people maintain greater distances between themselves and others when they are facing the front of another person than when they are facing the back [4,13]. While we expect these factors to have a significant effect on how people distance themselves from robots, the present work does not consider them. 

_Studies of Distancing in Human-Computer Interaction_ 

Only a small number of studies have explored proxemics behavior in human-computer interaction. In the most notable of such studies, Bailenson and his colleagues [5] studied physical distancing between participants and a virtual agent in an immersive virtual environment. They manipulated the agent’s “realism” incrementally from an inanimate cylinder to an agent that maintained mutual gaze with the participants. Their results showed that participants maintained more distance from the agent than from the inanimate cylinder. They also found that female participants maintained more space between themselves and the agent that maintained mutual gaze them than between themselves and the agent that did not maintain mutual gaze, showing a compensatory effect of gaze on distancing. Their results showed no differences in male participants’ distancing behavior across different levels of realism. 

_Studies of Distancing in Human-Robot Interaction_ 

A small but promising number of studies in human-robot interaction have explored proxemic behavior. Walters and his colleagues [24] studied whether participants conformed to the proxemic zones that Hall [11] identified for human social interaction (close intimate, intimate, personal, social, and public zones). Their results showed that 60% of their participants 

conformed to these zones, while 40% of them stood too close to the robot, suggesting that they did not perceive the robot as a social actor. They also found that participants’ personality affected their distance from the robot; those who were more proactive maintained a larger distance between themselves and the robot. Takayama and Pantofaru [22] studied how a robot’s gaze behavior and participant characteristics affected how comfortable participants rated the distance the robot maintained with them. Their results showed an interaction between participant gender and the effect of robot’s gaze in participants’ distance from the robot. Females were comfortable with a larger distance when the robot looked toward their faces then they were when the robot looked toward their legs, while males rated a smaller distance as comfortable when the robot looked toward their faces then they did when it looked at their legs. They also found that participants who had prior experience with robots and those who owned pets were more comfortable with smaller distances than others. 

While these studies show promising evidence that people express proxemic preferences when they are interacting with robots, a comprehensive theoretical model of physical and psychological distancing is needed to guide the design of proxemic behaviors for robots. 

## **2.1 Hypotheses** 

We formed a number of hypotheses for human-robot proxemics based on the models we presented earlier and findings from human-computer and human-robot interaction studies. 

**Hypothesis 1.** Following the _compensation_ model, derived from nonverbal research, participants will maintain a greater distance with the robot when the robot maintains eye contact with them than they do when it avoids gaze. 

**Hypothesis 2.** Following the _attraction-transformation_ model, which has been proposed as a bridge to explain verbal and nonverbal cues, how much participants like the robot will affect their distancing behavior with the robot; they will maintain a greater distance with the disliked robot when the robot maintains eye contact with them than they do when it avoids gaze, while maintaining a smaller distance with the liked robot when the robot maintains eye contact with them than they do when it avoids gaze. 

**Hypothesis 3.** Following the _compensation_ model participants will disclose less to the robot when the robot maintains eye contact with them than they do when it avoids gaze. 

In the next section, we describe a controlled laboratory experiment in which we seek to evaluate these competing models in a human-robot interaction scenario. 

## **3. METHOD** 

We conducted a laboratory experiment to explore which of the four models of interpersonal distancing best explains proxemic behavior in human-robot interaction.  Experimental design, procedure, measurement, and participant information for the experiment are discussed hereafter. 

## **3.1 Experimental Design** 

We conducted a two-by-two, between-participants study in which we manipulated Wakamaru’s _likeability_ and _gaze behavior_ and measured how these manipulations might affect how much _physical_ and _psychological distance_ participants maintained with the robot. We introduced the manipulation for the _likeability_ of the robot prior to starting either task. At the beginning of the 

333 

experiment, the robot greeted the participant and gave a twentysecond verbal introduction of the task using a pre-recorded human voice. The manipulation involved changing which monologue was played during the introduction. In the _unlikeable_ condition, the robot’s monologue was rude, selfish, and urged the participant to not “fool around or waste time”. Conversely in the _likeable_ condition, the robot was kind, pleasant, and empathetic. A pilot study was conducted to develop and test the effectiveness of this manipulation prior to running the experiment. 

We also manipulated the _gaze behavior_ of the robot. In the “mutual gaze” condition, the robot _looked toward_ the participant as the participant moved around the room; the robot’s eyes appeared locked to the direction of the participant’s face (while the participant may or may not maintain eye contact with the robot). Alternatively, in the “averted gaze” condition, the robot _looked away_ from the participant, as the participant moved across the room; the robot’s head looked down and away from the direction of the participant. 

In the experiment, participants performed two tasks: the first to examine _physical distancing_ and the second to examine _psychological distancing_ .  Figure 3 illustrates the experimental setup for both tasks. 

_Physical Distancing Task —_ Following the introduction of the likeability manipulation, participants were instructed to begin the _physical distancing task_ (shown in Figure 3). This task, an adaptation of the task Bailenson and his colleagues [5] used to study distancing in immersive virtual environments, measured the “personal space” that participants place between themselves and the robot as they approach it. The task involved the following: 

The experiment software showed participants a number from one to ten and asked them to retrieve the word that corresponded to this number from a piece of paper that we placed at the back of the robot. Participants approached the robot to identify the word and returned to their original location to type it in into the computer. After they entered the word, the software displayed another number and asked them to retrieve the word that corresponded this new number from the back of the robot. We repeated this process five times. 

_Psychological Distancing Task —_ The second task involved the robot interviewing participants and measured the amount of information that the participants were willing to disclose to the robot. The task involved the following: 

Near the end of the experiment, participants were told by the computer that the robot wanted to ask them some personal questions in order to get to know them better. Participants sat at a computer screen while the robot asked them 17 personal questions (i.e., “How often do you lose your temper?,” “Have you ever stolen anything?,” “Have you ever cheated on a romantic partner?”). When the robot asked each question, five multiplechoice answers, which the participant could select, appeared on the screen. Four of the five answers were designed to cover the possible range of responses for that particular question and the fifth answer was “I do not feel comfortable sharing this information with the robot.” 

## **3.2 Experimental Procedure** 

The experiment was conducted in a closed room with controlled lighting and no outside distraction. Only the robot and one participant were present in the room throughout duration of the experiment. Participants were brought in to the experiment room 



<!-- Start of picture text -->
Physical Distancing Task Phsychological Distancing Task<br>Wakamaru Wakamary<br>Mutual”Gaze , xAverted ik| Nverted<br>, Gaze ‘ Gaze<br>“ ‘, ‘Mutual ‘<br>x Gaze ‘<br>4<br>Portcjpant Compurer | Compurer QR<br>Desk 0 Desk o<br>WANS)<br>Participant<br><!-- End of picture text -->

**Figure 3. In the physical distancing task, participants walked behind the robot to read a word from the list on its back.  In the psychological distancing task, participants sat at a computer desk while the robot asked them seventeen personal questions.** 

and were asked to sit at a table with a computer screen, keyboard, and mouse. We then gave participants a brief description of what they would be asked to do in the experiment and then asked them to review and sign a consent form. The experimenter told the participants that they were going to play a game with the robot. After consenting, participants were asked to direct their attention to the computer screen, which provided the instructions for the remainder of the experiment. The experimenter then told participants that they could press the start button on the screen after he left the room. Upon pressing start, the robot began introducing itself. Following the introduction, the robot told participants to read the instructions on the computer screen for the _physical distancing task_ . After indicating that they understood the instructions, the computer lead participants through the physical distancing task. Upon completing the physical distancing task, participants answered the questionnaire and then were asked to perform the _psychological distancing task_ . 

To ensure consistency across participants and to avoid human error, the robot’s gaze behavior was controlled autonomously using real-time video processing. A high definition camera located behind the robot sent video frames to a server in which we processed and extracted the participant’s position in the room. Using this position, we calculated the appropriate angle for the robot’s gaze and sent updates to the robot to adjust its gaze at an approximate rate of 30 times per second. 

Following the final task, the researcher re-entered the room and debriefed participants on the purpose of the experiment. The total experiment time was approximately 12 minutes. Participants were paid $5 for their participation. 

## **3.3 Measurement** 

Our experiment involved two independent manipulated variables, (1) _likeability_ of the robot, and (2) _gaze behavior_ of the robot. Both independent variables were manipulated betweenparticipants. The dependent variables involved _objective_ measurements for evaluating _physical_ and _psychological distancing_ and _subjective_ measurements for checking whether our manipulations were effective. 

334 

_Physical Distance —_ Our physical distance measure captured the amount of personal space that the participants placed between themselves and the robot as they approached it during the _physical distancing task_ . Following previous studies in proxemics [12], we used the _minimum distance_ between the participant and the robot for this measure. As pointed out by Bailenson and his colleagues [5], minimum distance is preferred over average distance for two reasons: (1) minimum distance is a more accurate measure of how close participants were willing to get and (2) participants spend an unequal amount of time at specific distances due to the nature of the task, which would lead to inconsistent results when calculating the average distance. 

Physical distancing data was gathered using a high-definition camera mounted in the ceiling for capturing videos. The camera was positioned at a right angle directly over the head of the robot. Videos were post-processed using motion capture to calculate the minimum distance between the mid-point of the robot and the mid-point of the participant. 

To calculate relative distance between the participant and the robot, in each frame of the video we needed to locate, (1) the absolute position of the robot and, (2) the absolute position of the participant. First, the absolute position of the robot was located manually by examining the frame and selecting the robot’s midpoint coordinate. Because both the robot and camera were stationary, this only had to be done once and was consistent throughout all videos. Second, the mid-point of the participant was located by finding the _difference image_ between each frame in the video and the base background frame (the frame of just the room with no participant in it). The difference image is a representation of the movement in a given frame. After getting the difference image, we apply erosion and threshold filters to eliminate any noise resulting from the video. We also “block out” the robot so that the movement of the robot’s head would not be a part of the difference image. After these filters are applied, the result is a binary image, where white pixels represent movement and black pixels represent no movement. Because the experiment took place in an isolated room with controlled lighting, we can conclude that any movement in the resulting image is solely that of the participant. We then calculate the mid-point of all the white pixels in the image, and the result is the absolute position of the participant. Now having both the position of the robot and the participant, we calculate the relative distance between the two in each frame. We calculated distance at a rate of ten times per second. 

Given that people distance themselves differently depending on whether they are in front of or behind the other person [4,13], we determined both _back minimum distance_ and _front minimum distance_ . We achieved this calculation by evaluating which side the mid-point of the participant lied on relative to the mid-point of the robot. Each participant approached the robot five times, and thus a total of ten measures for each participant were examined— five front distances and five back distances. 

Finally, because distance data was calculated using digital video, pixels were the unit of measurement we initially used. We then converted pixels to centimeters by approximating the real-world size of a pixel in our video. However, it should be noted that these conversions are only approximations and should not be considered to be exact real-world distances. 

_Psychological Distance —_ Our psychological distance measure captured the amount of personal information that participants disclosed to the robot during the _psychological distancing task_ . The robot asked participants 17 personal questions. The experiment software provided participants with the option to decline responding to the questions that they felt uncomfortable answering. The number of questions that the participants did answer was used as the measure of psychological distancing from the robot. 

_Manipulation Checks —_ Our experiment manipulated the robot’s _likeability_ and _gaze behavior_ . Following the _physical distancing task_ we asked participants to answer a post-experiment questionnaire, which primarily served to check that our manipulations were effective and to gather demographic information. We used seven-point rating scales anchored by “Strongly Disagree” and “Strongly Agree” for all subjective questionnaire items. To assess whether the _likeability_ manipulation was effective, the questionnaire included the Interpersonal Judgment Scale [8] adapted for the robot, which measures interpersonal social attraction. We asked participants how much the robot maintained eye contact with them as they approached it in order to assess whether the gaze manipulation was effective. 

## **3.4 Participation** 

A total of 60 participants (30 males and 30 females) took part in the experiment. All participants were native English speakers and were recruited on the University of Wisconsin–Madison campus. The ages of the participants varied between 18 and 67 ( _M_ = 24.4, _SD_ = 10.5). The computer use among participants was very high ( _M_ = 6.8, _SD_ = 0.54) on a scale from one to seven. Using the same scale, their video game use was moderate ( _M_ = 4.03, _SD_ = 1.76) and their familiarity with robots was relatively low ( _M_ = 3.0, _SD_ = 1.81). Of the 60 participants, 42 reported that they interacted with pets on a regular basis. 

## **4. RESULTS** 

Our analysis of the data started with manipulation checks for the likability of the robot and the robot’s gaze behavior using analysis of variance (ANOVA). Results confirmed that the likability manipulation had a significant effect on how much participants liked the robot, _F_ (1,58) = 7.28, _p_ < .01. Participants also rated how much the robot maintained eye contact with them significantly more in the mutual gaze condition than they did in the averted gaze condition, _F_ (1,58) = 157.40, _p_ < .001, confirming that our gaze manipulation was also successful. 

Before analyzing our results, we first look at our measurements in the context of each of the four models of interpersonal distancing: 

The _reciprocity model_ predicts that people meet _increased_ closeness by _increasing_ closeness with them. For physical distancing to follow this model, increased gaze from the robot should lead to a decrease in the physical distance participants place between themselves and the robot. For this model to predict participants’ psychological distancing, increased gaze from the robot should lead to an increase in self-disclosure from participants. 

The _compensatory model_ predicts that people meet _increased_ closeness by others by _decreasing_ closeness with them. This model’s prediction for physical distancing would suggest that increased gaze from the robot should lead to an increase in physical distance between participants and the robot. For 

335 



<!-- Start of picture text -->
Averted Gaze Mutual Gaze<br>2o<br>8<br>==<br>5<br>2 PR eS Pe ss<br>Population | Unlikeable @ Likeable @ rover |<br><!-- End of picture text -->

**Figure 4. All position data collected from participants in the physical distancing task in each of the four conditions.** 

psychological distancing to follow this model, increased gaze from the robot should lead to a decrease in self-disclosure from participants. 

The _attraction-mediation model_ predicts that people maintain less distance between themselves and a _likeable_ partner and more distance between themselves and a _dislikeable_ partner and, therefore, that increased closeness by others does not affect their distancing behavior. If participants’ physical distancing behavior followed this model, a likeable robot, regardless of gaze behavior, should lead to a decrease in personal space. For this model to explain participants’ psychological distancing, a likeable robot, regardless of gaze behavior, should lead to an increase in selfdisclosure from participants. 

Finally, the _attraction-transformation_ model predicts that people reciprocate an attempt to increase closeness by a _likeable_ partner and compensate for such an attempt by a _dislikeable_ partner. For participants’ physical distancing behavior to follow this model, increased gaze from a likeable robot should lead to a decrease in personal space and increased gaze from a dislikeable robot should 

lead to an increase in personal space. This model’s predictions for psychological distancing would suggest that increased gaze from a likeable robot should lead to an increase in self-disclosure and increased gaze from a dislikeable robot should lead to a decrease in self-disclosure. 

We analyzed our data to test which model best fits for both physical and psychological distancing. We analyzed physical distance using a mixed-effects repeated measures ANOVA using participant IDs, trial IDs, and approach orientations (front or back) as random effects and gaze and likeability conditions as fixed effects. We analyzed psychological distance using a fixedeffects ANOVA. Both analyses also included two measured independent variables, participant gender and pet ownership, as fixed effects. 

_Physical Distance —_ In the physical distancing task, we asked participants to walk behind the robot as part of a game and used the actual distance participants placed between themselves and the robot when they approached it as the measure of physical distancing. The physical distance data included 600 total distance measurements: minimum front and back distances in each of the 5 trials for all 60 participants. Of the 600 measurements, 12 measurements were excluded from the analysis. In these trials, participants accidentally hit the “Back” button located on the side of the multimedia mouse attached to the experiment computer, which reset the experiment software and caused a loss of data. Figure 4 illustrates the data points collected from all 60 participants in the four unique experimental conditions. 

Our analysis showed that gaze behavior had a significant effect on physical distance (shown in Figure 5a). When the robot increased its amount of gaze (the “mutual gaze” condition), participants significantly increased the distance they placed between themselves and the robot, _F_ (1,584) = 13.66, _p_ < .001. Our analysis also found a significant interaction between likeability and gaze behavior, _F_ (2,584) = 7.95, _p_ < .01. Participants who disliked the robot distanced themselves significantly further when the robot increased its amount of gaze, a compensatory effect, _F_ (1,584) = 20.75, _p_ < .001. However, participants who liked the robot did _not_ change how they distanced themselves as the robot increased its gaze, _F_ (1,584) = 0.41, _p_ = ns. This result best fits the _attractiontransformation_ model. We discuss this result further in the Discussion section. 



<!-- Start of picture text -->
p=ns p<0.01*<br>p<0.01* p=ns p<0.07<br>a 120 120 20. Populati<br>2E sco aE to ©8 niteopulation<br>Py8 7Py opS HB ticcavie<br>aas #0© aa8s 20 Be23“DOS88 wo [JBB  Fematesves<br>7; 40 w 40 24<br>2 2 S38<br>@ @ o~ §<br>D2 > 20 S<br>xaLLocaZ<br>0o °<br>Averted Mutual Averted Mutual Unlikeable Likeable<br>Gaze Gaze Gaze Gaze<br>(a) (b) (c)<br><!-- End of picture text -->

**Figure 5. Results on physical and psychological distance: (a) the interaction between gaze behavior and likeability on physical distance, (b) the interaction between gaze behavior and participant gender on physical distance, and (c) the effect of likeability on psychological distance.** 

336 

Our analysis showed a main effect of gender on physical distancing (shown in Figure 5b). Males distanced themselves significantly further than females, _F_ (1,586) = 6.87, _p_ < .01. Our analysis also found a significant interaction between gaze behavior and participant gender. Consistent with prior work that suggests that females tend to tolerate and react more favorable to gaze than males [23], our analysis shows that females did _not_ change how they distanced themselves as the robot increased its gaze, _F_ (1,584) = 0.46, _p_ = ns. Males, however, distanced themselves significantly further when the robot increased its amount of gaze, _F_ (1,584) = 28.16, _p_ < .01. 

Our analysis showed a main effect of pet ownership on physical distancing. Pet owners distanced themselves significantly further than non-pet owners, _F_ (1,586) = 8.13, _p_ < .01. Our analysis also found a significant triple interaction between pet ownership, gaze behavior, and likeability, _F_ (3,580) = 4.30, _p_ < .04. Space constraints do not permit extended discussion on this analysis. 

Consistent with past distancing research [4,12], our analysis showed that participants distanced themselves differently depending on whether they were in front of or behind the robot. Participants distanced themselves significantly further from the robot when they were in front of it compared to when they were behind it, _F_ (1,292) = 474.80, _p_ < .001. 

_Psychological Distance —_ In the psychological distance task, the robot asked participants 17 personal questions. We provided participants with the option to answer or skip the question if they did not feel comfortable sharing that information with the robot. Psychological distance, a measure of self-disclosure, is the number of questions participants were willing to answer. 

Our analysis showed a marginal main-effect of robot _likeability_ on psychological distance (shown in Figure 5c). Participants disclosed marginally more information with a likeable robot compared to an unlikeable robot, _F_ (1,58) = 3.45, _p_ < .07. Our analysis further showed that gaze behavior of the robot had no effect on psychological distance, _F_ (1,58) = 0.36, _p_ = ns. No other significant interactions were found. This result suggests that the _attraction-mediation_ model best explains human-robot psychological distancing. We discuss this result further in the Discussion section. 

## **5. DISCUSSION** 

Our results on physical distancing showed strong support for our first hypothesis; participants maintained a greater distance with the robot when it established mutual gaze with them, following the _compensation_ model of interpersonal distancing. However, our results also showed partial support for the competing _attraction-transformation_ model; participants’ compensatory distancing behavior was affected by how much they liked the robot. Specifically, participants compensated for increased closeness by a robot they disliked by maintaining a greater distance with the robot. On the other hand, increased closeness by a robot they liked did not affect their distancing behavior. Results on psychological distancing did not confirm our hypothesis, instead providing partial support for the _attraction-mediation_ model. Participants disclosed more to the robot they liked than they did to the disliked robot, while the increased closeness by the robot did not affect their disclosure. These two models for physical and psychological human-robot distancing are represented in Figure 6. 



<!-- Start of picture text -->
2<br>28se go25 —_————Likeable,<br>58 byhe 23 |<br>3 Ge 88<br>BS 2B<br>55 likeable 3G<br>43 |— sO Unlikeabl<br>gt zB =<br>3a<br>z<br>2<br>Net robot distance Net robot distance<br>(Gaze) (Gaze)<br><!-- End of picture text -->

**Figure 6. Models of human-robot distancing. Participants who disliked the robot compensated for increased gaze by distancing themselves further from it, while those who liked the robot were not affected by increased gaze (left). Participants who liked the robot disclosed more with the robot than participants who disliked the robot (right).** 

Our analysis also showed that participants’ gender and pet ownership affected their distancing behavior. Overall, men maintained a greater distance from the robot than women did. They also compensated for increased closeness by the robot by increasing their distance, while increased gaze by the robot did not affect the women’s distancing from the robot, consistently with the finding that women tolerate and react more positively toward gaze cues [23]. Pet owners also maintained an overall greater distance from the robot than others did, following the finding that pet owners might be more sensitive to social cues presented by robots [19]. 

_Design Implications_ — Our findings offer three significant implications for the design of proxemic behavior for robots. First, robots need to be designed to initially establish a certain level of likeability or rapport with people before seeking physical and psychological closeness with them. Failure to do so might cause people to physically distance themselves from robots, avoid disclosing personal information, or ceasing to interact with the robot altogether. Second, robots that are designed to function in situations that do not allow them to establish rapport with people (e.g., public spaces) need to be mindful of how they employ cues that might increase closeness in their interactions with people. Under low levels of rapport, people might compensate for the robot’s attempts to increase closeness by withdrawing themselves from it. Finally, robots need to be designed to consider individual characteristics—such as gender and pet ownership—when they establish their distancing with people. For instance, seeking to increase closeness by maintaining more eye contact with both genders equally might cause males to compensate for this increase and distance themselves from the robot. 

_Limitations —_ The results presented here have a number of limitations. First, Wakamaru’s design might have affected participants’ perceptions of its gaze cues and likability. While our manipulation checks showed strong effects of the gaze and likability manipulations, that the robot does not have articulate eyes and its nonthreatening design in terms of size and physical features might have prevented even stronger effects. Second, because we focused on understanding people’s distancing behavior with robots and how robot gaze and likability affected this behavior, we limited the robot’s behaviors to speech and gaze. Therefore, we do not know the generalizability of our results to situations in which robots use a wider range of behavioral cues. Lastly, we used gaze cues to manipulate the robot’s distancing from people, while alternative behaviors exist such as increasing 

337 

or decreasing physical proximity. We plan to conduct future studies that explore how a mobile robot that adjusts its physical proximity might affect people’s distancing from it. 

## **6. CONCLUSION** 

Robots must be designed to follow societal norms of physical and psychological distancing in order to seamlessly integrate them into the human physical and psychological environment. People might perceive robots that do not follow these norms as disruptive and threatening and, eventually, consider them as obstacles rather than assets. On the other hand, establishing and maintaining appropriate physical and psychological distances might allow robots to offer smoother and more comfortable interactions. 

In this paper, we explored whether existing models of proxemics might explain how people physically and psychologically distance themselves from robots and suggest guidelines for the design of proxemic behaviors for robots. In a laboratory experiment with 60 participants, we evaluated how manipulations in the likeability of the robot and gaze behavior affected participants’ physical distance from the robot and disclosure of personal information. Our results showed that participants who disliked the robot compensated for the increase in the robot’s gaze by maintaining a greater physical distance from the robot, while participants who liked the robot did not differ in their distancing from the robot across gaze conditions. We also found that participants who disliked the robot disclosed less personal information to the robot. 

These results provide us with a comprehensive theoretical model of human-robot proxemics that will inform the design of proxemic behaviors for robots. However, further work is required to understand to what extent these results generalize to other situations, behavioral cues, and robot designs. 

## **Acknowledgements** 

The National Science Foundation Award IIS-1017952 and an equipment loan from Mitsubishi Heavy Industries supported this research. We would like to thank Jeremy Bailenson and Sara Kiesler for providing us with valuable feedback on the early stages of this project. 

## **References** 

- [1] Adler, L.L. and Iverson, M.A. 1974. Interpersonal distance as a function of task difficulty, praise, status orientation, and sex of partner. _Perceptual and Motor Skills_ , 39, 2, 683-692. 

- [2] Aiello, J.R. 1977. A further look at equilibrium theory: Visual interaction as a function of interpersonal distance. _Journal of Nonverbal Behavior_ , 1, 2, 122-140 

- [3] Argyle, M. and Dean, J. 1965. Eye-contact, distance and affiliation. _Sociometry_ , 28, 3, 289-304. 

- [4] Ashton, N.L. and Shaw, M.E. 1980. Affective reactions to interpersonal distances by friends and strangers. _Bulletin of the Psychonomic Society_ , 15, 5, 306-308. 

- [5] Bailenson, J.N., Blascovich, J., Beall, A.C., and Loomis, J.M. 2001. Equilibrium theory revisited: Mutual gaze and personal space in virtual environments. _Presence_ , 10, 6, 583596. 

- [6] Baxter, J.C. 1970. Interpersonal spacing in natural settings. _Sociometry_ , 33, 4, 444-456. 

- [7] Bogardus, E.S. 1925. Social distance and its origins. _Journal of Applied Sociology_ , 9, 216-226. 

- [8] Byrne, D. 1971. _The Attraction Paradigm_ . Academic Press, New York. 

- [9] Firestone, I. 1977. Reconciling verbal and nonverbal models of dyadic communication. _Environmental Psychology and Nonverbal Behavior_ , 2, 1, 30-42. 

- [10] Gouldner, A. 1960. The norm of reciprocity: A preliminary statement. _American Sociological Review_ , 25, 2, 161-178. 

- [11] Hall, E.T. 1966. _The Hidden Dimension_ . Doubleday, Garden City, NY. 

- [12] Hayduk, W. 1983. Personal space: Where we now stand. _Psychological bulletin_ , 94, 2, 293-335. 

- [13] Hayduk, W. 1981. The shape of personal space: An experimental investigation. _Canadian Journal of Behavioural Science_ , 13, 1, 87-93. 

- [14] Jourard, S.M. and Friedman, R. 1970. Experimenter-subject “distance” and self-disclosure. _Journal of Personality and Social Psychology,_ 15, 3, 278-282. 

- [15] Kaplan, K.J., Firestone, I.J., Klein, K.W., and Sodikoff, C. 1983. Distancing in dyads: A comparison of four models. _Social Psychology Quarterly_ , 46, 2, 108-115. 

- [16] Kaplan, K. 1977. Structure and process in interpersonal “distancing”. _Journal of Nonverbal Behavior_ , 1, 2, 104-121. 

- [17] Moreno, J.L. 1947. Group psychotherapy: A symposium. _Journal of Nervous & Mental Disease_ , 105, 3, 331-332. 

- [18] Moreno, J.L. 1934. _Who Shall Survive? A New Approach to the Problem of Human Interrelations._ Beacon House, New York. 

- [19] Mutlu, B., Yamaoka, F., Kanda, T., Ishiguro, H., and Hagita, N. 2009. Nonverbal leakage in robots: Communication of intentions through seemingly unintentional behavior. In _Proceedings of the 4th ACM/IEEE International Conference on Human-Robot Interaction_ (San Diego, CA, March 11 - 13, 2009). HRI '09. ACM, New York, NY, USA, 69-76. DOI= 10.1145/1514095.1514110 

- [20] Mutlu, B. and Forlizzi, J. 2008. Robots in organizations: the role of workflow, social, and environmental factors in human-robot interaction. In _Proceedings of the 3rd ACM/IEEE International Conference on Human-Robot Interaction_ (Amsterdam, The Netherlands, March 12 - 11, 2008). HRI '08. ACM, New York, NY, USA, 287-294. DOI= 10.1145/1349822.1349860 

- [21] Patterson, M. 1976. An arousal model of interpersonal intimacy. _Psychological Review_ , 83, 3, 235-245. 

- [22] Takayama, L. and Pantofaru, C. 2009. Influences on proxemic behaviors in human-robot interaction. In _Proceedings of the 2009 IEEE/RSJ International Conference on Intelligent Robots and Systems_ (St. Louis, MO, October 10 - 15, 2009). IROS '09. IEEE, 5495-5502. DOI= 10.1109/IROS.2009.5354145 

- [23] Valentine, M.E. and Erlichman, H. 1979. Interpersonal gaze and helping behavior. _Journal of Social Psychology_ , 107, 2, 193-198. 

- [24] Walters, M.L., Dautenhahn, K., Te Boekhorst, R., Koay, K.L., Kaouri, C., Woods, S., Nehaniv, C., Lee, D., and Werry, I. 2005. The influence of subjects' personality traits on personal spatial zones in a human-robot interaction experiment. In _Proceedings of the 2005 IEEE International Workshop on Robots and Human Interactive Communication_ (Nashville, TN, August 13 - 15, 2005). ROMAN '05. IEEE, 347-352. DOI= 10.1109/ROMAN.2005.1513803 

338 

