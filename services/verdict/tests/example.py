from gonogo_contracts import Dimension

D = Dimension

# Worked example, Description 5.4 (Portfolio goal): 70.5, GO.
EXAMPLE_SCORES = {
    D.DEMAND_PAIN: 3.5,
    D.COMPETITION: 2.0,
    D.DIFFERENTIATION: 3.0,
    D.FEASIBILITY: 4.0,
    D.RISK: 3.5,
    D.LEARNING: 4.5,
}
# Demand/pain is least confident; the other confidences are equal.
EXAMPLE_CONF = {**dict.fromkeys(Dimension, 0.8), D.DEMAND_PAIN: 0.6}
