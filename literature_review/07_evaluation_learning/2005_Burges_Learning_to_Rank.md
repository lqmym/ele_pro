                       Learning to Rank using Gradient Descent


Keywords: ranking, gradient descent, neural networks, probabilistic cost functions, internet search
Chris Burges                                                                                cburges@microsoft.com
Tal Shaked∗                                                                                   tal.shaked@gmail.com
Erin Renshaw                                                                                 erinren@microsoft.com
Microsoft Research, One Microsoft Way, Redmond, WA 98052-6399
Ari Lazier                                                                                     ariel@microsoft.com
Matt Deeds                                                                                  madeeds@microsoft.com
Nicole Hamilton                                                                              nicham@microsoft.com
Greg Hullender                                                                             greghull@microsoft.com
Microsoft, One Microsoft Way, Redmond, WA 98052-6399



                      Abstract                                that maps to the reals (having the model evaluate on
    We investigate using gradient descent meth-               pairs would be prohibitively slow for many applica-
    ods for learning ranking functions; we pro-               tions). However (Herbrich et al., 2000) cast the rank-
    pose a simple probabilistic cost function, and            ing problem as an ordinal regression problem; rank
    we introduce RankNet, an implementation of                boundaries play a critical role during training, as they
    these ideas using a neural network to model               do for several other algorithms (Crammer & Singer,
    the underlying ranking function. We present               2002; Harrington, 2003). For our application, given
    test results on toy data and on data from a               that item A appears higher than item B in the out-
    commercial internet search engine.                        put list, the user concludes that the system ranks A
                                                              higher than, or equal to, B; no mapping to particular
                                                              rank values, and no rank boundaries, are needed; to
                                                              cast this as an ordinal regression problem is to solve an
1. Introduction
                                                              unnecessarily hard problem, and our approach avoids
Any system that presents results to a user, ordered           this extra step. We also propose a natural probabilis-
by a utility function that the user cares about, is per-      tic cost function on pairs of examples. Such an ap-
forming a ranking function. A common example is               proach is not specific to the underlying learning al-
the ranking of search results, for example from the           gorithm; we chose to explore these ideas using neural
Web or from an intranet; this is the task we will con-        networks, since they are flexible (e.g. two layer neural
sider in this paper. For this problem, the data con-          nets can approximate any bounded continuous func-
sists of a set of queries, and for each query, a set          tion (Mitchell, 1997)), and since they are often faster
of returned documents. In the training phase, some            in test phase than competing kernel methods (and test
query/document pairs are labeled for relevance (“ex-          speed is critical for this application); however our cost
cellent match”, “good match”, etc.). Only those doc-          function could equally well be applied to a variety of
uments returned for a given query are to be ranked            machine learning algorithms. For the neural net case,
against each other. Thus, rather than consisting of a         we show that backpropagation (LeCun et al., 1998) is
single set of objects to be ranked amongst each other,        easily extended to handle ordered pairs; we call the re-
the data is instead partitioned by query. In this pa-         sulting algorithm, together with the probabilistic cost
per we propose a new approach to this problem. Our            function we describe below, RankNet. We present re-
approach follows (Herbrich et al., 2000) in that we           sults on toy data and on data gathered from a com-
train on pairs of examples to learn a ranking function        mercial internet search engine. For the latter, the data
                                                              takes the form of 17,004 queries, and for each query,
Appearing in Proceedings of the 22 nd International Confer-   up to 1000 returned documents, namely the top docu-
ence on Machine Learning, Bonn, Germany, 2005. Copy-
right 2005 by the author(s)/owner(s).                             ∗
                                                                      Current affiliation: Google, Inc.
                                  Learning to Rank using Gradient Descent

ments returned by another, simple ranker. Thus each        (Harrington, 2003) has proposed a simple but very ef-
query generates up to 1000 feature vectors.                fective extension of PRank, which approximates find-
                                                           ing the Bayes point by averaging over PRank mod-
                                                           els. Therefore in this paper we will compare RankNet
Notation: we denote the number of relevance levels (or
                                                           with PRank, kernel PRank, large margin PRank, and
ranks) by N , the training sample size by m, and the
                                                           RankProp.
dimension of the data by d.
                                                           (Dekel et al., 2004) provide a very general framework
                                                           for ranking using directed graphs, where an arc from A
2. Previous Work
                                                           to B means that A is to be ranked higher than B (which
RankProp (Caruana et al., 1996) is also a neural net       here and below we write as A B B). This approach
ranking model. RankProp alternates between two             can represent arbitrary ranking functions, in particu-
phases: an MSE regression on the current target val-       lar, ones that are inconsistent - for example A B B,
ues, and an adjustment of the target values themselves     B B C, C B A. We adopt this more general view, and
to reflect the current ranking given by the net. The       note that for ranking algorithms that train on pairs,
end result is a mapping of the data to a large num-        all such sets of relations can be captured by specifying
ber of targets which reflect the desired ranking, which    a set of training pairs, which amounts to specifying the
performs better than just regressing to the original,      arcs in the graph. In addition, we introduce a prob-
scaled rank values. Rankprop has the advantage that        abilistic model, so that each training pair {A, B} has
it is trained on individual patterns rather than pairs;    associated posterior P (A B B). This is an important
however it is not known under what conditions it con-      feature of our approach, since ranking algorithms often
verges, and it does not give a probabilistic model.        model preferences, and the ascription of preferences is
                                                           a much more subjective process than the ascription of,
(Herbrich et al., 2000) cast the problem of learning to
                                                           say, classes. (Target probabilities could be measured,
rank as ordinal regression, that is, learning the map-
                                                           for example, by measuring multiple human preferences
ping of an input vector to a member of an ordered set
                                                           for each pair.) Finally, we use cost functions that are
of numerical ranks. They model ranks as intervals on
                                                           functions of the difference of the system’s outputs for
the real line, and consider loss functions that depend
                                                           each member of a pair of examples, which encapsulates
on pairs of examples and their target ranks. The po-
                                                           the observation that for any given pair, an arbitrary
sitions of the rank boundaries play a critical role in
                                                           offset can be added to the outputs without changing
the final ranking function. (Crammer & Singer, 2002)
                                                           the final ranking; again, the goal is to avoid unneces-
cast the problem in similar form and propose a ranker
                                                           sary learning.
based on the perceptron (’PRank’), which maps a fea-
ture vector x ∈ Rd to the reals with a learned w ∈ Rd      RankBoost (Freund et al., 2003) is another ranking al-
such that the output of the mapping function is just       gorithm that is trained on pairs, and which is closer in
w · x. PRank also learns the values of N increasing        spirit to our work since it attempts to solve the prefer-
thresholds1 br = 1, · · · , N and declares the rank of x   ence learning problem directly, rather than solving an
to be minr {w · x − br < 0}. PRank learns using one        ordinal regression problem. In (Freund et al., 2003),
example at a time, which is held as an advantage over      results are given using decision stumps as the weak
pair-based methods (e.g. (Freund et al., 2003)), since     learners. The cost is a function of the margin over
the latter must learn using O(m2 ) pairs rather than       reweighted examples. Since boosting can be viewed
m examples. However this is not the case in our ap-        as gradient descent (Mason et al., 2000), the question
plication; the number of pairs is much smaller than        naturally arises as to how combining RankBoost with
m2 , since documents are only compared to other doc-       our pair-wise differentiable cost function would com-
uments retrieved for the same query, and since many        pare. Due to space constraints we will describe this
feature vectors have the same assigned rank. We find       work elsewhere.
that for our task the memory usage is strongly dom-
inated by the feature vectors themselves. Although         3. A Probabilistic Ranking Cost
the linear version is an online algorithm2 , PRank has
been compared to batch ranking algorithms, and a
                                                              Function
quadratic kernel version was found to outperform all       We consider models where the learning algorithm is
such algorithms described in (Herbrich et al., 2000).      given a set of pairs of samples [A, B] in Rd , together
  1                                                        with target probabilities P̄AB that sample A is to be
    Actually the last threshold is pegged at infinity.
  2
    The general kernel version is not, since the support   ranked higher than sample B. This is a general for-
vectors must be saved.                                     mulation: the pairs of ranks need not be complete (in
                                           Learning to Rank using Gradient Descent

that taken together, they need not specify a complete           P = 0.5 and P = 1, and only at those points. For
ranking of the training data), or even consistent. We           example, if we specify that P (A B B) = 0.5 and that
consider models f : Rd 7→ R such that the rank order            P (B B C) = 0.5, then it follows that P (A B C) = 0.5;
of a set of test samples is specified by the real values        complete uncertainty propagates. Complete certainty
that f takes, specifically, f (x1 ) > f (x2 ) is taken to       (P = 0 or P = 1) propagates similarly. Finally con-
mean that the model asserts that x1 B x2 .                      fidence, or lack of confidence, builds as expected: for
                                                                0 < P < 0.5, then P̄ik < P , and for 0.5 < P < 1.0,
Denote the modeled posterior P (xi B xj ) by Pij , i, j =
                                                                then P̄ik > P (for example, if P (A B B) = 0.6, and
1, . . . , m, and let P̄ij be the desired target values for
                                                                P (B B C) = 0.6, then P (A B C) > 0.6). These con-
those posteriors. Define oi ≡ f (xi ) and oij ≡ f (xi ) −
                                                                siderations raise the following question: given the con-
f (xj ). We will use the cross entropy cost function
                                                                sistency requirements, how much freedom is there to
 Cij ≡ C(oij ) = −P̄ij log Pij − (1 − P̄ij ) log (1 − Pij )     choose the pairwise probabilities? We have the follow-
                                                        (1)     ing3
where the map from outputs to probabilities are mod-
eled using a logistic function (Baum & Wilczek, 1988)           Theorem: Given a sample set xi , i = 1, . . . , m
                                                                and any permutation Q of the consecutive integers
                                 eoij                           {1, 2, . . . , m}, suppose that an arbitrary target pos-
                      Pij ≡                               (2)
                               1 + eoij                         terior 0 ≤ P̄kj ≤ 1 is specified for every adjacent pair
Cij then becomes                                                k = Q(i), j = Q(i + 1), i = 1, . . . , m − 1. Denote the
                                                                set of such P̄ ’s, for a given choice of Q, a set of ’adja-
             Cij = −P̄ij oij + log(1 + eoij )             (3)   cency posteriors’. Then specifying any set of adjacency
                                                                posteriors is necessary and sufficient to uniquely iden-
Note that Cij asymptotes to a linear function; for              tify a target posterior 0 ≤ P̄ij ≤ 1 for every pair of
problems with noisy labels this is likely to be more ro-        samples xi , xj .
bust than a quadratic cost. Also, when P̄ij = 21 (when
no information is available as to the relative rank of          Proof: Sufficiency: suppose we are given a set of ad-
the two patterns), Cij becomes symmetric, with its              jacency posteriors. Without loss of generality we can
minimum at the origin. This gives us a principled way           relabel the samples such that the adjacency posteriors
of training on patterns that are desired to have the            may be written P̄i,i+1 , i = 1, . . . , m − 1. From Eq.
same rank; we will explore this below. We plot Cij as           (4), ō is just the log odds:
a function of oij in the left hand panel of Figure 1, for
the three values P̄ = {0, 0.5, 1}.                                                                 P̄ij
                                                                                    ōij = log                          (6)
                                                                                                 1 − P̄ij
3.1. Combining Probabilities
The above model puts consistency requirements on the            From its definition as a difference, any ōjk , j ≤ k,
                                                                                            Pk−1
P̄ij , in that we require that there exist ’ideal’ outputs      can be computed as            m=j ōm,m+1 . Eq. (4) then
ōi of the model such that                                      shows that the resulting probabilities indeed lie in
                                                                [0, 1]. Uniqueness can be seen as follows: for any i, j,
                                 eōij                          P̄ij can be computed in multiple ways, in that given
                      P̄ij ≡                              (4)
                               1 + eōij                        a set of previously computed posteriors P̄im1 , P̄m1 m2 ,
where ōij ≡ ōi − ōj . This consistency requirement           · · · , P̄mn j , then P̄ij can be computed by first com-
arises because if it is not met, then there will exist no       puting the corresponding ōkl ’s, adding them, and then
set of outputs of the model that give the desired pair-         using (4). However since ōkl = ōk − ōl , the intermedi-
wise probabilities. The consistency condition leads to          ate terms cancel, leaving just ōij , and the resulting P̄ij
constraints on possible choices of the P̄ ’s. For exam-         is unique. Necessity: if a target posterior is specified
ple, given P̄ij and P̄jk , Eq. (4) gives                        for every pair of samples, then by definition for any Q,
                                                                the adjacency posteriors are specified, since the adja-
                                P̄ij P̄jk                       cency posteriors are a subset of the set of all pairwise
            P̄ik =                                        (5)   posteriors. 
                     1 + 2P̄ij P̄jk − P̄ij − P̄jk
                                                                   3
This is plotted in the right hand panel of Figure 1,                 A similar argument can be found in (Refregier & Val-
                                                                let, 1991); however there the intent was to uncover under-
for the case P̄ij = P̄jk = P . We draw attention to             lying class conditional probabilities from pairwise proba-
some appealing properties of the combined probabil-             bilities; here, we have no analog of the class conditional
ity P̄ik . First, P̄ik = P at the three points P = 0,           probabilities.
                                               Learning to Rank using Gradient Descent
    6



    5
                                        P=0.0
                                        P=0.5
    4                                   P=1.0

Cij 3

    2



    1



    0
        -5     -4   -3   -2   -1    0      1    2   3   4   5

                                   oi-oj


             Figure 1. Left: the cost function, for three values of the target probability. Right: combining probabilities


Although the above gives a straightforward method                    tence of such underlying probabilities is overly restric-
for computing P̄ij given an arbitrary set of adjacency               tive for our needs. For example, there exists no un-
posteriors, it is instructive to compute the P̄ij for the            derlying P̂i which reproduce even a simple ’certain’
special case when all adjacency posteriors are equal to              ranking P (A B B) = P (B B C) = P (A B C) = 1.
some value P . Then ōi,i+1 = log(P/(1−P )), and ōi,i+n
= ōi,i+1 + ōi+1,i+2 + · · · + ōi+n−1,i+n = nōi,i+1 gives         4. RankNet: Learning to Rank with
Pi,i+n = ∆n /(1 + ∆n ), where ∆ is the odds ratio ∆ =
P/(1−P ). The expected strengthening (or weakening)
                                                                        Neural Nets
of confidence in the ordering of a given pair, as their              The above cost function is quite general; here we ex-
difference in ranks increases, is then captured by:                  plore using it in neural network models, as motivated
                                                                     above. It is useful first to remind the reader of the
Lemma: Let n > 0. Then if P > 21 , then Pi,i+n ≥ P                   back-prop equations for a two layer net with q output
with equality when n = 1, and Pi,i+n increases strictly              nodes (LeCun et al., 1998). For the ith training sam-
monotonically with n. If P < 21 , then Pi,i+n ≤ P                    ple, denote the outputs of net by oi , the targets by ti ,
with equality when n = 1, and Pi,i+n decreases strictly              let the transfer function of each node in the
                                                                                                                Pqjth layer of
monotonically with n. If P = 21 , then Pi,i+n = 12 for               nodes be g j , and let the cost function be i=1 f (oi , ti ).
all n.                                                               If αk are the parameters of the model, then a gradi-
                                                                                                                ∂f
                                                                     ent descent step amounts to δαk = −ηk ∂α     k
                                                                                                                    , where the
Proof: Assume that n > 0. Since Pi,i+n = 1/(1 +                      ηk are positive learning rates. The net embodies the
( 1−P n
   P ) ), then for P > 2 ,
                           1   1−P
                                P   < 1 and the de-                  function
nominator decreases strictly monotonically with n;
and for P < 21 , 1−P
                   P   > 1 and the denominator in-                                                                   !       
creases strictly monotonically with n; and for P = 21 ,                           X            X
                                                                        oi = g 3    32 2
                                                                                    wij g               21
                                                                                                       wjk xk + b2j       + b3i  ≡ gi3
Pi,i+n = 12 by substitution. Finally if n = 1, then
                                                                                   j               k
Pi,i+n = P by construction. 
                                                                                                                          (7)
                                                                     where for the weights w and offsets b, the upper indices
We end this section with the following observation.
                                                                     index the node layer, and the lower indices index the
In (Hastie & Tibshirani, 1998) and (Bradley & Terry,
                                                                     nodes within each corresponding layer. Taking deriva-
1952), the authors consider models of the following
                                                                     tives of f with respect to the parameters gives
form: for some fixed set of events A1 , . . . , Ak , pairwise
probabilities P (Ai |Ai or Aj ) are given, and it is as-
sumed that there is a set of probabilities P̂i such that                                 ∂f            ∂f 03
                                                                                               =          g ≡ ∆3i                     (8)
P (Ai |Ai or Aj ) = P̂i /(P̂i + P̂j ). In our model, one                                ∂b3i           ∂oi i
might model P̂i as N exp(oi ), where N is an overall                                    ∂f
normalization. However the assumption of the exis-                                        32   =       ∆3i gn2                        (9)
                                                                                       ∂win
                                       Learning to Rank using Gradient Descent
                                              !
            ∂f               X                                   5.1. The Data, and Validation Tests
                  =     02
                       gm                32
                                    ∆3i wim       ≡ ∆2m   (10)
           ∂b2m                 i                                We created artificial data in d = 50 dimensions by con-
          ∂f                                                     structing vectors with components chosen randomly in
           21
                  =    xn ∆2m                             (11)   the interval [−1, 1]. We constructed two target rank-
         ∂wmn
                                                                 ing functions. For the first, we used a two layer neural
                                                                 net with 50 inputs, 10 hidden units and one output
where xn is the nth component of the input.                      unit, and with weights chosen randomly and uniformly
Turning now to a net with a single output, the above             from [−1, 1]. Labels were then computed by passing
is generalized to the ranking problem as follows. The            the data through the net and binning the outputs into
cost function becomes a function of the difference               one of 6 bins (giving 6 relevance levels). For the sec-
of the outputs of two consecutive training samples:              ond, for each input vector x, we computed the mean of
f (o2 − o1 ). Here it is assumed that the first pattern          three terms, where each term was scaled to have zero
is known to rank higher than, or equal to, the second            mean and unit variance over the data. The first term
(so that, in the first case, f is chosen to be monotonic         was the dot product of x with a fixed random vector.
increasing). Note that f can include parameters en-              For the second term we computed a random quadratic
coding the weight assigned to a given pair. A forward            polynomial by taking consecutive integers 1 through d,
prop is performed for the first sample; each node’s ac-          randomly permuting themPto form a permutation in-
tivation and gradient value are stored; a forward prop           dex Q(i), and computing i xi xQ(i) . The third term
is then performed for the second sample, and the acti-           was computed similarly, but using two random per-
vations and gradients are again stored.                          mutations to form a random cubic polynomial of the
                   ∂f
                                       0 The gradient of
                       = ∂o       ∂o1                            coefficients. The two ranking functions were then used
the cost is then ∂α        ∂α − ∂α f . We use the same
                             2


notation as before but add a subscript, 1 or 2, denoting         to create 1,000 files with 50 feature vectors each. Thus
which pattern is the argument of the given function,             for the search engine task, each file corresponds to 50
and we drop the index on the last layer. Thus, denot-            documents returned for a single query. Up to 800 files
ing f 0 ≡ f 0 (o2 − o1 ), we have                                were then used for training, and 100 for validation, 100
                                                                 for test.
            ∂f                                                   We checked that a net with the same architecture as
                   =   f 0 (g203 − g103 ) ≡ ∆32 − ∆31     (12)
            ∂b3                                                  that used to create the net ranking function (i.e. two
           ∂f                                                    layers, ten hidden units), but with first layer weights
             32
                   =   ∆32 g2m
                            2
                               − ∆31 g1m
                                      2
                                                          (13)
          ∂wm                                                    initialized to zero and second layer initialized ran-
            ∂f                                                   domly in [−0.1, 0.1], could learn 1000 train vectors
                   =   ∆32 wm            32 02
                              g2m − ∆31 wm
                            32 02
                                           g1m            (14)
           ∂b2m                                                  (which gave 20,382 pairs; for a given query with ni
           ∂f                                                    documents PLwith label
                                                                                      Pj−1i = 1, . . . , L, the number of
                   =   ∆22m g2n
                             1
                                − ∆21m g1n
                                        1
                                                          (15)   pairs is        (n
            21
         ∂wmn                                                                j=2    j  i=1 ni )) with zero error. In all
                                                                 our RankNet experiments, the initial learning rate
                                                                 was set to 0.001, and was halved if the average er-
Note that the terms always take the form of the differ-          ror in an epoch was greater than that of the previ-
ence of a term depending on x1 and a term depending              ous epoch; also, hard target probabilities (1 or 0) were
on x2 , ’coupled’ by an overall multiplicative factor of         used throughout, except for the experiments in Section
f 0 , which depends on both4 . A sum over weights does           5.2. The number of pairwise errors, and the averaged
not appear because we are considering a two layer net            cost function, were found to decrease approximately
with one output, but for more layers the sum appears             monotonically on the training set. The net that gave
as above; thus training RankNet is accomplished by a             minimum validation error (9.61%) was saved and used
straightforward modification of back-prop.                       to test on the test set, which gave 10.01% error rate.

5. Experiments on Artificial Data                                Table 1 shows the test error corresponding to minimal
                                                                 validation error for variously sized training sets, for
In this section we report results for RankNet only, in           the two tasks, and for a linear net and a two layer net
order to validate and explore the approach.                      with five hidden units (recall that the random net used
   4                                                             to generate the data has ten hidden units). We used
     One can also view this as a weight sharing update for
a Siamese-like net(Bromley et al., 1993). However Siamese        validation and test sets of size 5000 feature vectors.
nets use a cosine similarity measure for the cost function,      The training ran for 100 epochs or until the error on
which results in a different form for the update equations.      the training set fell to zero. Although the two layer net
                                      Learning to Rank using Gradient Descent

gives improved performance for the random network            English / US market, each with up to 1000 returned
data, it does not for the polynomial data; as expected,      documents. We shuffled the data and used 2/3 (11,336
a random polynomial is a much harder function to             queries) for training and 1/6 each (2,834 queries) for
learn.                                                       validation and testing. For each query, one or more
                                                             of the returned documents had a manually generated
                                                             rating, from 1 (meaning ’poor match’) to 5 (meaning
Table 1. Test Pairwise % Correct for Random Network
(Net) and Random Polynomial (Poly) Ranking Functions.        ’excellent match’). Unlabeled documents were given
                                                             rating 0. Ranking accuracy was computed using a nor-
    Train Size         100     500      2500    12500        malized discounted cumulative gain measure (NDCG)
    Net, Linear       82.39   88.86     89.91   90.06        (Jarvelin & Kekalainen, 2000). We chose to compute
    Net, 2 Layer      82.29   88.80     96.94   97.67        the NDCG at rank 15, a little beyond the set of docu-
    Poly, Linear      59.63   66.68     68.30   69.00        ments initially viewed by most users. For a given query
    Poly, 2 Layer     59.54   66.97     68.56   69.27        qi , the results are sorted by decreasing score output by
                                                             the algorithm, and the NDCG is then computed as
                                                                                  15
                                                                                  X
                                                                       Ni ≡ N i         (2r(j) − 1)/ log(1 + j)   (16)
5.2. Allowing Ties                                                                j=1

Table 2 compares results, for the polynomial ranking         where r(j) is the rating of the j’th document, and
function, of training on ties, assigning P = 1 for non-      where the normalization constant Ni is chosen so that
ties and P = 0.5 for ties, using a two layer net with        a perfect ordering gets NDCG score 1. For those
10 hidden units. The number of training pairs are            queries with fewer than 15 returned documents, the
shown in parentheses. The Table shows the pairwise           NDCG was computed for all the returned documents.
test error for the network chosen by highest accuracy        Note that unlabeled documents does not contribute to
on the validation set over 100 training epochs. We           the sum directly, but will still reduce the NDCG by
conclude that for this kind of data at least, training       displacing labeled documents; also note that Ni = 1 is
on ties makes little difference.                             an unlikely event, even for a perfect ranker, since some
                                                             unlabeled documents may in fact be highly relevant.
                                                             The labels were originally collected for evaluation and
Table 2. The effect of training on ties for the polynomial
ranking function.
                                                             comparison of top ranked documents, so the ’poor’ rat-
                                                             ing sometimes applied to documents that were still in
    Train Size      No Ties            All Ties              fact quite relevant. To circumvent this problem, we
       100          0.595 (2060)       0.596 (2450)          also trained on randomly chosen unlabeled documents
       500          0.670 (10282)      0.669 (12250)         as extra examples of low relevance documents. We
      1000          0.681 (20452)      0.682 (24500)         chose as many of these as would still fit in memory
      5000          0.690 (101858)     0.688 (122500)        (2% of the unlabeled training data). This resulted in
                                                             our training on 384,314 query/document feature vec-
                                                             tors, and on 3,464,289 pairs.

6. Experiments on Real Data                                  6.2. Results
                                                             We trained six systems: for PRank, a linear and
6.1. The Data and Error Metric
                                                             quadratic kernel (Crammer & Singer, 2002) and
We report results on data used by an internet search         the Online Aggregate PRank - Bayes Point Machine
engine. The data for a given query is constructed from       (OAP-BPM), or large margin (Harrington, 2003) ver-
that query and from a precomputed index. Query-              sions; a single layer net trained with RankProp; and
dependent features are extracted from the query com-         for RankNet, a linear net and a two layer net with
bined with four different sources: the anchor text, the      10 hidden units. All tests were performed using a
URL, the document title and the body of the text.            3GHz machine, and each process was limited to about
Some additional query-independent features are also          1GB memory. For the kernel PRank model, train-
used. In all, we use 569 features, many of which are         ing was found to be prohibitively slow, with just one
counts. As a preprocessing step we replace the counts        epoch taking over 12 hours. Rather than learning
by their logs, both to reduce the range, and to al-          with the quadratic kernel and then applying a reduced
low the net to more easily learn multiplicative rela-        set method (Burges, 1996), we simply added a fur-
tionships. The data comprises 17,004 queries for the         ther step of preprocessing, taking the features, and
                                      Learning to Rank using Gradient Descent


       Table 3. Sample sizes used for the experiments.                          Table 6. Training times.

                                                                                Model                 Train Time
            Number of Queries      Number of Documents                      Linear PRank              0hr 11 min
 Train          11,336                   384,314                              RankProp                0hr 23 min
 Valid           2,834                  2,726,714                         One layer RankNet            1hr 7min
 Test            2,834                  2,715,175                         Two layer RankNet           5hr 51min
                                                                             OAP-BPM                  10hr 23min
                                                                            Quad PRank                39hr 52min
every quadratic combination, as a new feature set. Al-
though this resulted in feature vectors in a space of
very high (162,734) dimension, it gave a far less com-          were tested on, and the number of documents used in
plex system than the quadratic kernel. For each test,           the validation and test phases are much larger than
each algorithm was trained for 100 epochs (or for as            could be used for training (cf. Table 3). Note also
many epochs as required so that the training error did          that the fraction of labeled documents in the test set
not change for ten subsequent epochs), and after each           is only approximately 1%, so the low NDCG scores
epoch it was tested on the 2,834 query validation set.          are likely to be due in part to relevant but unlabeled
The model that gave the best results were kept, and             documents being given high rank. Although the differ-
then used to test on the 2,834 query test set. For              ence in NDCG for the linear and two layer nets is not
large margin PRank, the validation set was also used            statistically significant at the 5% standard error level,
to choose between three values of the Bernoulli mean,           a Wilcoxon rank test shows that the null hypothesis
τ = {0.3, 0.5, 0.7} (Harrington, 2003), and to choose           (that the medians are the same) can be rejected at the
the number of perceptrons averaged over; the best val-          16% level. Table 5 shows the results of testing on the
idation results were found for τ = 0.3 and 100 percep-          training set; comparing Tables 4 and 5 shows that the
trons.                                                          linear net is functioning at capacity, but that the two
                                                                layer net may still benefit from more training data. In
Table 4. Results on the test set. Confidence intervals are      Table 6 we show the wall clock time for training 100
the standard error at 95%.                                      epochs for each method. The quadratic PRank is slow
                                                                largely because the quadratic features had to be com-
        Mean NDCG        Validation         Test                puted on the fly. No algorithmic speedup techniques
        Quad PRank         0.379        0.327±0.011             (LeCun et al., 1998) were implemented for the neural
        Linear PRank       0.410        0.412±0.010             net training; the optimal net was found at epoch 20
         OAP-BPM           0.455        0.454±0.011             for the linear net and epoch 22 for the two-layer net.
          RankProp         0.459        0.460±0.011
        One layer net      0.479        0.477±0.010
        Two layer net      0.489        0.488±0.010
                                                                7. Discussion
                                                                Can these ideas be extended to the kernel learning
                                                                framework? The starting point is the choice of a suit-
                                                                able cost function and function space (Schölkopf &
Table 5. Results of testing on the 11,336 query training set.
                                                                Smola, 2002). We can again obtain a probabilistic
                                                                model by writing the objective function as
               Mean NDCG        Training Set
               One layer net    0.479±0.005                                       m
                                                                                  X
               Two layer net    0.500±0.005                                 F =           C(Pij , P̄ij ) + λkf k2H   (17)
                                                                                  i,j=1

Table 3 collects statistics on the data used; the NDCG          where the second (regularization) term is the L2 norm
results at rank 15 are shown, with 95% confidence in-           of f in the reproducing kernel Hilbert space H. F dif-
tervals5 , in Table 4. Note that testing was done in            fers from the usual setup in that minimizing the first
batch mode (one query file tested on all models at a            term results in outputs that model posterior probabil-
time), and so all returned documents for a given query          ities of rank order; it shares the usual setup in the sec-
   5
    We do not report confidence intervals on the validation     ond term. Note that the representer theorem (Kimel-
set since we would still use the mean to decide on which        dorf & Wahba, 1971; Schölkopf & Smola, 2002) applies
model to use on the test set.                                   to this case also: any solution f∗ that minimizes (17)
                                       Learning to Rank using Gradient Descent

can be written in the form                                  Burges, C. (1996). Simplified support vector decision
                           m
                                                              rules. Proc. International Conference on Machine
                                                              Learning (ICML) 13 (pp. 71–77).
                           X
                f∗ (x) =         αi k(x, xi )        (18)
                           i=1
                                                            Caruana, R., Baluja, S., & Mitchell, T. (1996). Us-
since in the first term on the right of Eq. 17, the           ing the future to “sort out” the present: Rankprop
modeled function f appears only through its evalua-           and multitask learning for medical risk evaluation.
tions on training points. One could again certainly           Advances in Neural Information Processing Systems
minimize Eq. 17 using gradient descent; however de-           (NIPS) 8 (pp. 959–965).
pending on the kernel, the objective function may not       Crammer, K., & Singer, Y. (2002). Pranking with
be convex. As our work here shows, kernel methods,            ranking. NIPS 14.
for large amounts of very noisy training data, must
be used with care if the resulting algorithm is to be       Dekel, O., Manning, C., & Singer, Y. (2004). Log-
wieldy.                                                       linear models for label-ranking. NIPS 16.

                                                            Freund, Y., Iyer, R., Schapire, R., & Singer, Y. (2003).
8. Conclusions                                                An efficient boosting algorithm for combining pref-
We have proposed a probabilistic cost for training sys-       erences. Journal of Machine Learning Research, 4,
tems to learn ranking functions using pairs of training       933–969.
examples. The approach can be used for any differen-        Harrington, E. (2003). Online ranking/collaborative
tiable function; we explored using a neural network           filtering using the Perceptron algorithm. ICML 20.
formulation, RankNet. RankNet is simple to train
and gives excellent performance on a real world rank-       Hastie, T., & Tibshirani, R. (1998). Classification by
ing problem with large amounts of data. Comparing             pairwise coupling. NIPS 10.
the linear RankNet with other linear systems clearly
demonstrates the benefit of using our pair-based cost       Herbrich, R., Graepel, T., & Obermayer, K. (2000).
function together with gradient descent; the two layer        Large margin rank boundaries for ordinal regression.
net gives further improvement. For future work it will        Advances in Large Margin Classifiers, MIT Press
be interesting to investigate extending the approach to       (pp. 115–132).
using other machine learning methods for the ranking        Jarvelin, K., & Kekalainen, J. (2000). IR evaluation
function; however evaluation speed and simplicity is a        methods for retrieving highly relevant documents.
critical constraint for such systems.                         Proc. 23rd ACM SIGIR (pp. 41–48).

Acknowledgements                                            Kimeldorf, G. S., & Wahba, G. (1971). Some results on
                                                              Tchebycheffian Spline Functions. J. Mathematical
We thank John Platt and Leon Bottou for useful dis-           Analysis and Applications, 33, 82–95.
cussions, and Leon Wong and Robert Ragno for their
support of this project.                                    LeCun, Y., Bottou, L., Orr, G. B., & Müller, K.-R.
                                                              (1998). Efficient backprop. Neural Networks: Tricks
                                                              of the Trade, Springer (pp. 9–50).
References
                                                            Mason, L., Baxter, J., Bartlett, P., & Frean, M. (2000).
Baum, E., & Wilczek, F. (1988). Supervised learn-
                                                             Boosting algorithms as gradient descent. NIPS 12
  ing of probability distributions by neural networks.
                                                             (pp. 512–518).
  Neural Information Processing Systems (pp. 52–61).
                                                            Mitchell, T. M. (1997). Machine learning. New York:
Bradley, R., & Terry, M. (1952). The Rank Analysis of        McGraw-Hill.
  Incomplete Block Designs 1: The Method of Paired
  Comparisons. Biometrika, 39, 324–245.                     Refregier, P., & Vallet, F. (1991). Probabilistic ap-
                                                              proaches for multiclass classification with neural
Bromley, J., Bentz, J.W., Bottou, L., Guyon, I., Le-          networks. International Conference on Artificial
  Cun, Y., Moore, C., Sackinger, E., & Shah, R.               Neural Networks (pp. 1003–1006).
  (1993). Signature Verification Using a ”Siamese”
  Time Delay Neural Network. Advances in Pattern            Schölkopf, B., & Smola, A. (2002). Learning with ker-
  Recognition Systems using Neural Network Tech-              nels. MIT Press.
  nologies, World Scientific (pp. 25–44)
